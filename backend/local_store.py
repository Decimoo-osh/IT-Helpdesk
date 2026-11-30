"""Small development-only JSON store with process locks and atomic replacement."""
import copy
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path


def matches(row, filters):
    for key, op, value in filters:
        actual = row.get(key)
        if op == '==' and actual != value:
            return False
        if op == 'array_contains' and value not in (actual or []):
            return False
        if op == 'in' and actual not in value:
            return False
        if op == '>=' and (actual is None or actual < value):
            return False
        if op == '<=' and (actual is None or actual > value):
            return False
    return True


class LocalTransaction:
    def __init__(self, data):
        self.data = data

    def get(self, collection, key):
        return copy.deepcopy(self.data.get(collection, {}).get(key))

    def set(self, collection, key, value):
        self.data.setdefault(collection, {})[key] = copy.deepcopy(dict(value, id=key))

    def query(self, collection, filters=(), limit=50, after=None, descending=True):
        rows = [copy.deepcopy(r) for r in self.data.get(collection, {}).values() if matches(r, filters)]
        rows.sort(key=lambda r: r['id'], reverse=descending)
        if after:
            rows = [r for r in rows if (r['id'] < after if descending else r['id'] > after)]
        return rows[:limit]


class LocalStore:
    def __init__(self, directory):
        path = Path(directory)
        self.path = path if path.is_absolute() else (Path(__file__).resolve().parent / path).resolve()
        self.path.mkdir(parents=True, exist_ok=True)
        self.mutex = threading.RLock()

    @contextmanager
    def locked(self):
        with self.mutex, open(self.path / 'store.lock', 'a+b') as handle:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                if handle.read(1) == b'':
                    handle.write(b'0')
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if os.name == 'nt':
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_UN)

    def run(self, callback):
        with self.locked():
            target = self.path / 'database.json'
            data = json.loads(target.read_text('utf-8')) if target.exists() else {}
            result = callback(LocalTransaction(data))
            temporary = self.path / 'database.tmp'
            temporary.write_text(json.dumps(data, ensure_ascii=False), 'utf-8')
            for attempt in range(5):
                try:
                    os.replace(temporary, target)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02)
            return result

    def get(self, collection, key):
        return self.run(lambda tx: tx.get(collection, key))

    def query(self, collection, filters=(), limit=50, after=None, descending=True):
        return self.run(lambda tx: tx.query(collection, filters, limit, after, descending))

    def count(self, collection, filters=()):
        return self.run(lambda tx: sum(matches(r, filters) for r in tx.data.get(collection, {}).values()))
