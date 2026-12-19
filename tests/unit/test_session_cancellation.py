import importlib.util
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('adapter_cancel', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class CancellationTests(unittest.TestCase):
    def test_acp_notification_cancels_by_session_id(self):
        flag = threading.Event()
        adapter._active_runs['s'] = flag
        try:
            with patch.object(adapter, '_respond') as respond:
                adapter._handle_session_cancel(None, {'sessionId': 's'})
                self.assertTrue(flag.is_set())
                respond.assert_not_called()
        finally:
            adapter._active_runs.clear()

    def test_parallel_turn_rejected_and_cancelled_turn_not_published(self):
        author = 'a' * 64
        channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        meta = {'channel_id': channel, 'event_id': 'b' * 64,
                'author_id': author, 'thread_root': None, 'content': 'hello'}
        entered, release = threading.Event(), threading.Event()

        def model(_session, _text, _system, cancelled):
            entered.set()
            self.assertTrue(release.wait(5))
            return 'partial' if cancelled.is_set() else 'reply'

        env = {'BUZZ_CONNECTOR_TRUSTED_HARNESS': '1', 'BUZZ_ACP_RESPOND_TO': 'allowlist',
               'BUZZ_ACP_AGENT_OWNER': author, 'BUZZ_ACP_RESPOND_TO_ALLOWLIST': author,
               'BUZZ_ALLOWED_CHANNELS': channel}
        with tempfile.TemporaryDirectory() as d:
            env['BUZZ_REPLAY_DB'] = d + '/db'
            with patch.dict(os.environ, env), patch.object(adapter, '_verify_agent_target'), \
                 patch.object(adapter, '_call_openclaw', side_effect=model) as call, \
                 patch.object(adapter, '_post_to_buzz') as post, patch.object(adapter, '_error') as error:
                adapter._sessions['s'] = {}
                params = {'sessionId': 's', '_meta': {'megatechnik.buzz.route.v1': meta}}
                thread = threading.Thread(target=adapter._handle_session_prompt, args=(1, params))
                thread.start()
                try:
                    self.assertTrue(entered.wait(5))
                    other = {**meta, 'event_id': 'c' * 64}
                    adapter._handle_session_prompt(2, {'sessionId': 's', '_meta': {'megatechnik.buzz.route.v1': other}})
                    adapter._handle_session_cancel(None, {'sessionId': 's'})
                finally:
                    release.set()
                    thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertEqual(call.call_count, 1)
                self.assertEqual(error.call_count, 2)
                post.assert_not_called()
                self.assertNotIn('s', adapter._active_runs)
