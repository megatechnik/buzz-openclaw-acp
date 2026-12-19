"""Channel context is shared only after per-message author authorization."""
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("OPENCLAW_AGENT_ID", "documentation")
spec = importlib.util.spec_from_file_location("channel_user_adapter", "buzz-acp.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class ChannelUserAccessTest(unittest.TestCase):
    def test_authorized_users_share_channel_and_unauthorized_user_is_denied(self):
        owner, colleague, outsider = "a" * 64, "b" * 64, "c" * 64
        channel = "a96ac6ed-11df-4398-8448-dd6fbe28451a"
        def request(session, author, event):
            return {"sessionId": session, "_meta": {"megatechnik.buzz.route.v1": {
                "channel_id": channel, "event_id": event * 64, "author_id": author,
                "thread_root": None, "content": "hello"}}}
        with tempfile.TemporaryDirectory() as directory:
            env = {"BUZZ_CONNECTOR_TRUSTED_HARNESS": "1",
                   "BUZZ_ACP_RESPOND_TO": "allowlist", "BUZZ_ACP_AGENT_OWNER": owner,
                   "BUZZ_ACP_RESPOND_TO_ALLOWLIST": owner + "," + colleague,
                   "BUZZ_ALLOWED_CHANNELS": channel, "BUZZ_REPLAY_DB": directory + "/replay.db"}
            with patch.dict(os.environ, env), patch.object(adapter, "SESSION_MODE", "channel"), \
                 patch.object(adapter, "CHANNEL_NAMESPACE", "agent-one"), \
                 patch.object(adapter, "_verify_agent_target"), \
                 patch.object(adapter, "_call_openclaw", return_value="ok") as gateway, \
                 patch.object(adapter, "_post_to_buzz", return_value=True) as publish, \
                 patch.object(adapter, "_respond") as respond, patch.object(adapter, "_error") as error:
                adapter._sessions.update({"one": {}, "two": {}, "three": {}})
                try:
                    adapter._handle_session_prompt(1, request("one", owner, "d"))
                    adapter._handle_session_prompt(2, request("two", colleague, "e"))
                    adapter._handle_session_prompt(3, request("three", outsider, "f"))
                    self.assertEqual(gateway.call_count, 2)
                    self.assertEqual(gateway.call_args_list[0].args[0], gateway.call_args_list[1].args[0])
                    self.assertEqual(publish.call_count, 2)
                    self.assertEqual(respond.call_count, 2)
                    self.assertEqual(error.call_count, 1)
                    self.assertEqual(error.call_args.args[0], 3)
                finally:
                    for session in ("one", "two", "three"):
                        adapter._sessions.pop(session, None)


if __name__ == "__main__":
    unittest.main()
