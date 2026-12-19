import importlib.util
import os
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('publication_adapter', 'buzz-acp.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class PublicationTests(unittest.TestCase):
    def test_content_is_stdin_and_reply_target_is_explicit(self):
        content = 'sensitive content $(do-not-run)'
        with patch.object(adapter.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertTrue(adapter._post_to_buzz('channel', content, 'event'))
        args, kwargs = run.call_args
        self.assertEqual(args[0][1:], ['messages', 'send', '--channel', 'channel', '--content', '-', '--reply-to', 'event'])
        self.assertNotIn(content, args[0])
        self.assertEqual(kwargs['input'], content)
        self.assertNotIn('shell', kwargs)

    def test_failure_and_timeout_are_not_success(self):
        for result in (SimpleNamespace(returncode=1), subprocess.TimeoutExpired('buzz', 30)):
            with self.subTest(result=result), patch.object(adapter.subprocess, 'run') as run:
                if isinstance(result, Exception):
                    run.side_effect = result
                else:
                    run.return_value = result
                self.assertFalse(adapter._post_to_buzz('channel', 'content', 'event'))

    def test_missing_channel_never_executes_cli(self):
        with patch.object(adapter.subprocess, 'run') as run:
            self.assertFalse(adapter._post_to_buzz('', 'content', 'event'))
            run.assert_not_called()

    def test_gateway_credentials_are_not_in_cli_environment(self):
        with patch.dict(os.environ, {'OPENCLAW_API_KEY': 'fake-secret',
                                    'OPENCLAW_API_KEY_FILE': '/secret/fake',
                                    'BUZZ_PRIVATE_KEY': 'fake-buzz-key'}), \
             patch.object(adapter.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertTrue(adapter._post_to_buzz('channel', 'content', 'event'))
            env = run.call_args.kwargs['env']
            self.assertNotIn('OPENCLAW_API_KEY', env)
            self.assertNotIn('OPENCLAW_API_KEY_FILE', env)
            self.assertEqual(env['BUZZ_PRIVATE_KEY'], 'fake-buzz-key')
