import os
import subprocess
import unittest

class ThreadGuardTests(unittest.TestCase):
    def run_entry(self, **values):
        env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), **values}
        return subprocess.run(['sh', 'docker/entrypoint.sh'], env=env, text=True, capture_output=True, timeout=5)

    def test_trusted_harness_rejects_missing_or_channel_scoped_policy(self):
        for policy in ('', 'channel'):
            with self.subTest(policy=policy):
                result = self.run_entry(BUZZ_CONNECTOR_TRUSTED_HARNESS='1', BUZZ_CONNECTOR_STRUCTURED_ROUTE='1', BUZZ_ACP_SESSION_POLICY=policy)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('thread-scoped sessions', result.stderr)

    def test_trusted_harness_rejects_missing_structured_route(self):
        result = self.run_entry(BUZZ_CONNECTOR_TRUSTED_HARNESS='1', BUZZ_ACP_SESSION_POLICY='thread')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('structured routes', result.stderr)

    def test_thread_config_passes_guard_and_reaches_secret_check(self):
        result = self.run_entry(BUZZ_CONNECTOR_TRUSTED_HARNESS='1', BUZZ_CONNECTOR_STRUCTURED_ROUTE='1', BUZZ_ACP_SESSION_POLICY='thread')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Buzz identity is required', result.stderr)
