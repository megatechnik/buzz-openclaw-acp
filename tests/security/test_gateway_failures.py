import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('gateway_failure_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class GatewayFailureTests(unittest.TestCase):
    def test_gateway_failures_never_publish_or_retry(self):
        author = 'a' * 64
        channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        failures = [HTTPError('https://gateway.invalid', 401, 'Unauthorized', {}, None),
                    URLError('connection refused'), TimeoutError('timed out')]
        for index, failure in enumerate(failures):
            with self.subTest(failure=type(failure).__name__), tempfile.TemporaryDirectory() as d:
                meta = {'channel_id': channel, 'event_id': str(index + 1) * 64,
                        'author_id': author, 'thread_root': None, 'content': 'hello'}
                env = {'BUZZ_CONNECTOR_TRUSTED_HARNESS': '1', 'BUZZ_ACP_RESPOND_TO': 'allowlist',
                       'BUZZ_ACP_AGENT_OWNER': author, 'BUZZ_ACP_RESPOND_TO_ALLOWLIST': author,
                       'BUZZ_ALLOWED_CHANNELS': channel, 'BUZZ_REPLAY_DB': d + '/replay.db'}
                with patch.dict(os.environ, env), patch.object(adapter, '_verify_agent_target'), \
                     patch.object(adapter, '_open_gateway', side_effect=failure) as gateway, \
                     patch.object(adapter, '_post_to_buzz') as publish, \
                     patch.object(adapter, '_respond') as respond, patch.object(adapter, '_error') as error:
                    session = 'gateway-failure-' + str(index)
                    adapter._sessions[session] = {'history': [], 'system_prompt': ''}
                    params = {'sessionId': session, '_meta': {'megatechnik.buzz.route.v1': meta}}
                    adapter._handle_session_prompt(1, params)
                    adapter._handle_session_prompt(2, params)
                    self.assertEqual(gateway.call_count, 1)
                    publish.assert_not_called()
                    respond.assert_not_called()
                    self.assertEqual(error.call_count, 2)


if __name__ == '__main__':
    unittest.main()
