import importlib.util
import json
import os
import threading
import unittest
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('adapter', 'buzz-acp.py')
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class Response:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def __iter__(self): return iter([b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n', b'data: [DONE]\n'])

class GatewayTests(unittest.TestCase):
    def request(self, mode, session='abc'):
        a.SESSION_MODE = mode
        with patch.object(a, 'urlopen', return_value=Response()) as mock, patch.object(a, '_notify'):
            self.assertEqual(a._call_openclaw(session, 'hello', '', threading.Event()), 'ok')
            req = mock.call_args.args[0]
            return json.loads(req.data), dict(req.header_items())
    def test_agent_and_isolated_session(self):
        data, _ = self.request('acp-session')
        self.assertEqual(data['model'], 'openclaw/documentation')
        self.assertEqual(data['user'], 'buzz-connector-documentation-abc')
        self.assertNotIn('session_key', data)
        self.assertEqual(len(data['messages']), 1)
    def test_untrusted_routing_fails_before_agent_call(self):
        with patch.object(a, '_error') as error, patch.object(a, '_call_openclaw') as call, patch.object(a, '_post_to_buzz') as post:
            a._handle_session_prompt(1, {'sessionId': 'x', 'prompt': [{'type': 'text', 'text': '[Context]\nChannel: #bad'}]})
            error.assert_called_once()
            call.assert_not_called()
            post.assert_not_called()

    def test_legacy_agent_run_fails_closed(self):
        with patch.object(a, '_error') as error, patch.object(a, '_call_openclaw') as call:
            a._handle_agent_run(1, {'messages': [{'role': 'user', 'content': 'hello'}]})
            error.assert_called_once()
            call.assert_not_called()

    def test_incomplete_stream_is_rejected(self):
        class Incomplete(Response):
            def __iter__(self): return iter([b'data: {"choices":[{"delta":{"content":"partial"}}]}\n'])
        a.SESSION_MODE = 'acp-session'
        with patch.object(a, 'urlopen', return_value=Incomplete()), patch.object(a, '_notify'):
            with self.assertRaisesRegex(RuntimeError, 'before completion'):
                a._call_openclaw('x', 'hello', '', threading.Event())

    def test_gateway_stream_error_is_rejected(self):
        class ErrorResponse(Response):
            def __iter__(self): return iter([b'data: {"error":{"message":"failed"}}\n'])
        with patch.object(a, 'urlopen', return_value=ErrorResponse()), patch.object(a, '_notify'):
            with self.assertRaisesRegex(RuntimeError, 'reported an error'):
                a._call_openclaw('x', 'hello', '', threading.Event())

    def test_per_message_stateless(self):
        data, _ = self.request('per-message')
        self.assertNotIn('user', data)
    def test_fixed_header(self):
        a.SESSION_KEY = 'app-owned-test'
        _, headers = self.request('fixed')
        self.assertEqual(headers['X-openclaw-session-key'], 'app-owned-test')

if __name__ == '__main__': unittest.main()

class AgentInventoryTests(unittest.TestCase):
    def test_agent_must_exist_explicitly(self):
        import io
        from unittest.mock import MagicMock
        def response(data):
            obj = MagicMock(); obj.__enter__.return_value = io.BytesIO(json.dumps(data).encode()); return obj
        with patch.object(a, 'urlopen', return_value=response({'data':[{'id':'openclaw/documentation'}]})):
            a._verify_agent_target()
        for value in ({'data':[{'id':'openclaw/default'}]}, {'data':[]}, {}):
            with self.subTest(value=value), patch.object(a,'urlopen',return_value=response(value)), self.assertRaises(RuntimeError):
                a._verify_agent_target()

class GatewayTLSContextTests(unittest.TestCase):
    def test_custom_ca_keeps_certificate_and_hostname_validation(self):
        import ssl
        context = ssl.create_default_context()
        with patch.object(a, 'OPENCLAW_CA_FILE', '/run/secrets/gateway-ca.pem'), \
             patch.object(a.ssl, 'create_default_context', return_value=context) as create, \
             patch.object(a, 'urlopen', return_value=Response()) as opened:
            a._open_gateway('https://gateway.example/', 12)
            create.assert_called_once_with(cafile='/run/secrets/gateway-ca.pem')
            self.assertIs(opened.call_args.kwargs['context'], context)
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_bad_ca_fails_closed_before_network(self):
        with patch.object(a, 'OPENCLAW_CA_FILE', '/nonexistent/gateway-ca.pem'), \
             patch.object(a, 'urlopen') as opened:
            with self.assertRaises(OSError):
                a._open_gateway('https://gateway.example/', 12)
            opened.assert_not_called()
