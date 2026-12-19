import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('OPENCLAW_AGENT_ID', 'documentation')
spec = importlib.util.spec_from_file_location('adapter_cross_channel', 'buzz-acp.py')
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class CrossChannelTests(unittest.TestCase):
    def test_allowed_channels_cannot_reuse_one_acp_session(self):
        owner = 'a' * 64
        channels = ('a96ac6ed-11df-4398-8448-dd6fbe28451a', 'b96ac6ed-11df-4398-8448-dd6fbe28451b')
        def request(session, channel, event):
            route = {'channel_id': channel, 'event_id': event * 64, 'author_id': owner, 'thread_root': None, 'content': 'test'}
            return {'sessionId': session, '_meta': {'megatechnik.buzz.route.v1': route}}
        with tempfile.TemporaryDirectory() as d:
            env = {'BUZZ_CONNECTOR_TRUSTED_HARNESS': '1', 'BUZZ_ACP_RESPOND_TO': 'allowlist', 'BUZZ_ACP_AGENT_OWNER': owner, 'BUZZ_ACP_RESPOND_TO_ALLOWLIST': owner, 'BUZZ_ALLOWED_CHANNELS': ','.join(channels), 'BUZZ_REPLAY_DB': d + '/state.sqlite'}
            with patch.dict(os.environ, env), patch.object(a, '_verify_agent_target'), patch.object(a, '_call_openclaw', return_value='ok') as model, patch.object(a, '_post_to_buzz', return_value=True) as post, patch.object(a, '_respond') as respond, patch.object(a, '_error') as error:
                a._sessions['session-a'] = {}
                a._sessions['session-b'] = {}
                try:
                    a._handle_session_prompt(1, request('session-a', channels[0], 'b'))
                    a._handle_session_prompt(2, request('session-a', channels[1], 'c'))
                    self.assertEqual(model.call_count, 1)
                    self.assertEqual(post.call_count, 1)
                    error.assert_called_once()
                    a._handle_session_prompt(3, request('session-b', channels[1], 'd'))
                    self.assertEqual(model.call_count, 2)
                    self.assertEqual(respond.call_count, 2)
                    self.assertEqual(post.call_args.args[0], channels[1])
                finally:
                    a._sessions.clear()

if __name__ == '__main__': unittest.main()
