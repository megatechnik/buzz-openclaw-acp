import importlib.util
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault("OPENCLAW_AGENT_ID", "documentation")
spec = importlib.util.spec_from_file_location("channel_concurrency_adapter", "buzz-acp.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class ChannelConcurrencyTests(unittest.TestCase):
    def test_same_channel_is_rejected_while_other_channel_can_run(self):
        author = "a" * 64
        channel_a = "a96ac6ed-11df-4398-8448-dd6fbe28451a"
        channel_b = "b96ac6ed-11df-4398-8448-dd6fbe28451b"
        started, release = threading.Event(), threading.Event()

        def gateway(session, message, system, cancel):
            if message == "first":
                started.set()
                if not release.wait(5):
                    raise TimeoutError("test synchronization timed out")
            return "ok"

        def request(session, channel, event, content):
            return {"sessionId": session, "_meta": {"megatechnik.buzz.route.v1": {
                "channel_id": channel, "event_id": event * 64, "author_id": author,
                "thread_root": None, "content": content}}}

        with tempfile.TemporaryDirectory() as d:
            env = {"BUZZ_CONNECTOR_TRUSTED_HARNESS": "1", "BUZZ_ACP_RESPOND_TO": "allowlist",
                   "BUZZ_ACP_AGENT_OWNER": author, "BUZZ_ACP_RESPOND_TO_ALLOWLIST": author,
                   "BUZZ_ALLOWED_CHANNELS": channel_a + "," + channel_b,
                   "BUZZ_REPLAY_DB": d + "/replay.db"}
            with patch.dict(os.environ, env), patch.object(adapter, "SESSION_MODE", "channel"), \
                 patch.object(adapter, "_verify_agent_target"), \
                 patch.object(adapter, "_call_openclaw", side_effect=gateway) as model, \
                 patch.object(adapter, "_post_to_buzz", return_value=True) as publish, \
                 patch.object(adapter, "_respond") as respond, patch.object(adapter, "_error") as error:
                adapter._sessions.update({"s1": {}, "s2": {}, "s3": {}})
                worker = threading.Thread(target=adapter._handle_session_prompt,
                    args=(1, request("s1", channel_a, "b", "first")))
                worker.start()
                try:
                    self.assertTrue(started.wait(5))
                    adapter._handle_session_prompt(2, request("s2", channel_a, "c", "second"))
                    adapter._handle_session_prompt(3, request("s3", channel_b, "d", "third"))
                finally:
                    release.set()
                    worker.join(5)
                self.assertFalse(worker.is_alive())
                self.assertEqual(model.call_count, 2)
                self.assertEqual(publish.call_count, 2)
                self.assertEqual(respond.call_count, 2)
                self.assertEqual(error.call_count, 1)
                self.assertEqual(error.call_args.args[0], 2)
                for key in ("s1", "s2", "s3"):
                    adapter._sessions.pop(key, None)


if __name__ == "__main__":
    unittest.main()
