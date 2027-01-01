import os
from app import worker
from app.security import cipher

def test_key_rotation(monkeypatch):
    monkeypatch.setenv("ENCRYPTION_KEY", "o" * 40)
    old = cipher().encrypt(b"secret")
    monkeypatch.setenv("ENCRYPTION_KEY", "n" * 40 + "," + "o" * 40)
    assert cipher().decrypt(old) == b"secret"

def test_scheduled_worker_stops_when_queue_is_empty():
    class Context:
        def get_remaining_time_in_millis(self): return 300_000
    worker.handler({}, Context())
