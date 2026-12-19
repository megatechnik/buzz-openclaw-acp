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
  again. The process health check does not prove end-to-end connectivity.
- Before the subsequent stream-completion change, 49 unit tests and 2 integration
  tests passed. Replay tests include reopening after an abrupt process exit, not
  interruption of a real message publication. This is not the current test result.
- The deployed pilot can treat a stream lacking an explicit normal finish reason
  as complete. A stricter local change is not deployed; it passes targeted security
  tests but fails five existing unit tests and one integration test whose fixtures
  omit that finish reason. A real gateway probe observed `stop` and `[DONE]`.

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
