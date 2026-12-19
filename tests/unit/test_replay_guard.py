import os
import subprocess
import sys
import tempfile
import threading
import unittest
from replay_guard import ReplayGuard

class ReplayGuardTests(unittest.TestCase):
    def test_persistent_and_concurrent_reservations(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'state.sqlite')
            a, b = ReplayGuard(path), ReplayGuard(path)
            results = []
            ts = [threading.Thread(target=lambda g=g: results.append(g.reserve('a'*64))) for g in (a,b)]
            for t in ts: t.start()
            for t in ts: t.join()
            self.assertEqual(sorted(results), [False, True])
            a.close(); b.close()
            c = ReplayGuard(path)
            self.assertFalse(c.reserve('a'*64))
            c.finish('a'*64, True)
            self.assertFalse(c.reserve('a'*64))
            with self.assertRaises(ValueError): c.finish('a'*64, True)
            c.close()
    def test_failed_never_automatically_retried(self):
        g = ReplayGuard(':memory:')
        self.assertTrue(g.reserve('b'*64))
        g.finish('b'*64, False)
        self.assertFalse(g.reserve('b'*64))
        g.close()

    def test_failed_and_unfinished_reservations_survive_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'state.sqlite')
            guard = ReplayGuard(path)
            self.assertTrue(guard.reserve('c' * 64))
            guard.finish('c' * 64, False)
            self.assertTrue(guard.reserve('d' * 64))
            guard.close()
            guard = ReplayGuard(path)
            self.assertFalse(guard.reserve('c' * 64))
            self.assertFalse(guard.reserve('d' * 64))
            self.assertTrue(guard.reserve('e' * 64))
            guard.close()

    def test_reservation_survives_abrupt_process_exit(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'state.sqlite')
            script = (
                'import os, sys; from replay_guard import ReplayGuard; '
                'g = ReplayGuard(sys.argv[1]); assert g.reserve("f" * 64); '
                'os._exit(0)'
            )
            subprocess.run([sys.executable, '-c', script, path], check=True)
            guard = ReplayGuard(path)
            self.assertFalse(guard.reserve('f' * 64))
            guard.close()
