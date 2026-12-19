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
  both pilot containers reported healthy; the support log subsequently recorded
  a published reply. The health check alone does not prove end-to-end connectivity.
- Locally, 50 unit, 2 integration and 8 security tests passed. A simulated test confirms two allowlisted senders share a channel session while a third sender is rejected before Gateway invocation or publication; it does not replace real employee testing. Invalid routing metadata was also rejected by the adapter before any Gateway request or Buzz publication in a simulated test. A simulated
  concurrent request to a busy channel was rejected while another channel
  proceeded; it was not queued. A simulated retry after the active turn succeeded without a stale replay reservation; whether Buzz actually retries such a request remains unverified. Live concurrent behavior remains unverified. Simulated
  Gateway authentication failure, connection failure and timeout did not publish
  or automatically retry an event. These are mocks, not live outage tests. Replay
  tests include reopening after an abrupt process exit, not interruption of a real
  message publication.
- The pilot uses the stream-completion fix: a real gateway probe observed `stop`
  and `[DONE]`, and both agents replied after deployment. These replies and process
  health checks do not establish full fault tolerance or acceptance.
- A live support-agent probe with channel mode shared a marker across threads
  in one channel and did not reveal it in a second channel. This limited probe
  does not establish comprehensive isolation. Eleven containers were later
  reported healthy; the nine newly added agents have not been individually
  tested in Buzz.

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
