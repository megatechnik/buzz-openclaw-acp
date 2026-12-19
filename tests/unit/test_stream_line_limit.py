import importlib.util
import io
import os
import unittest

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('line_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class StreamLineLimitTests(unittest.TestCase):
    def test_bounded_read_and_limit(self):
        self.assertEqual(list(adapter._bounded_stream_lines(io.BytesIO(b'a\nb\n'), 2)), [b'a\n', b'b\n'])
        with self.assertRaisesRegex(RuntimeError, 'line exceeds'):
            list(adapter._bounded_stream_lines(io.BytesIO(b'abcde\n'), 4))
