import importlib.util
import os
import unittest
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('handshake_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class HandshakeTests(unittest.TestCase):
    def test_harness_receives_numeric_version_and_no_mcp_capabilities(self):
        with patch.object(adapter, '_respond') as respond:
            adapter._handle_initialize(1, {'protocolVersion': 2, 'clientInfo': {'name': 'buzz-acp'}})
        result = respond.call_args.args[1]
        self.assertIs(type(result['protocolVersion']), int)
        self.assertEqual(result['protocolVersion'], 2)
        self.assertEqual(result['agentCapabilities'], {})
        self.assertIn('agentInfo', result)
