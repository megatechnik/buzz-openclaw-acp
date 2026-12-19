"""Durable fail-closed event reservations for a single connector identity.

A reserved event is never retried automatically: a process crash can leave
an unknown publication outcome. Operators must investigate before reset.
"""
import sqlite3
import threading

class ReplayGuard:
    def __init__(self, path):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=5, check_same_thread=False)
        self._db.execute('PRAGMA journal_mode=WAL')
        self._db.execute('PRAGMA synchronous=FULL')
        self._db.execute('CREATE TABLE IF NOT EXISTS events (event_id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN (\'reserved\', \'published\', \'failed\')))')
        self._db.commit()

    def reserve(self, event_id):
        with self._lock, self._db:
            cur = self._db.execute('INSERT OR IGNORE INTO events(event_id,state) VALUES (?,?)', (event_id, 'reserved'))
            return cur.rowcount == 1

    def finish(self, event_id, published):
        with self._lock, self._db:
            cur = self._db.execute('UPDATE events SET state=? WHERE event_id=? AND state=\'reserved\'', ('published' if published else 'failed', event_id))
            if cur.rowcount != 1:
                raise ValueError('event is not reserved')

    def close(self):
        with self._lock:
            self._db.close()
