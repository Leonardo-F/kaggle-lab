"""Assemble the stable DQI Pilot with Kickmix 1.0.0."""
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory

import kickmix as km

from .field import DEGREE, ORDER, RADIUS
from .readout import emit_scan
from .schur import (
    SEED_WIDTH,
    SYNDROME_WORDS,
    SYNTHESIS_STEPS,
    emit_affine_frames,
    emit_extraction,
    emit_samples,
    emit_selector,
    emit_synthesis,
)

_SCAN_CHUNK = 64


def _registers(builder):
    # Preserve register IDs even in stages that do not use the classical mask.
    wires = [
        wire
        for i in range(SYNDROME_WORDS)
        for wire in builder.create_quantum_register(DEGREE, f"S{i}")
    ]
    masks = [builder.create_classical_register(DEGREE, f"E{i}") for i in range(ORDER)]
    wires.extend(builder.alloc_qubits(SEED_WIDTH))
    return wires, masks


def _stage(emit, *args):
    builder = km.CircuitBuilder()
    wires, _ = _registers(builder)
    emit(builder, wires, *args)
    return builder.finish_circuit()


def _scan_stage(start, stop):
    builder = km.CircuitBuilder()
    wires, masks = _registers(builder)
    emit_scan(builder, wires, masks, start, stop)
    return builder.finish_circuit()


def _stages():
    yield _stage(emit_samples)
    for i in range(RADIUS - 1):
        yield _stage(emit_extraction, i)
    yield _stage(emit_affine_frames)
    yield _stage(emit_selector)
    for step in SYNTHESIS_STEPS:
        yield _stage(emit_synthesis, step)
    for start in range(0, ORDER, _SCAN_CHUNK):
        yield _scan_stage(start, min(ORDER, start + _SCAN_CHUNK))
    for step in reversed(SYNTHESIS_STEPS):
        yield _stage(emit_synthesis, step, True)
    yield _stage(emit_selector)
    yield _stage(emit_affine_frames)
    for i in reversed(range(RADIUS - 1)):
        yield _stage(emit_extraction, i, True)
    yield _stage(emit_samples, True)


def _read_header(source):
    header = bytearray()
    line = source.readline()
    while line.startswith((b"APPEND_TO_REGISTER ", b"REGISTER ")):
        header.extend(line)
        line = source.readline()
    return header, line


def write_staged_kmb(stages, output: Path):
    """Assemble same-register native stages, then serialize one canonical KMB."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".dqi-", dir=output.parent) as directory:
        temp = Path(directory)
        kmx = temp / "combined.kmx"
        segment = temp / "segment.kmx"
        candidate = temp / "candidate.kmb"
        header = None
        # Stream the text bodies to avoid keeping all native stages in memory.
        # The SDK still parses the combined circuit and writes the final KMB.
        with kmx.open("wb") as combined:
            for stage in stages:
                stage.to_file(segment, format="kmx")
                with segment.open("rb") as source:
                    current_header, first_op = _read_header(source)
                    if header is None:
                        header = current_header
                        combined.write(header)
                    elif current_header != header:
                        raise ValueError("DQI stage register layout differs from the first stage")
                    combined.write(first_op)
                    copyfileobj(source, combined, length=1 << 20)
        if header is None:
            raise ValueError("DQI export requires at least one stage")
        km.Circuit.from_file(kmx, format="kmx").to_file(candidate, format="kmb")
        candidate.replace(output)


def build_pilot(output: Path) -> None:
    """Generate the original DQI V2.7 circuit into a KMB file without contest data."""
    write_staged_kmb(_stages(), output)
