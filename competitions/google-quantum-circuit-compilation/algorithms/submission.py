"""File layout, fingerprints and safe local assembly for the competition."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import stat
import tempfile
import zipfile

TASKS = ('invsqrt', 'dqi', 'dfthcsos')
CIRCUIT_SUFFIXES = ('.kmb', '.kmx')
ARRAY_KEYS = frozenset({'U', 'W', 'H2_I', 'H1_I', 'Hsym_lower', 'tree_edges'})
ANGLE_PATTERN = re.compile(r'angle_k_([0-9]+)\.(kmb|kmx)')
CHEMISTRY_ARRAYS = 'dfthcsos/submission.npz'
PILOT_PATH = Path(__file__).resolve().parents[1] / 'docs' / 'pilot.json'
BUFFER_SIZE = 1024 * 1024


def pilot_manifest() -> dict:
    return json.loads(PILOT_PATH.read_text(encoding='utf-8'))


def requested_tasks(task: str) -> tuple[str, ...]:
    if task == 'all':
        return TASKS
    if task not in TASKS:
        raise ValueError(f'Unknown task: {task}')
    return (task,)


def _circuit_name(names: list[str], stem: str) -> str:
    matches = [stem + suffix for suffix in CIRCUIT_SUFFIXES if stem + suffix in names]
    if len(matches) != 1:
        raise ValueError(f'{stem}: expected exactly one .kmb or .kmx circuit')
    return matches[0]


def _angle_names(names: list[str]) -> list[str]:
    candidates = [name for name in names
                  if name.startswith('angle_k_') and name.endswith(CIRCUIT_SUFFIXES)]
    by_index = {}
    for name in candidates:
        match = ANGLE_PATTERN.fullmatch(name)
        if match is None:
            raise ValueError(f'Invalid ANGLE filename: {name}')
        index = int(match[1])
        if index in by_index or f'angle_k_{index}.{match[2]}' != name:
            raise ValueError('ANGLE indices must be continuous from 0, with exactly one format per slot')
        by_index[index] = name
    if not by_index or set(by_index) != set(range(len(by_index))):
        raise ValueError('ANGLE indices must be continuous from 0, with exactly one format per slot')
    return [by_index[index] for index in range(len(by_index))]


def circuit_path(root: Path, stem: str) -> Path:
    return root / _circuit_name([p.name for p in root.iterdir() if p.is_file()], stem)


def angle_paths(root: Path) -> list[Path]:
    names = [p.name for p in root.iterdir() if p.is_file()]
    return [root / name for name in _angle_names(names)]


def _directory_members(root: Path, tasks: tuple[str, ...]) -> dict[str, Path]:
    if not root.is_dir():
        raise FileNotFoundError(f'Submission directory is missing: {root}')
    members = {}
    for task in tasks:
        if task == 'dfthcsos':
            paths = [*angle_paths(root / task), root / CHEMISTRY_ARRAYS]
            members.update({path.relative_to(root).as_posix(): path for path in paths})
        else:
            path = circuit_path(root, task)
            members[path.name] = path
    return members


def _archive_members(archive: zipfile.ZipFile) -> list[str]:
    infos = archive.infolist()
    names = [info.filename for info in infos]
    if len(set(names)) != len(names):
        raise ValueError('Duplicate ZIP member')
    for info in infos:
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError(f'Unexpected ZIP member: {info.filename}')
        name = info.filename
        if name in {'dfthcsos/', CHEMISTRY_ARRAYS, *(task + suffix
                    for task in TASKS[:2] for suffix in CIRCUIT_SUFFIXES)}:
            continue
        if name.startswith('dfthcsos/') and ANGLE_PATTERN.fullmatch(name.removeprefix('dfthcsos/')):
            continue
        raise ValueError(f'Unexpected ZIP member: {name}')
    angles = _angle_names([name.removeprefix('dfthcsos/') for name in names
                           if name.startswith('dfthcsos/')])
    if CHEMISTRY_ARRAYS not in names:
        raise ValueError(f'Missing ZIP member: {CHEMISTRY_ARRAYS}')
    return [_circuit_name(names, task) for task in TASKS[:2]] + [
        *(f'dfthcsos/{name}' for name in angles), CHEMISTRY_ARRAYS,
    ]


def _task_of(name: str) -> str:
    return 'dfthcsos' if name.startswith('dfthcsos/') else Path(name).stem


def file_digest(stream: io.IOBase) -> str:
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprint(path: Path) -> str:
    with path.open('rb') as stream:
        return file_digest(stream)


def read_arrays(source) -> dict:
    import numpy as np

    data = np.load(source, allow_pickle=False)
    if not isinstance(data, np.lib.npyio.NpzFile):
        raise ValueError('submission.npz must contain exactly the six official factorization/tree keys')
    with data:
        if len(data.files) != len(ARRAY_KEYS) or set(data.files) != ARRAY_KEYS:
            raise ValueError('submission.npz must contain exactly the six official factorization/tree keys')
        return {key: data[key] for key in sorted(ARRAY_KEYS)}


def load_circuit(source, name: str):
    import kickmix as km

    return km.Circuit.from_file(source, format=Path(name).suffix[1:])


def _circuit_info(source, name: str, resources: bool) -> dict:
    circuit = load_circuit(source, name)
    stats = circuit.operation_statistics()
    report = {'qubits': circuit.num_qubits, 'operations': stats.num_instructions}
    if resources:
        report.update(toffoli_like=stats.num_toffoli_like, t_like=stats.num_t_like)
    return report


def matches_pilot(members: dict[str, str], tasks: tuple[str, ...] = TASKS) -> bool:
    expected = {name: digest for name, digest in pilot_manifest()['members'].items()
                if _task_of(name) in tasks}
    return members == expected


def require_pilot(members: dict[str, str], tasks: tuple[str, ...] = TASKS):
    if not matches_pilot(members, tasks):
        raise ValueError('File names or SHA-256 values differ from the V2.10 Pilot manifest')


def check(source: Path, tasks: tuple[str, ...] = TASKS, *, sdk: bool = False,
          resources: bool = False) -> dict:
    members, circuits = {}, {}
    if source.is_dir():
        for name, path in _directory_members(source, tasks).items():
            members[name] = fingerprint(path)
            if name == CHEMISTRY_ARRAYS:
                read_arrays(path)
            elif sdk or resources:
                circuits[name] = _circuit_info(path, name, resources)
    else:
        with zipfile.ZipFile(source) as archive:
            for name in _archive_members(archive):
                if _task_of(name) not in tasks:
                    continue
                with archive.open(name) as stream:
                    members[name] = file_digest(stream)
                if name == CHEMISTRY_ARRAYS:
                    with archive.open(name) as stream:
                        read_arrays(stream)
                elif sdk or resources:
                    with archive.open(name) as stream:
                        circuits[name] = _circuit_info(stream, name, resources)
    return {
        'status': 'format-checked',
        'tasks': list(tasks),
        'members': members,
        'matches_pilot': matches_pilot(members, tasks),
        'circuits': circuits,
    }


def restore_pilot(archive_path: Path, staged: Path, tasks: tuple[str, ...]):
    with zipfile.ZipFile(archive_path) as archive:
        for name in _archive_members(archive):
            if _task_of(name) not in tasks:
                continue
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output, length=BUFFER_SIZE)


def pack(source: Path, output: Path, *, pilot: bool = False) -> dict:
    files = _directory_members(source, TASKS)
    read_arrays(files[CHEMISTRY_ARRAYS])
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    digests = {}
    with tempfile.TemporaryDirectory(prefix='.qcc-pack-', dir=output.parent) as scratch:
        candidate = Path(scratch) / 'submission.zip'
        with zipfile.ZipFile(candidate, 'w') as archive:
            for name, path in sorted(files.items()):
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                info.file_size = path.stat().st_size
                digest = hashlib.sha256()
                with path.open('rb') as raw, archive.open(info, 'w') as zipped:
                    while block := raw.read(BUFFER_SIZE):
                        zipped.write(block)
                        digest.update(block)
                digests[name] = digest.hexdigest()
        if pilot:
            require_pilot(digests)
        output.hardlink_to(candidate)
    return {'status': 'packed', 'members': digests, 'matches_pilot': matches_pilot(digests)}
