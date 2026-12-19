#!/usr/bin/env python3
"""
buzz-acp.py — ACP ↔ OpenClaw bridge for Buzz

Speaks ACP (JSON-RPC 2.0 over stdio) on one end.
Calls OpenClaw /v1/chat/completions on the other.
Posts replies to Buzz channels using buzz-cli.

Architecture:
  buzz-acp (Rust) → stdio JSON-RPC → this shim → OpenClaw /v1/chat/completions
                                                → buzz-cli messages send (posts reply to channel)

The shim receives the user's message via session/prompt, calls OpenClaw for
the reply, then posts the reply to the Buzz channel using buzz-cli.

Environment variables:
    OPENCLAW_URL            OpenClaw base URL  (default: http://localhost:18789)
    OPENCLAW_API_KEY        OpenClaw API key   (required if auth is enabled)
    OPENCLAW_AGENT_ID       Explicit OpenClaw agent ID (required)
    OPENCLAW_SESSION_MODE   acp-session, channel, per-message or fixed (default: acp-session)
    OPENCLAW_SESSION_KEY    Explicit session key required for fixed mode
    BUZZ_CHANNEL_SESSION_NAMESPACE  Unique stable connector namespace for channel mode
    OPENCLAW_AGENT_NAME     Display name for logs (default: agent ID)
    BUZZ_RELAY_URL          Buzz relay URL     (for buzz-cli)
    BUZZ_PRIVATE_KEY        Agent Nostr private key (for buzz-cli)

ACP protocol: JSON-RPC 2.0 over stdin/stdout. One JSON object per line.

Author:  Marvin (OpenClaw agent) + Darren Robinson
Repo:    https://github.com/darrenjrobinson/buzz-acp
License: Apache 2.0
"""

import sys
import hashlib
import json
import os
import re
import ssl
import subprocess
import threading
import uuid
import logging
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
OPENCLAW_URL = os.environ.get("OPENCLAW_URL", "http://localhost:18789")
OPENCLAW_CA_FILE = os.environ.get("OPENCLAW_CA_FILE", "")

def _open_gateway(request, timeout):
    if OPENCLAW_CA_FILE:
        context = ssl.create_default_context(cafile=OPENCLAW_CA_FILE)
        return urlopen(request, timeout=timeout, context=context)
    return urlopen(request, timeout=timeout)

def _secret(name):
    value, path = os.environ.get(name, ""), os.environ.get(name + "_FILE", "")
    if value and path:
        raise ValueError(f"{name} and {name}_FILE are mutually exclusive")
    return open(path, encoding="utf-8").read().strip() if path else value
OPENCLAW_API_KEY = _secret("OPENCLAW_API_KEY")
AGENT_ID = os.environ.get("OPENCLAW_AGENT_ID", "")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", AGENT_ID):
    raise ValueError("OPENCLAW_AGENT_ID must be a valid explicit agent ID")
SESSION_MODE = os.environ.get("OPENCLAW_SESSION_MODE", "acp-session")
if SESSION_MODE not in ("acp-session", "per-message", "fixed", "channel"):
    raise ValueError("Invalid OPENCLAW_SESSION_MODE")
CHANNEL_NAMESPACE = os.environ.get("BUZZ_CHANNEL_SESSION_NAMESPACE", "")
if SESSION_MODE == "channel" and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", CHANNEL_NAMESPACE):
    raise ValueError("channel mode requires a unique BUZZ_CHANNEL_SESSION_NAMESPACE")
SESSION_KEY = os.environ.get("OPENCLAW_SESSION_KEY", "")
if SESSION_MODE == "fixed" and not SESSION_KEY:
    raise ValueError("fixed mode requires OPENCLAW_SESSION_KEY")
AGENT_NAME = os.environ.get("OPENCLAW_AGENT_NAME", AGENT_ID)
BUZZ_CLI = os.environ.get("BUZZ_CLI", "buzz")
OPENCLAW_TIMEOUT = float(os.environ.get("OPENCLAW_TIMEOUT", "300"))
if os.environ.get("BUZZ_PRIVATE_KEY_FILE"):
    os.environ["BUZZ_PRIVATE_KEY"] = _secret("BUZZ_PRIVATE_KEY")

# ---------------------------------------------------------------------------
# Logging — stderr only (stdout is the ACP wire)
# ---------------------------------------------------------------------------
logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format=f"[{AGENT_NAME}-shim] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# ACP constants
# ---------------------------------------------------------------------------
ACP_VERSION   = 2   # Protocol v2 — buzz-acp delivers base_prompt via session/new systemPrompt
CAPABILITIES  = {"streaming": True, "cancellation": True, "sessions": True}

# ---------------------------------------------------------------------------
# Per-session state
# Map: acp_session_id → {"history": [...], "system_prompt": str}
# ---------------------------------------------------------------------------
_sessions: dict[str, dict] = {}
_sessions_lock = threading.Lock()

# Active run cancel events keyed by ACP session, not JSON-RPC request id.
_active_runs: dict = {}
_active_runs_lock = threading.Lock()
_active_channels = set()

# ---------------------------------------------------------------------------
# Wire helpers
# ---------------------------------------------------------------------------
_write_lock = threading.Lock()

def _send(obj: dict) -> None:
    line = json.dumps(obj, ensure_ascii=False) + "\n"
    with _write_lock:
        sys.stdout.write(line)
        sys.stdout.flush()

def _respond(req_id, result: dict) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "result": result})

def _error(req_id, code: int, msg: str) -> None:
    _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": msg}})

def _notify(method: str, params: dict) -> None:
    _send({"jsonrpc": "2.0", "method": method, "params": params})


# ---------------------------------------------------------------------------
# Context parsing — extract channel UUID and reply-to from prompt text
# ---------------------------------------------------------------------------
def _parse_context(prompt_text: str) -> dict:
    """Extract channel UUID, reply-to event ID, and scope from the [Context] block.

    The [Context] block looks like:
        [Context]
        Scope: channel
        Channel: Marvin (#a96ac6ed-11df-4398-8448-dd6fbe28451a)
        Hint: Use `buzz messages get --channel <UUID>` for recent messages if needed.
        Reply to: <event_id>

    Or for threads:
        [Context]
        Scope: thread
        Channel: Brainstorming (#cc8e0c2a-9afe-47bb-9c2f-1b2329b49195)
        Thread root: <event_id>
        Reply to: <event_id>
    """
    ctx = {"channel_id": None, "reply_to": None, "scope": "channel"}

    # Find [Context] block
    ctx_match = re.search(
        r'\[Context\]\s*\n(.*?)(?:\n\[|\Z)',
        prompt_text,
        re.DOTALL
    )
    if not ctx_match:
        return ctx

    ctx_block = ctx_match.group(1)

    # Extract channel UUID from "Channel: <name> (#<uuid>)"
    channel_match = re.search(r'Channel:.*?#([0-9a-f-]{36})', ctx_block)
    if channel_match:
        ctx["channel_id"] = channel_match.group(1)

    # Extract scope
    scope_match = re.search(r'Scope:\s*(\w+)', ctx_block)
    if scope_match:
        ctx["scope"] = scope_match.group(1)

    # Extract "Reply to:" event ID
    reply_match = re.search(r'Reply to:\s*([0-9a-f]{64})', ctx_block)
    if reply_match:
        ctx["reply_to"] = reply_match.group(1)

    return ctx


def _parse_event_id(prompt_text: str) -> str | None:
    """Extract the triggering event ID from the [Event] block."""
    match = re.search(r'Event ID:\s*([0-9a-f]{64})', prompt_text)
    return match.group(1) if match else None


def _extract_user_message(prompt_text: str) -> str:
    """Extract the actual user message content from the [Event] block.

    The prompt contains [Base], [System], [Context], [Event] sections.
    The actual user message is in the [Event] block under "Content:".
    """
    # Try to find Content: in the [Event] block
    # The event block is the last section, starts with [Buzz event: ...] or [Event]
    content_match = re.search(
        r'(?:\[Buzz event[^\]]*\]|\[Event\])\s*\n.*?\nContent:\s*(.*?)(?:\nTags:|\n\n\[|\Z)',
        prompt_text,
        re.DOTALL
    )
    if content_match:
        return content_match.group(1).strip()

    # Fallback: if no [Event] block, the entire prompt is the message
    # (this happens for non-mention events or direct prompts)
    # Strip [Base] and [System] sections if present
    cleaned = re.sub(r'\[Base\]\s*\n.*?(?:\n\[|\Z)', '', prompt_text, flags=re.DOTALL)
    cleaned = re.sub(r'\[System\]\s*\n.*?(?:\n\[|\Z)', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\[Context\]\s*\n.*?(?:\n\[|\Z)', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\[Agent Memory[^\]]*\]\s*\n.*?(?:\n\[|\Z)', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\[Thread Context\]\s*\n.*?(?:\n\[|\Z)', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\[Conversation Context\]\s*\n.*?(?:\n\[|\Z)', '', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'^\[Buzz event[^\]]*\]\s*\n', '', cleaned)
    cleaned = re.sub(r'^Event ID:.*?\n', '', cleaned)
    cleaned = re.sub(r'^Channel:.*?\n', '', cleaned)
    cleaned = re.sub(r'^Kind:.*?\n', '', cleaned)
    cleaned = re.sub(r'^From:.*?\n', '', cleaned)
    cleaned = re.sub(r'^Time:.*?\n', '', cleaned)
    cleaned = re.sub(r'^Content:\s*', '', cleaned)
    cleaned = re.sub(r'^Tags:.*\Z', '', cleaned, flags=re.DOTALL)
    return cleaned.strip()


# ---------------------------------------------------------------------------
# Buzz CLI — post reply to channel
# ---------------------------------------------------------------------------
def _post_to_buzz(channel_id: str, content: str, reply_to: str | None = None) -> bool:
    """Post a reply to a Buzz channel using buzz-cli."""
    if not channel_id:
        log.error("cannot post to buzz: no channel_id in context")
        return False

    cmd = [BUZZ_CLI, "messages", "send",
           "--channel", channel_id,
           "--content", "-"]

    if reply_to:
        cmd.extend(["--reply-to", reply_to])

    try:
        # The Buzz CLI needs its own identity, not the OpenClaw gateway key.
        child_env = os.environ.copy()
        child_env.pop("OPENCLAW_API_KEY", None)
        child_env.pop("OPENCLAW_API_KEY_FILE", None)
        result = subprocess.run(
            cmd,
            input=content,
            capture_output=True,
            text=True,
            timeout=30,
            env=child_env,
        )
        if result.returncode == 0:
            log.info("posted reply to channel %s (reply_to=%s)", channel_id, reply_to or "none")
            return True
        else:
            log.error("buzz-cli failed (rc=%d)", result.returncode)
            return False
    except Exception as exc:
        log.error("buzz-cli execution failed (%s)", type(exc).__name__)
        return False


# ---------------------------------------------------------------------------
# OpenClaw call
# ---------------------------------------------------------------------------
def _verify_agent_target():
    """Fail closed unless the Gateway's model inventory lists this exact agent.

    This requires read access to /v1/models; an unavailable endpoint is not
    evidence that an agent exists. Never fall back to the default agent.
    """
    headers = {"Accept": "application/json"}
    if OPENCLAW_API_KEY:
        headers["Authorization"] = f"Bearer {OPENCLAW_API_KEY}"
    request = Request(f"{OPENCLAW_URL.rstrip('/')}/v1/models", headers=headers, method="GET")
    with _open_gateway(request, timeout=OPENCLAW_TIMEOUT) as response:
        data = json.load(response)
    models = data.get("data") if isinstance(data, dict) else None
    if not isinstance(models, list) or not any(isinstance(item, dict) and item.get("id") == f"openclaw/{AGENT_ID}" for item in models):
        raise RuntimeError("Configured OpenClaw agent not found")


def _bounded_stream_lines(response, limit=2 * 1024 * 1024):
    """Read HTTP stream lines with a bounded allocation, failing closed."""
    if not callable(getattr(response, 'readline', None)):
        for line in response:
            if len(line) > limit:
                raise RuntimeError("OpenClaw stream line exceeds size limit")
            yield line
        return
    while True:
        line = response.readline(limit + 1)
        if not line:
            return
        if len(line) > limit:
            raise RuntimeError("OpenClaw stream line exceeds size limit")
        yield line


def _call_openclaw(session_id: str, user_text: str, system_prompt: str,
                   cancel: threading.Event) -> str:
    # OpenClaw owns conversation history; do not resend it on each turn.
    messages = [{"role": "user", "content": user_text}]
    payload_obj = {"model": f"openclaw/{AGENT_ID}", "messages": messages, "stream": True}
    if SESSION_MODE in ("acp-session", "channel"):
        payload_obj["user"] = f"buzz-connector-{AGENT_ID}-{session_id}"
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if SESSION_MODE == "fixed":
        headers["x-openclaw-session-key"] = SESSION_KEY
    if OPENCLAW_API_KEY:
        headers["Authorization"] = f"Bearer {OPENCLAW_API_KEY}"
    url = f"{OPENCLAW_URL.rstrip('/')}/v1/chat/completions"
    payload = json.dumps(payload_obj).encode()
    req    = Request(url, data=payload, headers=headers, method="POST")
    chunks = []
    reply_bytes = 0
    max_reply_bytes = 1024 * 1024
    complete = False
    finished_normally = False

    try:
        with _open_gateway(req, timeout=OPENCLAW_TIMEOUT) as resp:
            for raw in _bounded_stream_lines(resp):
                if cancel.is_set():
                    break
                line = raw.decode("utf-8").rstrip()
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data.strip() == "[DONE]":
                    complete = True
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError as exc:
                    raise RuntimeError("Invalid OpenClaw stream") from exc
                if chunk.get("error"):
                    raise RuntimeError("OpenClaw stream reported an error")
                choices = chunk.get("choices", [])
                if not isinstance(choices, list) or len(choices) > 1:
                    raise RuntimeError("Invalid OpenClaw choices")
                if finished_normally and choices:
                    raise RuntimeError("OpenClaw sent choices after completion")
                for choice in choices:
                    if not isinstance(choice, dict):
                        raise RuntimeError("Invalid OpenClaw choice")
                    if choice.get("index", 0) != 0:
                        raise RuntimeError("Invalid OpenClaw choice index")
                    reason = choice.get("finish_reason")
                    if reason is not None and reason != "stop":
                        raise RuntimeError("OpenClaw did not finish normally")
                    if reason == "stop":
                        finished_normally = True
                token = choices[0].get("delta", {}).get("content", "") if choices else ""
                if token:
                    if not isinstance(token, str):
                        raise RuntimeError("Invalid OpenClaw content")
                    reply_bytes += len(token.encode("utf-8"))
                    if reply_bytes > max_reply_bytes:
                        raise RuntimeError("OpenClaw reply exceeds size limit")
                    chunks.append(token)
    except (HTTPError, URLError) as exc:
        log.error("OpenClaw request failed (%s)", type(exc).__name__)
        raise

    if not cancel.is_set() and not (complete and finished_normally):
        raise RuntimeError("OpenClaw stream ended before completion")
    reply = "".join(chunks)
    return reply


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def _handle_initialize(req_id, params: dict) -> None:
    log.info("initialize from %s", params.get("clientInfo", {}).get("name", "?"))
    _respond(req_id, {
        "protocolVersion": ACP_VERSION,
        "agentInfo": {"name": f"buzz-acp ({AGENT_NAME})", "version": "1.1.0"},
        "agentCapabilities": {},
    })


def _handle_session_new(req_id, params: dict) -> None:
    """Handle session/new — buzz-acp sends systemPrompt with base_prompt.md."""
    session_id = str(uuid.uuid4())
    system_prompt = params.get("systemPrompt", "") or ""

    # For legacy agents (protocol v1), buzz-acp delivers base_prompt inside
    # the prompt text instead of via systemPrompt. For v2 agents, it's here.
    # We handle both: capture systemPrompt if present, and also parse [Base]
    # from the prompt text if not.
    with _sessions_lock:
        _sessions[session_id] = {"history": [], "system_prompt": system_prompt}

    log.info("session/new id=%s sysprompt_len=%d params_keys=%s",
             session_id, len(system_prompt), list(params.keys()))

    _respond(req_id, {"sessionId": session_id})


def _extract_user_text(params: dict) -> str:
    """Extract user text from session/prompt prompt array or agent/run messages."""
    # session/prompt: params.prompt is a list of {type, text} blocks
    prompt = params.get("prompt")
    if prompt is not None:
        parts = []
        for block in prompt:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)

    # agent/run: params.messages is a list of {role, content}
    messages = params.get("messages", [])
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return msg.get("content", "")
    return ""


def _handle_session_prompt(req_id, params: dict) -> None:
    """Handle session/prompt — buzz-acp's main message delivery method.

    Only a trusted direct-child harness may supply structured route metadata.
    Validate author, channel and session scope, reserve the event against replay,
    then invoke OpenClaw and post the completed reply to the verified event.
    Prompt text is never used as routing authority.
    """
    # This path is only safe behind the pinned, trusted direct-child harness.
    if os.environ.get("BUZZ_CONNECTOR_TRUSTED_HARNESS") != "1":
        _error(req_id, -32001, "Trusted harness required; connector disabled")
        return
    try:
        from routing_metadata import parse_access_policy, validate_harness_payload
        from replay_guard import ReplayGuard
        mode, authors, channels = parse_access_policy(
            os.environ.get("BUZZ_ACP_RESPOND_TO", "owner-only"),
            os.environ.get("BUZZ_ACP_AGENT_OWNER", ""),
            [x.strip() for x in os.environ.get("BUZZ_ACP_RESPOND_TO_ALLOWLIST", "").split(",") if x.strip()],
            [x.strip() for x in os.environ.get("BUZZ_ALLOWED_CHANNELS", "").split(",") if x.strip()])
        meta = params.get("_meta", {}).get("megatechnik.buzz.route.v1")
        if mode == "nobody" or not isinstance(meta, dict):
            raise ValueError("request denied")
        checked_authors = {meta.get("author_id")} if mode == "anyone" else authors
        route, user_message = validate_harness_payload(meta, checked_authors, channels)
        session_id = params.get("sessionId")
        with _sessions_lock:
            if session_id not in _sessions:
                raise ValueError("unknown session")
            session = _sessions[session_id]
            scope = (route.channel_id, route.thread_root)
            if session.get("buzz_scope", scope) != scope:
                raise ValueError("session scope mismatch")
            session["buzz_scope"] = scope
        state_path = os.environ.get("BUZZ_REPLAY_DB", "")
        if not state_path:
            raise ValueError("replay database required")
        guard = ReplayGuard(state_path)
        try:
            _verify_agent_target()
            cancel = threading.Event()
            channel_turn = route.channel_id if SESSION_MODE == "channel" else None
            gateway_session = session_id
            if channel_turn:
                key_material = json.dumps([CHANNEL_NAMESPACE, AGENT_ID, route.channel_id], separators=(",", ":"))
                gateway_session = "channel-" + hashlib.sha256(key_material.encode()).hexdigest()
            with _active_runs_lock:
                if session_id in _active_runs:
                    raise RuntimeError("session already has an active turn")
                if channel_turn and channel_turn in _active_channels:
                    raise RuntimeError("channel already has an active turn")
                _active_runs[session_id] = cancel
                if channel_turn:
                    _active_channels.add(channel_turn)
            try:
                if not guard.reserve(route.event_id):
                    raise ValueError("duplicate or previously attempted event")
                try:
                    reply = _call_openclaw(gateway_session, user_message, "", cancel)
                    if cancel.is_set() or not reply.strip():
                        raise RuntimeError("turn cancelled or empty")
                    if not _post_to_buzz(route.channel_id, reply, route.event_id):
                        raise RuntimeError("publication failed")
                    guard.finish(route.event_id, True)
                except Exception:
                    guard.finish(route.event_id, False)
                    raise
            finally:
                with _active_runs_lock:
                    _active_runs.pop(session_id, None)
                    if channel_turn:
                        _active_channels.discard(channel_turn)
        finally:
            guard.close()
        _respond(req_id, {"stopReason": "end_turn"})
    except Exception as exc:
        log.error("request failed (%s)", type(exc).__name__)
        _error(req_id, -32001, "Request rejected or execution failed")


def _handle_session_end(req_id, params: dict) -> None:
    """Clean up a session."""
    session_id = params.get("sessionId") or params.get("session_id", "")
    with _sessions_lock:
        _sessions.pop(session_id, None)
    log.info("session/end id=%s", session_id)
    _respond(req_id, {})


def _handle_session_cancel(req_id, params: dict) -> None:
    """Cancel an in-flight prompt (notification — may not have req_id)."""
    target = params.get("sessionId")
    with _active_runs_lock:
        ev = _active_runs.get(target)
        if ev:
            ev.set()
    if ev:
        log.info("session/cancel: cancelled session")
    if req_id is not None:
        _respond(req_id, {})


def _handle_session_set_config_option(req_id, params: dict) -> None:
    """No-op — acknowledge and ignore."""
    _respond(req_id, {})


def _handle_session_set_model(req_id, params: dict) -> None:
    """No-op — acknowledge and ignore."""
    _respond(req_id, {})


def _handle_agent_run(req_id, params: dict) -> None:
    """Fail closed: legacy requests have no authenticated Buzz routing metadata."""
    _error(req_id, -32001, "Buzz routing metadata is not authenticated; connector disabled")


def _handle_agent_cancel(req_id, params: dict) -> None:
    """Legacy cancel handler."""
    target = params.get("id")
    ev = _active_runs.get(target)
    if ev:
        ev.set()
        log.info("agent/cancel: cancelled %s", target)
    _respond(req_id, {"cancelled": ev is not None})


HANDLERS = {
    "initialize":                  _handle_initialize,
    "session/new":                _handle_session_new,
    "session/prompt":             _handle_session_prompt,
    "session/end":                _handle_session_end,
    "session/cancel":             _handle_session_cancel,
    "session/set_config_option":  _handle_session_set_config_option,
    "session/set_model":           _handle_session_set_model,
    "agent/run":                  _handle_agent_run,
    "agent/cancel":               _handle_agent_cancel,
}


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main() -> None:
    log.info("starting connector")
    for raw_line in sys.stdin:
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            msg = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            log.warning("bad JSON: %s", exc)
            continue

        req_id  = msg.get("id")
        method  = msg.get("method", "")
        params  = msg.get("params", {})
        handler = HANDLERS.get(method)

        if handler is None:
            log.warning("unknown method: %s", method)
            if req_id is not None:
                _error(req_id, -32601, f"Method not found: {method}")
            continue

        # Each request in its own thread — keeps read loop unblocked
        threading.Thread(target=handler, args=(req_id, params), daemon=True).start()

    log.info("stdin closed — exiting")


if __name__ == "__main__":
    main()
