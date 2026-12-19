import importlib.util
import json
import os
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('OPENCLAW_AGENT_ID', 'documentation')
spec = importlib.util.spec_from_file_location('adapter_session_isolation', 'buzz-acp.py')
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class Response:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def __iter__(self):
        return iter([b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n', b'data: [DONE]\n'])

class SessionIsolationTests(unittest.TestCase):
    def test_acp_conversation_keys_stable_and_distinct(self):
        with patch.object(a, 'SESSION_MODE', 'acp-session'), patch.object(a, 'AGENT_ID', 'documentation'), patch.object(a, '_open_gateway', return_value=Response()) as gateway:
            for session in ('conversation-a', 'conversation-a', 'conversation-b'):
                a._call_openclaw(session, 'hello', '', threading.Event())
            bodies = [json.loads(call.args[0].data) for call in gateway.call_args_list]
            self.assertEqual(bodies[0]['user'], bodies[1]['user'])
            self.assertNotEqual(bodies[0]['user'], bodies[2]['user'])
            for body in bodies:
                self.assertEqual(body['model'], 'openclaw/documentation')
                self.assertEqual(len(body['messages']), 1)

    def test_agent_ids_namespace_session_keys(self):
        users = []
        with patch.object(a, 'SESSION_MODE', 'acp-session'), patch.object(a, '_open_gateway', return_value=Response()) as gateway:
            for agent in ('documentation', 'support'):
                with patch.object(a, 'AGENT_ID', agent):
                    a._call_openclaw('shared-acp-id', 'hello', '', threading.Event())
                    users.append(json.loads(gateway.call_args.args[0].data)['user'])
        self.assertNotEqual(*users)

if __name__ == '__main__': unittest.main()
