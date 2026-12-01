"""SQLite checkpoints for completed scans and actual per-puzzle layouts."""
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def fingerprint(mode, sizes, horizon, seed, budget, input_sha256):
    sources = [p for p in (ROOT / 'algorithms').rglob('*') if p.suffix in ('.py', '.cpp', '.cjs')]
    sources += [ROOT / name for name in ('simulator/bands.js', 'simulator/packing-core.js',
                                        'vendor/metric_v20.py', 'experiments/benchmark.py')]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(sources) if path.is_file()}
    tools = {}
    for executable in ('g++', 'node'):
        command = shutil.which(executable)
        if command:
            line = subprocess.check_output([command, '--version'], text=True).splitlines()[0]
            tools[executable] = {'path': str(Path(command).resolve()), 'version': line}
    packages = {}
    dependencies = set()
    if budget.crop or budget.optimizers:
        dependencies.update(('numpy', 'scipy'))
    if mode == 'refine':
        dependencies.update(('mpmath', 'pandas'))
    for dependency in sorted(dependencies):
        packages[dependency] = version(dependency)
    return {
        'schema': 1, 'mode': mode, 'sizes': list(sizes), 'horizon': horizon,
        'seed': seed, 'budget': asdict(budget), 'input_sha256': input_sha256,
        'source_sha256': hashes, 'python': sys.version, 'platform': platform.platform(),
        'tools': tools, 'packages': packages,
        'threads': {key: os.environ.get(key) for key in
                    ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')},
    }


@contextmanager
def checkpoint_file(path, manifest):
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path) if path is not None else ':memory:', timeout=30)
    try:
        connection.execute('PRAGMA journal_mode=WAL')
        yield Checkpoint(connection, manifest)
    finally:
        connection.close()


class Checkpoint:
    def __init__(self, connection, manifest):
        self.connection = connection
        with connection:
            connection.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            connection.execute('CREATE TABLE IF NOT EXISTS scan (method TEXT, k INTEGER, payload TEXT NOT NULL, PRIMARY KEY(method,k))')
            connection.execute('CREATE TABLE IF NOT EXISTS puzzle (n INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
            value = json.dumps(manifest, sort_keys=True, allow_nan=False)
            connection.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', ('run', value))
            if self.get_meta('run') != value:
                raise ValueError('Checkpoint inputs, source, toolchain or work limits differ')

    def get_meta(self, key):
        row = self.connection.execute('SELECT payload FROM meta WHERE key=?', (key,)).fetchone()
        return row[0] if row else None

    def put_meta(self, key, value):
        with self.connection:
            self.connection.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', (key, value))

    def get_scan(self, method, k):
        row = self.connection.execute('SELECT payload FROM scan WHERE method=? AND k=?', (method, k)).fetchone()
        return row[0] if row else None

    def put_scan(self, method, k, payload):
        with self.connection:
            self.connection.execute('INSERT OR IGNORE INTO scan VALUES (?,?,?)', (method, k, payload))

    def finished(self):
        return {n for n, in self.connection.execute('SELECT n FROM puzzle')}

    def put_puzzle(self, n, candidates, details):
        def pose(tile):
            return [tile.x, tile.y, tile.angle, tile.x_text, tile.y_text, tile.angle_text]

        saved = [{'tiles': [pose(tile) for tile in c.tiles], 'method': c.method,
                  'parameters': c.parameters, 'side': c.side, 'source_n': c.source_n} for c in candidates]
        payload = json.dumps({'candidates': saved, 'details': details}, allow_nan=False)
        with self.connection:
            self.connection.execute('INSERT OR IGNORE INTO puzzle VALUES (?,?)', (n, payload))

    def results(self):
        for n, payload in self.connection.execute('SELECT n,payload FROM puzzle ORDER BY n'):
            yield n, json.loads(payload)
