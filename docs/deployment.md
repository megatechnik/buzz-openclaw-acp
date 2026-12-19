# Megatechnik deployment and operations — experimental

**Not approved for production.** An experimental Compose pilot runs two test containers on a dedicated Docker host. The generic example Compose file
has not been production-deployed.
See [test report](test-report.md) for what has actually been tested. Do not
process confidential information until routing, session isolation, access
controls, lifecycle and the real multiuser acceptance are fully verified.

## Topology

Each agent needs a separate container, Buzz identity, state directory and
configuration. `OPENCLAW_URL` is per-container: separate containers may target
one or several gateways. The `documentation` and `support` example IDs are
placeholders; use the actual IDs exposed by the intended gateway. The current
live experiment targets `dokumentation` and `support` on one gateway.

## Preparation

1. Verify the Buzz relay, gateway HTTPS name, CA, connectivity and the target
   agent ID. A gateway token/password can carry operator-equivalent authority.
   Do not expose it to employees or models and do not disable TLS verification.
2. Provision an independent persistent Buzz keypair per agent through supported
   Buzz administration tools. Grant relay membership and channel access; relay
   membership alone does not grant channel membership. Confirm the public key,
   role and expected channel. Never paste a human private key into this system.
3. Prepare one root-controlled secret directory and one distinct writable state
   directory per service. The unprivileged container runs as UID/GID 10001;
   provision files for that UID with minimal permissions and ensure the host
   path and all parent directories are protected. The Buzz key and gateway
   credential must be separate files. The current pilot uses independent
   gateway secret files containing the same privileged gateway credential;
   this is not credential isolation at the gateway.
4. Copy the example environment files to local ignored paths and set the relay,
   agent ID, gateway URL, CA file, owner, explicit allowlist, channel filters and
   state path. Do not commit credentials. `BUZZ_ACP_SESSION_POLICY=thread` is
   mandatory for the experimental trusted-harness path: channel policy has
   demonstrably mixed threads. `fixed` session mode intentionally shares a
   session and is inappropriate for independent conversations.
5. The structured-route/trusted-harness flags are experimental and may only be
   enabled when the verified patched harness exclusively owns adapter stdin.
   A valid-looking metadata object alone does not authenticate its sender.

## Compose status

`compose.example.yaml` is a development template, not an accepted production
configuration. Before starting it, populate the referenced env files and
separate secret/state directories. Rendering with `docker compose config` can
show environment contents; do not capture or share its output if secrets are
stored in environment variables. Prefer file references and validate in a secure
terminal. Run builds and starts only after verifying no other services or
volumes are affected. A clean reproducible target build remains unverified.

The template uses `restart: on-failure` to avoid automatically restarting after
a deliberate clean Buzz shutdown. The experimental pilot additionally has a
host-specific oneshot systemd unit, `docker/buzz-openclaw-pilot.service`,
enabled on the pilot host. It starts the pilot Compose project after Docker at boot
and stops it when the unit is stopped. Starting the unit with the existing
containers running preserved their IDs. A host reboot and automatic recovery
after a Docker daemon restart have not been tested. The oneshot's active state
is not a container or connectivity health signal, and a manually stopped agent
may be started again on the next host boot. The clean-stop contract and a
production supervisor remain unverified.

## Observability and recovery

Docker's configured healthcheck only confirms that a non-zombie `buzz-acp`
process exists. It does **not** verify the relay, gateway, ACP readiness,
authorization, message publishing or model availability. Inspect container logs
without copying secrets or private message content. Track the actual container
name and its exact image before stopping/restarting it; never run destructive
prune commands against unrelated Docker resources. A successful ACP handshake
or a running process is not an end-to-end success.

The adapter's replay database is persisted per agent. A failed or uncertain
publication is not automatically retried, because repeating a request could
repeat model actions or send duplicate replies. Investigate the original event
and response before manually retrying. Do not delete replay state to force a
retry.
