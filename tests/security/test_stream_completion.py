"""Fail closed on truncated or incomplete streaming responses."""
import importlib.util
import os
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault("OPENCLAW_AGENT_ID", "documentation")
spec = importlib.util.spec_from_file_location("stream_security_adapter", "buzz-acp.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)

class Response:
    def __init__(self, lines): self.lines = lines
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def __iter__(self): return iter(self.lines)

class StreamCompletionSecurity(unittest.TestCase):
    def test_requires_both_stop_and_done(self):
        token = b'data: {"choices":[{"delta":{"content":"ok"}}]}\n'
        stop = b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n'
        done = b'data: [DONE]\n'
        for lines in ([token, done], [token, stop], [token]):
            with self.subTest(lines=lines), patch.object(adapter, 'urlopen', return_value=Response(lines)):
                with self.assertRaisesRegex(RuntimeError, 'before completion'):
                    adapter._call_openclaw('s', 'hello', '', threading.Event())
        with patch.object(adapter, 'urlopen', return_value=Response([token, stop, done])):
            self.assertEqual(adapter._call_openclaw('s', 'hello', '', threading.Event()), 'ok')

    def test_rejects_mismatched_choice_and_data_after_stop(self):
        done = b'data: [DONE]\n'
        stop = b'data: {"choices":[{"index":0,"finish_reason":"stop"}]}\n'
        token = b'data: {"choices":[{"index":0,"delta":{"content":"late"}}]}\n'
        wrong = b'data: {"choices":[{"index":1,"finish_reason":"stop"}]}\n'
        multiple = b'data: {"choices":[{"index":0},{"index":1,"finish_reason":"stop"}]}\n'
        for lines in ([wrong, done], [multiple, done], [stop, token, done]):
            with self.subTest(lines=lines), patch.object(adapter, 'urlopen', return_value=Response(lines)):
                with self.assertRaises(RuntimeError):
                    adapter._call_openclaw('s', 'hello', '', threading.Event())

    def test_rejects_errors_and_non_normal_finish_before_done(self):
        done = b'data: [DONE]\n'
        bad_frames = (
            b'data: {invalid json}\n',
            b'data: {"error":{"message":"failure"}}\n',
            b'data: {"choices":[{"index":0,"finish_reason":"length"}]}\n',
            b'data: {"choices":[{"index":0,"finish_reason":"content_filter"}]}\n',
        )
        for frame in bad_frames:
            with self.subTest(frame=frame), patch.object(adapter, 'urlopen', return_value=Response([frame, done])):
                with self.assertRaises(RuntimeError):
                    adapter._call_openclaw('s', 'hello', '', threading.Event())

if __name__ == '__main__': unittest.main()
