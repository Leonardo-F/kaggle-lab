"""Partition canonical KMB v2 DQI circuits without changing their operation streams.

The packet layout is specified at
https://github.com/quantumlib/Qualtran/blob/main/docs/kickmix/kickmix_binary_format.md.
"""
from dataclasses import dataclass
import json
from pathlib import Path
from struct import Struct
from tempfile import TemporaryDirectory

import numpy as np

from algorithms.submission import fingerprint

_MAGIC = bytes.fromhex("d750c7d5c329d326e3cc9f6834f2b8bf")
_HEADER = Struct("<16s4I9Q")
_PACKET = Struct("<QQ")
_REGISTER = Struct("<II")
_REGISTER_QUBIT = 1 << 31
_OPERAND_GROUPS = (0, 0, 0, 1, 1, 2, 3, 4)
_PUSH = 0x81
_POP = 0x01
_UNSUPPORTED = (0x06, 0x13, 0x93)  # INFO_TAG and both forms of Z_POW.
DEFAULT_CHUNK_OPS = 6_000_000


@dataclass(frozen=True)
class _Layout:
    widths: tuple[int, int]
    ops: int
    counts: tuple[int, ...]
    register_count: int
    registers: bytes
    register_widths: tuple[int, int]
    streams: tuple[tuple[int, int], ...]


def _read_exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("truncated KMB packet")
    return data


def _read_layout(path):
    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        stream.seek(0)
        magic, version, qubits, bits, register_count, ops, *counts = _HEADER.unpack(
            _read_exact(stream, _HEADER.size)
        )
        if (magic, version) != (_MAGIC, 2) or ops == 0:
            raise ValueError("expected a nonempty KMB v2 circuit")
        if any(counts[5:]):
            raise ValueError("KMB rotation and info-tag packets are unsupported")
        counts = tuple(counts[:5])
        registers = bytearray()
        register_qubits = register_bits = 0
        for _ in range(register_count):
            header = _read_exact(stream, _PACKET.size)
            kind, length = _PACKET.unpack(header)
            if kind != 0 or length < _REGISTER.size or length > size - stream.tell():
                raise ValueError("invalid KMB register packet")
            payload = _read_exact(stream, length)
            name_length, register_length = _REGISTER.unpack_from(payload)
            offset = _REGISTER.size + name_length
            if length != offset + 4 * register_length:
                raise ValueError("invalid KMB register length")
            ids = np.frombuffer(payload, dtype="<u4", offset=offset)
            quantum = ids >= _REGISTER_QUBIT
            if quantum.any():
                register_qubits = max(register_qubits, int(ids[quantum].max()) - _REGISTER_QUBIT + 1)
            if (~quantum).any():
                register_bits = max(register_bits, int(ids[~quantum].max()) + 1)
            registers.extend(header + payload)
        streams = []
        lengths = (ops, *(4 * counts[group] for group in _OPERAND_GROUPS), 0, 8)
        for kind, expected in enumerate(lengths, 1):
            actual_kind, length = _PACKET.unpack(_read_exact(stream, _PACKET.size))
            if actual_kind != kind or length != expected or length > size - stream.tell():
                raise ValueError(f"invalid KMB packet {kind} type or length")
            if kind <= 9:
                streams.append((stream.tell(), length))
                stream.seek(length, 1)
            elif kind == 11 and _read_exact(stream, length) != bytes(8):
                raise ValueError("KMB info-tag packet is not empty")
        if stream.tell() != size:
            raise ValueError("unexpected data after the KMB packets")
    return _Layout((qubits, bits), ops, counts, register_count, bytes(registers),
                   (register_qubits, register_bits), tuple(streams))


def _map_streams(path, layout):
    rows = []
    for i, (offset, length) in enumerate(layout.streams):
        dtype = np.dtype("u1" if i == 0 else "<u4")
        rows.append(
            np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=(length // dtype.itemsize,))
            if length else np.empty(0, dtype=dtype)
        )
    return rows


def _depth(opcodes):
    depth = np.cumsum((opcodes == _PUSH).astype(np.int8) - (opcodes == _POP), dtype=np.int32)
    if depth.min(initial=0) < 0:
        raise ValueError("condition stack underflow in KMB operation stream")
    return depth


def _operand_counts(opcodes):
    if any(np.any(opcodes == op) for op in _UNSUPPORTED):
        raise ValueError("KMB rotation and info-tag operations are unsupported")
    qubits = opcodes & 0x30
    return tuple(int(np.count_nonzero(qubits == kind)) for kind in (0x30, 0x20, 0x10)) + (
        int(np.count_nonzero(opcodes & 0x40)), int(np.count_nonzero(opcodes & 0x80)),
    )


def _widths(streams, register_widths):
    return tuple(
        max(width, *(int(row.max()) + 1 if row.size else 0 for row in rows))
        for width, rows in zip(register_widths, (streams[1:7], streams[7:9]))
    )


def _write_part(path, layout, streams, counts, widths):
    with path.open("wb") as stream:
        stream.write(_HEADER.pack(_MAGIC, 2, *widths, layout.register_count, len(streams[0]),
                                  *counts, 0, 0, 0))
        stream.write(layout.registers)
        for kind, payload in enumerate(streams, 1):
            stream.write(_PACKET.pack(kind, payload.nbytes))
            stream.write(payload)
        stream.write(_PACKET.pack(10, 0))
        stream.write(_PACKET.pack(11, 8))
        stream.write(bytes(8))


def _summary(source, layout):
    return {
        "source_sha256": fingerprint(source),
        "qubits": layout.widths[0],
        "bits": layout.widths[1],
        "ops": layout.ops,
        "max_toffoli": layout.counts[0],
    }


def split(source: Path, directory: Path, chunk_ops: int = DEFAULT_CHUNK_OPS) -> dict:
    """Write fresh packets and verify their on-disk contents against the source."""
    if chunk_ops <= 0:
        raise ValueError("chunk operation limit must be positive")
    if directory.exists():
        raise FileExistsError(directory)
    layout = _read_layout(source)
    streams = _map_streams(source, layout)
    counters = [0] * 5
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".dqi-packets-", dir=directory.parent) as temporary:
        staged = Path(temporary) / "packets"
        staged.mkdir()
        chunks = []
        start = 0
        while start < layout.ops:
            limit = min(start + chunk_ops, layout.ops)
            depth = _depth(streams[0][start:limit])
            cuts = np.flatnonzero(depth == 0)
            if cuts.size == 0:
                raise ValueError("no closed condition stack within --chunk-ops")
            end = start + int(cuts[-1]) + 1
            opcodes = streams[0][start:end]
            counts = _operand_counts(opcodes)
            operands = [
                stream[counters[group]:counters[group] + counts[group]]
                for stream, group in zip(streams[1:], _OPERAND_GROUPS)
            ]
            payloads = [opcodes, *operands]
            qubits, bits = _widths(payloads, layout.register_widths)
            name = f"{len(chunks):03d}.kmb"
            _write_part(staged / name, layout, payloads, counts, (qubits, bits))
            chunks.append({"path": name, "start": start, "end": end, "counts": list(counts), "Q": qubits, "B": bits})
            counters = [used + count for used, count in zip(counters, counts)]
            start = end
        manifest = {**_summary(source, layout), "chunks": chunks, "packet_streams_identical": True}
        (staged / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify_equivalence(source, staged)
        if directory.exists():
            raise FileExistsError(directory)
        staged.rename(directory)
    return manifest


def verify_equivalence(source: Path, directory: Path) -> dict:
    """Recheck source hash, condition depth, metadata and byte equality of all streams."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    original = _read_layout(source)
    if any(manifest.get(key) != value for key, value in _summary(source, original).items()):
        raise ValueError("packet manifest does not match the source KMB")
    source_streams = _map_streams(source, original)
    start = 0
    consumed = [0] * 5
    widest_qubits = widest_bits = 0
    for i, row in enumerate(manifest["chunks"]):
        name = f"{i:03d}.kmb"
        if row.get("path") != name:
            raise ValueError("unexpected KMB packet filename")
        piece = directory / name
        layout = _read_layout(piece)
        streams = _map_streams(piece, layout)
        opcodes = streams[0]
        counts = _operand_counts(opcodes)
        widths = _widths(streams, layout.register_widths)
        end = start + len(opcodes)
        if (
            row != {"path": name, "start": start, "end": end, "counts": list(counts),
                    "Q": widths[0], "B": widths[1]}
            or layout.widths != widths or layout.counts != counts or layout.registers != original.registers
        ):
            raise ValueError(f"packet layout differs at {name}")
        if _depth(opcodes)[-1] != 0:
            raise ValueError(f"KMB packet {name} crosses an open condition")
        source_parts = [source_streams[0][start:end]]
        source_parts.extend(
            stream[consumed[group]:consumed[group] + counts[group]]
            for stream, group in zip(source_streams[1:], _OPERAND_GROUPS)
        )
        if not all(np.array_equal(actual, expected) for actual, expected in zip(streams, source_parts)):
            raise ValueError(f"packet stream differs from the source at {name}")
        consumed = [used + count for used, count in zip(consumed, counts)]
        widest_qubits = max(widest_qubits, widths[0])
        widest_bits = max(widest_bits, widths[1])
        start = end
    if (start, tuple(consumed), (widest_qubits, widest_bits)) != (original.ops, original.counts, original.widths):
        raise ValueError("packet streams do not cover the source circuit")
    if manifest.get("packet_streams_identical") is not True:
        raise ValueError("packet manifest is missing its equivalence marker")
    return manifest
