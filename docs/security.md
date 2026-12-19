# Megatechnik connector security — experimental

## Trust boundaries

- Buzz access controls and signed events are not equivalent to OpenClaw user
  permissions. Only a pinned trusted harness, launched as the adapter's direct
  parent, may supply route metadata. Metadata validation does not authenticate
  an arbitrary ACP client. Do not expose adapter stdio to untrusted clients.
- Both the harness author gate and adapter allowlist must be configured; the
  configured owner is implicitly included in allowlist mode. Restrict allowed
  channels too. Test unauthorized and allowed senders with real clients.
- Gateway bearer credentials may permit broad operator actions. Every employee
  allowed to trigger an agent can potentially exercise that agent's configured
  tools under gateway policy. Do not assume the connector implements independent
  per-employee authorization inside OpenClaw. Keep the gateway private and audit
  its policies, TLS certificate trust, DNS and network exposure.
- Protect the server and root-controlled secret directories; Docker users and
  privileged host administrators can access mounted secrets. Separate files do
  not limit a shared gateway credential's underlying authority.

## Conversation isolation

A real test showed that Buzz `session_policy=channel` allowed context from one
thread to appear in another. The test process was stopped, and a thread-scoped
configuration passed one positive and one negative behavioral probe. This is
not a comprehensive confidentiality guarantee. The entrypoint rejects
experimental trusted routing unless `BUZZ_ACP_SESSION_POLICY=thread` and the
structured route flag are enabled. `fixed` mode is explicitly shared; do not
use it for conversations requiring isolation. Thread metadata, gateway `user`
keying, workspace memory, cross-channel cases and restart behavior require
further review and tests. Do not treat separate ACP sessions as isolation from
shared OpenClaw memory or tools.

## Container and data handling

The example drops all capabilities, uses a non-root UID, a read-only root
filesystem, no Docker socket or published ports, and per-agent state. Validate
actual runtime settings on the target rather than trusting a template. Secrets
must not be baked into images, committed, placed in command arguments or logged.
The build ignore file excludes common secret/state paths, but a minimal build
context is still required; an arbitrary unrecognized filename could be included.

Do not change source tests to make failures pass. Never infer a successful reply
from a model or ACP response alone: verify delivery and intended Buzz thread.
Unknown MCP server configurations are not authority to execute commands. Keep
production use disabled until the security and employee acceptance tests in the
original brief are complete.

### Optional shared channel context

`OPENCLAW_SESSION_MODE=channel` shares the OpenClaw conversation across all authorized users and threads within each Buzz channel. Keep `BUZZ_ACP_SESSION_POLICY=thread` for verified routing. Set a unique, stable `BUZZ_CHANNEL_SESSION_NAMESPACE` for each connector identity; changing it starts a different conversation. This mode is not appropriate for confidential per-user conversations. Concurrent turns in the same channel are rejected, not queued. A limited live probe confirmed context sharing across threads in one channel and isolation from a second channel; broader isolation and concurrent operation remain unverified.

## Cancellation boundary

Cancellation is cooperative: it is checked after the Gateway response and before
publication, but can race with that check or an already-started Buzz CLI call.
A cancellation acknowledgement does not guarantee that a message was not sent
or that Gateway tools stopped. Inspect the thread before manually retrying;
automatic replay protection favors avoiding duplicates over guaranteed delivery.
