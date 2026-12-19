# Connector test report — experimental

The connector is **not production-ready**. This report distinguishes observed
results from open acceptance criteria; it contains no deployment credentials.

## Observed

- Two experimental containers with separate Buzz identities each replied in a
  test channel. Both were run using the same image and separate configuration.
- A non-owner test identity was rejected before allowlisting; after it was
  allowed, a fresh request received a reply. This identity was a technical test
  account, not a second employee using the regular interface.
- A marker set in one thread was not returned in one separate-thread probe.
  A marker shared with one agent was not returned in one second-agent probe.
- A manually restarted test container retained its Buzz identity and answered
  again. After the stream-fix rollout, the support container was restarted and
  both pilot containers reported healthy; a post-restart reply was not checked
  in this latest restart. The health check does not prove end-to-end connectivity.
- Locally, 49 unit, 2 integration and 4 security tests passed. Simulated
  Gateway authentication failure, connection failure and timeout did not publish
  or automatically retry an event. These are mocks, not live outage tests. Replay
  tests include reopening after an abrupt process exit, not interruption of a real
  message publication.
- The pilot uses the stream-completion fix: a real gateway probe observed `stop`
  and `[DONE]`, and both agents replied after deployment. These replies and process
  health checks do not establish full fault tolerance or acceptance.
- A local cross-channel test rejects reuse of an ACP session across allowed
  channels. It does not replace a real two-channel isolation test.

## Not yet accepted

- Successful use by two real employees through their Buzz clients, including
  discoverability and mentions, with the owner's desktop offline.
- Cross-channel, cross-user, concurrent and restart session isolation; secure
  operation with confidential information.
- Actual host reboot, daemon restart and clean shutdown lifecycle behavior.
- A clean reproducible x86 image build, complete failure testing, independent
  gateway verification of agent selection and least-privilege credentials.
- Production security review and full end-to-end acceptance of all requirements.

Do not process confidential data or advertise this pilot as a production
release until these criteria are verified. A working API call or process
healthcheck is not an end-to-end acceptance test.
