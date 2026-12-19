"""Invalid routing metadata must never reach the gateway or publisher."""
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("OPENCLAW_AGENT_ID", "documentation")
spec = importlib.util.spec_from_file_location("route_fail_adapter", "buzz-acp.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class RoutingFailClosedTest(unittest.TestCase):
    def test_invalid_metadata_never_executes_or_publishes(self):
        author = "a" * 64
        channel = "a96ac6ed-11df-4398-8448-dd6fbe28451a"
        base = {"channel_id": channel, "event_id": "b" * 64,
                "author_id": author, "thread_root": None, "content": "hello"}
        changes = ({"channel_id": "b96ac6ed-11df-4398-8448-dd6fbe28451a"},
                   {"author_id": "c" * 64}, {"event_id": "invalid"},
                   {"thread_root": "invalid"}, {"content": " "},
                   {"additional_field": "unexpected"})
        with tempfile.TemporaryDirectory() as directory:
            env = {"BUZZ_CONNECTOR_TRUSTED_HARNESS": "1",
                   "BUZZ_ACP_RESPOND_TO": "allowlist", "BUZZ_ACP_AGENT_OWNER": author,
                   "BUZZ_ACP_RESPOND_TO_ALLOWLIST": author, "BUZZ_ALLOWED_CHANNELS": channel,
                   "BUZZ_REPLAY_DB": directory + "/replay.db"}
            with patch.dict(os.environ, env), \
                 patch.object(adapter, "_verify_agent_target") as verify, \
                 patch.object(adapter, "_call_openclaw") as gateway, \
                 patch.object(adapter, "_post_to_buzz") as publish, \
                 patch.object(adapter, "_error") as error:
                adapter._sessions["routing-test"] = {}
                try:
                    for index, change in enumerate(changes):
                        with self.subTest(change=change):
                            adapter._handle_session_prompt(index, {"sessionId": "routing-test",
                                "_meta": {"megatechnik.buzz.route.v1": {**base, **change}}})
                    self.assertEqual(error.call_count, len(changes))
                    verify.assert_not_called()
                    gateway.assert_not_called()
                    publish.assert_not_called()
                finally:
                    adapter._sessions.pop("routing-test", None)


if __name__ == "__main__":
    unittest.main()
