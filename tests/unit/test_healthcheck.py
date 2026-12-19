import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('healthcheck', 'docker/healthcheck.py')
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class HealthcheckTests(unittest.TestCase):
    def test_only_live_harness_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            item = proc / '42'
            item.mkdir()
            (item / 'comm').write_text('buzz-acp\n')
            (item / 'status').write_text('State:\tZ (zombie)\n')
            self.assertFalse(health.harness_running(proc))
            (item / 'status').write_text('State:\tS (sleeping)\n')
            self.assertTrue(health.harness_running(proc))
            (item / 'comm').write_text('python3\n')
            self.assertFalse(health.harness_running(proc))
