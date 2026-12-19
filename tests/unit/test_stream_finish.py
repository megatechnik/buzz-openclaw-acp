import importlib.util
import os
import threading
import unittest
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('stream_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class Response:
    def __init__(self, reason): self.reason = reason
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def __iter__(self):
        yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n'
        yield ('data: {"choices":[{"delta":{},"finish_reason":"%s"}]}\n' % self.reason).encode()
        yield b'data: [DONE]\n'


class StreamFinishTests(unittest.TestCase):
    def test_only_normal_finish_is_accepted_when_reason_is_present(self):
        for reason in ('length', 'content_filter', 'tool_calls'):
            with self.subTest(reason=reason), patch.object(adapter, 'urlopen', return_value=Response(reason)), \
                 patch.object(adapter, '_notify') as notify, self.assertRaisesRegex(RuntimeError, 'finish normally'):
                adapter._call_openclaw('s', 'hello', '', threading.Event())
            notify.assert_not_called()
        with patch.object(adapter, 'urlopen', return_value=Response('stop')), patch.object(adapter, '_notify'):
            self.assertEqual(adapter._call_openclaw('s', 'hello', '', threading.Event()), 'partial')
