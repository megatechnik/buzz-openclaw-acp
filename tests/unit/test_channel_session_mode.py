import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('OPENCLAW_AGENT_ID', 'documentation')
spec = importlib.util.spec_from_file_location('channel_adapter', 'buzz-acp.py')
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class ChannelSessionTests(unittest.TestCase):
    def test_threads_share_channel_but_not_other_channels_or_agents(self):
        author = 'a' * 64
        channels = ['a96ac6ed-11df-4398-8448-dd6fbe28451a', 'b96ac6ed-11df-4398-8448-dd6fbe28451b']
        with tempfile.TemporaryDirectory() as tmp:
            env = {'BUZZ_CONNECTOR_TRUSTED_HARNESS':'1', 'BUZZ_ACP_RESPOND_TO':'allowlist', 'BUZZ_ACP_AGENT_OWNER':author, 'BUZZ_ACP_RESPOND_TO_ALLOWLIST':author, 'BUZZ_ALLOWED_CHANNELS':','.join(channels), 'BUZZ_REPLAY_DB':tmp+'/replay.db'}
            with patch.dict(os.environ, env), patch.object(a, 'SESSION_MODE', 'channel'), patch.object(a, 'CHANNEL_NAMESPACE', 'agent-one'), patch.object(a, '_verify_agent_target'), patch.object(a, '_call_openclaw', return_value='ok') as call, patch.object(a, '_post_to_buzz', return_value=True) as post, patch.object(a, '_respond'), patch.object(a, '_error') as err:
                def send(n, channel, thread, agent='documentation'):
                    sid = 'session'+str(n)
                    a._sessions[sid] = {}
                    route = {'channel_id':channel, 'event_id':format(n, '064x'), 'author_id':author, 'thread_root':thread, 'content':'test'}
                    with patch.object(a, 'AGENT_ID', agent):
                        a._handle_session_prompt(n, {'sessionId':sid, '_meta':{'megatechnik.buzz.route.v1':route}})
                try:
                    send(1, channels[0], 'b'*64)
                    send(2, channels[0], 'c'*64)
                    send(3, channels[1], 'd'*64)
                    send(4, channels[0], 'e'*64, 'support')
                    keys = [c.args[0] for c in call.call_args_list]
                    self.assertEqual(keys[0], keys[1])
                    self.assertNotEqual(keys[0], keys[2])
                    self.assertNotEqual(keys[0], keys[3])
                    self.assertEqual(post.call_count, 4)
                    err.assert_not_called()
                finally:
                    a._sessions.clear()
