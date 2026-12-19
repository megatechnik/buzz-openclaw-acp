"""Busy channel rejection must not reserve an unexecuted event."""
import importlib.util
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('OPENCLAW_AGENT_ID', 'documentation')
spec = importlib.util.spec_from_file_location('busy_retry_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)

class BusyRetryTest(unittest.TestCase):
    def test_busy_request_can_be_retried_after_active_turn_finishes(self):
        author, channel = 'a' * 64, 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        started, release = threading.Event(), threading.Event()
        def call(session, message, system, cancel):
            if message == 'first':
                started.set()
                if not release.wait(5):
                    raise TimeoutError()
            return 'ok'
        def request(session, event, content):
            return {'sessionId': session, '_meta': {'megatechnik.buzz.route.v1': {
                'channel_id': channel, 'event_id': event * 64, 'author_id': author,
                'thread_root': None, 'content': content}}}
        with tempfile.TemporaryDirectory() as d:
            env = {'BUZZ_CONNECTOR_TRUSTED_HARNESS': '1', 'BUZZ_ACP_RESPOND_TO': 'allowlist',
                   'BUZZ_ACP_AGENT_OWNER': author, 'BUZZ_ACP_RESPOND_TO_ALLOWLIST': author,
                   'BUZZ_ALLOWED_CHANNELS': channel, 'BUZZ_REPLAY_DB': d + '/replay.db'}
            with patch.dict(os.environ, env), patch.object(adapter, 'SESSION_MODE', 'channel'), \
                 patch.object(adapter, '_verify_agent_target'), patch.object(adapter, '_call_openclaw', side_effect=call) as gateway, \
                 patch.object(adapter, '_post_to_buzz', return_value=True) as publish, \
                 patch.object(adapter, '_respond') as respond, patch.object(adapter, '_error') as error:
                adapter._sessions.update({'s1': {}, 's2': {}})
                worker = threading.Thread(target=adapter._handle_session_prompt, args=(1, request('s1', 'b', 'first')))
                worker.start()
                try:
                    self.assertTrue(started.wait(5))
                    adapter._handle_session_prompt(2, request('s2', 'c', 'second'))
                finally:
                    release.set()
                    worker.join(5)
                self.assertFalse(worker.is_alive())
                adapter._handle_session_prompt(3, request('s2', 'c', 'second'))
                self.assertEqual(gateway.call_count, 2)
                self.assertEqual(publish.call_count, 2)
                self.assertEqual(respond.call_count, 2)
                self.assertEqual(error.call_count, 1)
                self.assertEqual(error.call_args.args[0], 2)
                for key in ('s1', 's2'):
                    adapter._sessions.pop(key, None)

if __name__ == '__main__':
    unittest.main()
