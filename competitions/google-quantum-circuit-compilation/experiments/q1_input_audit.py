"""Audit the minimal DFTHCSOS inputs for the Q1 comparison gate.

The audit is read-only: it hashes the official verifier tree, checks documented
candidate/checkpoint hashes, and reports whether the Q1 "compare V3.7 with one
self-owned candidate" gate is open.  Missing candidate files are expected on
the roadmap branch; see docs/q1-input-audit.md for the recorded outcome.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / 'docs' / 'q1-input-manifest.json'
SKIP_DIRS = {'.git', '.venv', 'venv', '__pycache__', 'node_modules', '.mypy_cache'}
MAX_SCAN_BYTES = 2 * 1024 ** 3


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _git(*args: str) -> str | None:
    try:
        done = subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _git_bytes(*args: str) -> bytes | None:
    try:
        done = subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True,
                              timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _memory_bytes() -> int | None:
    try:
        done = subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True,
                              text=True, timeout=10)
        if done.returncode == 0 and done.stdout.strip().isdigit():
            return int(done.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemTotal:'):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return None


def _elf_description(path: Path) -> dict | None:
    try:
        with path.open('rb') as stream:
            header = stream.read(20)
    except OSError:
        return None
    if header[:4] != b'\x7fELF':
        return {'format': 'not-ELF'}
    machine = int.from_bytes(header[18:20], 'little')
    return {
        'format': 'ELF', 'bits': 64 if header[4] == 2 else 32,
        'machine': {62: 'x86-64', 183: 'AArch64'}.get(machine, str(machine)),
    }


def _package(name: str) -> dict | None:
    try:
        version = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    record = {'version': version}
    spec = importlib.util.find_spec(name)
    if spec is not None and spec.origin and spec.origin.endswith(('.so', '.pyd', '.dylib')):
        path = Path(spec.origin)
        record['module'] = str(path)
        record['module_sha256'] = sha256(path)
    return record


def environment(data_root: Path) -> dict:
    workspace = ROOT
    disk = shutil.disk_usage(workspace)
    answer = {
        'platform': platform.platform(),
        'machine': platform.machine(),
        'python': platform.python_version(),
        'python_executable': sys.executable,
        'cpu_count': os.cpu_count(),
        'memory_bytes': _memory_bytes(),
        'workspace': str(workspace),
        'data_root': str(data_root),
        'disk': {
            'total_bytes': disk.total, 'used_bytes': disk.used, 'free_bytes': disk.free,
        },
        'packages': {
            'numpy': _package('numpy'),
            'scipy': _package('scipy'),
            'kickmix': _package('kickmix'),
        },
        'official_bundle_kickmix_so': None,
        'notes': [],
    }
    bundled = data_root / 'kickmix' / 'kickmix.so'
    if bundled.is_file():
        answer['official_bundle_kickmix_so'] = {
            'path': str(bundled), 'sha256': sha256(bundled),
            'binary': _elf_description(bundled),
        }
    gate = _git('rev-parse', 'HEAD')
    if gate:
        answer['git_head'] = gate
    return answer


def audit_sources(manifest: dict, data_root: Path) -> list[dict]:
    checked = []
    for source in manifest.get('sources', []):
        path = source['path']
        actual = None
        resolved = None
        if path.startswith('<official>/'):
            resolved = data_root / path.removeprefix('<official>/')
            if resolved.is_file():
                actual = sha256(resolved)
        elif 'git_commit' in source:
            blob = _git_bytes('show', f'{source["git_commit"]}:{source["path"]}')
            if blob is not None:
                actual = hashlib.sha256(blob).hexdigest()
                resolved = f'git:{source["git_commit"]}:{source["path"]}'
        else:
            resolved = ROOT / path
            if resolved.is_file():
                actual = sha256(resolved)
        checked.append({
            'id': source.get('id'), 'path': path,
            'source': str(resolved) if resolved else None,
            'expected_sha256': source.get('sha256'), 'actual_sha256': actual,
            'status': ('match' if actual == source.get('sha256')
                       else 'mismatch' if actual else 'missing'),
        })
    return checked


def _scan_candidate_names(roots: list[Path], names: set[str], data_root: Path):
    """Hash files whose basename is one of the expected candidate filenames."""
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_name: dict[str, list[dict]] = defaultdict(list)
    seen = set()
    scanned = 0
    for root in roots:
        root = root.resolve()
        if not root.is_dir():
            continue
        for current, dirs, files in os.walk(root):
            here = Path(current)
            dirs[:] = [name for name in dirs if name not in SKIP_DIRS
                       and (here / name).resolve() != data_root.resolve()]
            for name in files:
                scanned += 1
                if name not in names:
                    continue
                path = here / name
                try:
                    if path.is_symlink() or not path.is_file():
                        continue
                    if path.stat().st_size > MAX_SCAN_BYTES:
                        continue
                    resolved = str(path.resolve())
                except OSError:
                    continue
                if resolved in seen:
                    continue
                seen.add(resolved)
                try:
                    digest = sha256(path)
                except OSError:
                    continue
                by_hash[digest].append(str(path))
                by_name[name].append({'path': str(path), 'sha256': digest})
    return by_hash, by_name, scanned


def run_audit(data_root: Path, manifest: dict, search_roots: list[Path],
              manifest_path: Path = DEFAULT_MANIFEST) -> dict:
    entries = manifest['entries']
    names = {Path(entry['path']).name for entry in entries
             if entry['group'] != 'official'}
    index, by_name, scanned = _scan_candidate_names(search_roots, names, data_root)

    checked = []
    for entry in entries:
        group, expected = entry['group'], entry['sha256']
        path = entry['path']
        actual = None
        found = None
        if group == 'official':
            candidate = data_root / path
            if candidate.is_file():
                actual = sha256(candidate)
                found = str(candidate)
        else:
            matches = index.get(expected, [])
            if matches:
                actual = expected
                found = matches[0]
                path = matches[0]
            else:
                same_name = by_name.get(Path(entry['path']).name, [])
                if same_name:
                    actual = same_name[0]['sha256']
                    found = same_name[0]['path']
        status = ('match' if actual == expected else
                  'mismatch' if actual is not None else 'missing')
        checked.append({
            'group': group, 'path': path, 'role': entry.get('role'),
            'source': entry.get('source'), 'sha256': expected,
            'required_for_q1': bool(entry.get('required_for_q1')),
            'actual_sha256': actual, 'found_path': found, 'status': status,
        })

    groups: dict[str, dict] = {}
    for group in sorted({entry['group'] for entry in entries}):
        rows = [row for row in checked if row['group'] == group]
        groups[group] = {
            'expected': len(rows),
            'match': sum(row['status'] == 'match' for row in rows),
            'mismatch': sum(row['status'] == 'mismatch' for row in rows),
            'missing': sum(row['status'] == 'missing' for row in rows),
            'required_for_q1': sum(row['required_for_q1'] for row in rows),
        }

    blocking = [row for row in checked
                if row['required_for_q1'] and row['status'] != 'match']
    official_files = sorted(
        path.relative_to(data_root).as_posix() for path in data_root.rglob('*')
        if path.is_file() and path.name != '.DS_Store'
        and '__pycache__' not in path.parts)
    expected_official = {row['path'] for row in checked if row['group'] == 'official'}
    extra = sorted(set(official_files) - expected_official)
    missing = sorted(expected_official - set(official_files))
    sources = audit_sources(manifest, data_root)
    source_failures = [source['id'] for source in sources if source['status'] != 'match']
    official_tree_ok = not extra and not missing
    gate_failures = [f'source:{name}' for name in source_failures]
    gate_failures += [f'official_tree_extra:{name}' for name in extra]
    gate_failures += [f'official_tree_missing:{name}' for name in missing]
    ready = not blocking and not source_failures and official_tree_ok

    return {
        'schema': 1,
        'manifest': {'path': str(manifest_path), 'sha256': sha256(manifest_path)},
        'environment': environment(data_root),
        'search': {
            'roots': [str(root) for root in search_roots],
            'files_scanned': scanned,
            'expected_basenames': sorted(names),
            'candidate_files_seen': {name: rows for name, rows in sorted(by_name.items())},
        },
        'sources': sources,
        'official_tree': {
            'expected_members': manifest.get('official_expected_members'),
            'observed_members': len(official_files),
            'expected_missing_changed': missing,
            'observed_extra': extra,
        },
        'summary': {
            'entries': len(checked),
            'required_for_q1': sum(row['required_for_q1'] for row in checked),
            'required_match': sum(row['required_for_q1'] and row['status'] == 'match'
                                  for row in checked),
            'groups': groups,
        },
        'q1_gate': {
            'ready': ready,
            'blocking_by_group': dict(Counter(row['group'] for row in blocking)),
            'blocking': [{'group': row['group'], 'path': row['path'],
                          'sha256': row['sha256'], 'role': row['role']}
                         for row in blocking],
            'checks': {
                'required_entries_match': not blocking,
                'sources_match': not source_failures,
                'official_tree_exact': official_tree_ok,
            },
            'failures': gate_failures,
        },
        'entries': checked,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument('--search-root', type=Path, action='append', default=[],
                        help='where to look for candidate files by expected basename')
    parser.add_argument('--output', type=Path,
                        help='write the full JSON audit here (default: stdout summary only)')
    parser.add_argument('--require-ready', action='store_true',
                        help='exit 1 when the Q1 input gate is closed')
    args = parser.parse_args()
    data_root = args.data_root.resolve()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    roots = args.search_root or [ROOT]
    report = run_audit(data_root, manifest, [root.resolve() for root in roots],
                       args.manifest.resolve())
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n',
                               encoding='utf-8')
    summary = {key: report[key] for key in ('manifest', 'official_tree', 'summary', 'q1_gate')}
    summary['environment'] = {
        key: report['environment'][key] for key in
        ('platform', 'machine', 'python', 'cpu_count', 'memory_bytes', 'disk', 'packages')
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.require_ready and not report['q1_gate']['ready']:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
