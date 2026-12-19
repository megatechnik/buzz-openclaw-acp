#!/bin/sh
set -eu
# The experimental routing contract requires isolated Buzz thread sessions.
# The upstream default is channel-scoped and merges independent conversations.
if [ "${BUZZ_CONNECTOR_TRUSTED_HARNESS:-}" = "1" ]; then
  if [ "${BUZZ_CONNECTOR_STRUCTURED_ROUTE:-}" != "1" ] || [ "${BUZZ_ACP_SESSION_POLICY:-}" != "thread" ]; then
    echo 'Trusted connector requires structured routes and thread-scoped sessions' >&2
    exit 1
  fi
fi
if [ -n "${BUZZ_PRIVATE_KEY_FILE:-}" ]; then
  if [ -n "${BUZZ_PRIVATE_KEY:-}" ]; then echo 'Conflicting Buzz secret configuration' >&2; exit 1; fi
  BUZZ_PRIVATE_KEY=$(cat "$BUZZ_PRIVATE_KEY_FILE")
  export BUZZ_PRIVATE_KEY
  unset BUZZ_PRIVATE_KEY_FILE
fi
: "${BUZZ_PRIVATE_KEY:?Buzz identity is required}"
: "${OPENCLAW_AGENT_ID:?OpenClaw agent ID is required}"
exec /usr/local/bin/buzz-acp
