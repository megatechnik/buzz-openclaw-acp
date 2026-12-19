import importlib.util
import json
import os
import threading
import unittest
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('size_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class Response:
    def __init__(self, token): self.token = token
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def __iter__(self):
        yield ('data: ' + json.dumps({'choices': [{'delta': {'content': self.token}}]}) + '\n').encode()
        yield b'data: [DONE]\n'


class ReplySizeTests(unittest.TestCase):
    def test_oversized_utf8_reply_is_rejected(self):
        with patch.object(adapter, 'urlopen', return_value=Response('ä' * 524289)):
            with self.assertRaisesRegex(RuntimeError, 'size limit'):
                adapter._call_openclaw('s', 'hello', '', threading.Event())

    def test_non_string_content_is_rejected(self):
        with patch.object(adapter, 'urlopen', return_value=Response({'bad': True})):
            with self.assertRaisesRegex(RuntimeError, 'Invalid OpenClaw content'):
                adapter._call_openclaw('s', 'hello', '', threading.Event())
