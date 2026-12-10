"""Resume default-budget DQI replay using the local official verifier and KMB slices."""
from collections import Counter
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from algorithms.submission import fingerprint


def _load_verifier(data_root):
    path = (data_root / "verifiers" / "dqi" / "verify_submission_dqi.py").resolve()
    if not path.is_file():
        raise FileNotFoundError("point --data-root at the extracted Starter Kit with the DQI verifier")
    digest = fingerprint(path)
    name = "_qcc_official_dqi_" + digest
    specification = spec_from_file_location(name, path)
    module = module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module, digest


def _batch_tasks(shots, batch_size, seed):
    import numpy as np

    count = shots // batch_size
    seeds = np.random.SeedSequence(seed, pool_size=8).generate_state(8 * count, dtype=np.uint64)
    # The official runner packs four uint64 words per seed, with one seed
    # for sampling and a separate seed for Kickmix measurement outcomes.
    return [
        (i * batch_size, int.from_bytes(pair[0], "little"), int.from_bytes(pair[1], "little"))
        for i, pair in enumerate(seeds.reshape(count, 2, 4))
    ]


def _validate_record(row, tasks_by_start, completed, config):
    if not isinstance(row, dict):
        raise ValueError("invalid DQI checkpoint record")
    task, result = row.get("task"), row.get("result")
    if not isinstance(task, list) or len(task) != 3 or any(type(x) is not int for x in task):
        raise ValueError("invalid DQI checkpoint task")
    start = task[0]
    if start in completed or tasks_by_start.get(start) != tuple(task):
        raise ValueError("duplicate or mismatched DQI checkpoint seed")
    batch_size = config["batch_size"]
    if (
        not isinstance(result, list) or len(result) != 4
        or any(type(value) is not int or value < 0 for value in result[:3])
        or result[0] + result[1] > batch_size
        or not isinstance(result[3], dict)
        or any(type(value) is not int or value < 0 for value in result[3].values())
    ):
        raise ValueError("invalid DQI checkpoint result")
    operations = result[3]
    # Kickmix groups conditioned and unconditioned gates in the same categories.
    if result[2] != sum(operations.get(gate, 0) for gate in ("CCX", "CCZ", "CSWAP")):
        raise ValueError("DQI checkpoint Toffoli total differs from its operation counts")
    if "num_ops" in config and sum(operations.values()) > config["num_ops"] * batch_size:
        raise ValueError("DQI checkpoint exceeds the maximum operations for a batch")
    if "max_toffoli_count" in config and result[2] > config["max_toffoli_count"] * batch_size:
        raise ValueError("DQI checkpoint exceeds the maximum Toffoli count for a batch")
    return start, result


@contextmanager
def _checkpoint(path, config, tasks):
    try:
        import fcntl
    except ImportError as cause:
        raise RuntimeError("resumable DQI checkpoint locking requires a POSIX platform") from cause

    path.parent.mkdir(parents=True, exist_ok=True)
    completed = {}
    tasks_by_start = {task[0]: task for task in tasks}
    with path.open("a+b") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as cause:
            raise ValueError("DQI checkpoint is already in use") from cause

        def append(row):
            stream.seek(0, os.SEEK_END)
            stream.write(json.dumps(row, sort_keys=True).encode("utf-8") + b"\n")
            stream.flush()
            os.fsync(stream.fileno())

        stream.seek(0)
        header = stream.readline()
        if not header:
            append(config)
        elif not header.endswith(b"\n") or json.loads(header) != config:
            raise ValueError("DQI checkpoint configuration does not match this run")
        while True:
            position = stream.tell()
            line = stream.readline()
            if not line:
                break
            if not line.endswith(b"\n"):
                # A killed writer may leave a partial final record. Its batch
                # has no durable receipt, so truncate it and replay that batch.
                stream.truncate(position)
                break
            start, result = _validate_record(json.loads(line), tasks_by_start, completed, config)
            completed[start] = result

        def record(task, result):
            row = {"task": list(task), "result": list(result)}
            start, validated = _validate_record(row, tasks_by_start, completed, config)
            append(row)
            completed[start] = validated

        yield completed, record


class _Replay:
    def __init__(self, official, spec, batch_size, directory, manifest):
        import kickmix as km

        self.official = official
        self.spec = spec
        self.batch_size = batch_size
        self.parts = []
        operations = max_toffoli = 0
        for row in manifest["chunks"]:
            circuit = km.Circuit.from_file(directory / row["path"], format="kmb")
            stats = circuit.operation_statistics()
            if len(circuit) != row["end"] - row["start"] or "Z_POW" in stats:
                raise ValueError("Kickmix rejected the expected DQI packet layout")
            operations += len(circuit)
            max_toffoli += stats.num_toffoli_like
            self.parts.append(circuit)
        self.layout = max(self.parts, key=lambda circuit: circuit.num_qubits)
        max_bits = max(circuit.num_bits for circuit in self.parts)
        if (
            (operations, max_toffoli) != (manifest["ops"], manifest["max_toffoli"])
            or (self.layout.num_qubits, max_bits) != (manifest["qubits"], manifest["bits"])
        ):
            raise ValueError("Kickmix resource counts disagree with the DQI packets")
        syndrome, mask, self.ancilla = official.validate_registers(self.layout, spec)
        self.syndrome, self.mask = km.array(syndrome), km.array(mask)
        self.probabilities = official.optimal_dqi_weights(spec.m, spec.max_errors, spec.degree, spec.r) ** 2
        self.tables = official.FieldTables(km.GF2Field(spec.degree))

    def batch(self, task):
        import kickmix as km
        import numpy as np

        _, sample_seed, sim_seed = task
        spec, official = self.spec, self.official
        syndrome, mask, expected = official.sample_shots(
            spec, self.tables, np.random.default_rng(sample_seed), self.batch_size, self.probabilities
        )
        simulator = km.Simulator(batch_size=self.batch_size, debug_print=False,
                                 counting_operations=True, seed=sim_seed)
        simulator.use_same_registers_as(self.layout)
        input_syndrome = official.to_bits(syndrome, spec.degree)
        simulator.write_across_shots(self.syndrome, input_syndrome)
        simulator.write_across_shots(self.mask, official.to_bits(mask, spec.degree))
        for circuit in self.parts:
            simulator.do(circuit)
        value_errors = (simulator.read_across_shots(self.syndrome) ^ input_syndrome).any(axis=0)
        if len(self.ancilla):
            value_errors |= simulator.read_across_shots(self.ancilla).any(axis=0)
        phase_errors = (simulator.read_phase_flipped_across_shots() ^ expected) & ~value_errors
        stats = simulator.operation_statistics()
        return int(value_errors.sum()), int(phase_errors.sum()), int(stats.num_toffoli_like), dict(stats)


_WORKER_REPLAY = None


def _init_worker(replay):
    global _WORKER_REPLAY
    _WORKER_REPLAY = replay


def _run_worker(task):
    return _WORKER_REPLAY.batch(task)


@contextmanager
def _batch_results(replay, pending, workers):
    if workers == 1:
        yield map(replay.batch, pending)
    else:
        # Fork shares the read-only parsed chunks instead of loading one copy
        # in every process. Short-lived workers bound native allocator retention.
        with mp.get_context("fork").Pool(workers, initializer=_init_worker,
                                        initargs=(replay,), maxtasksperchild=1) as pool:
            yield pool.imap(_run_worker, pending, chunksize=1)


def _summarize(official, manifest, config, completed):
    budget = config["expected_shots"]
    shots = len(completed) * config["batch_size"]
    values = sum(row[0] for row in completed.values())
    phases = sum(row[1] for row in completed.values())
    mean_toffoli = sum(row[2] for row in completed.values()) / shots if shots else None
    counts = Counter()
    for _, _, _, operations in completed.values():
        counts.update(operations)
    summary = {
        **config,
        "status": "INCOMPLETE",
        "verified_shots": shots,
        "value_errors": values,
        "phase_errors": phases,
        "toffoli_count": mean_toffoli,
        "shot_operation_counts": dict(counts),
        "num_qubits": manifest["qubits"],
        "num_bits": manifest["bits"],
        "method": "Exact KMB packet slices with official default sampling, seeding and Kickmix replay",
        "reaction_depth": None,
    }
    status = "INCOMPLETE"
    if shots == budget:
        epsilon = official.clopper_pearson_upper_bound(values + phases, shots, log2_delta=config["log2_delta"])
        summary["effective_error_rate"] = epsilon
        if epsilon < 1 / 16:
            repetition = official.repetition_overhead(epsilon)
            summary.update(status="PASS", repetition_factor=repetition,
                           score=repetition * manifest["qubits"] ** 2 * mean_toffoli)
            status = "PASS_SEGMENTED"
        else:
            summary["status"] = "FAIL"
            status = "FAIL_SEGMENTED"
    return {"status": status, "kaggle_scored": False, "results": {"dqi": summary}}


def _write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def verify(source: Path, directory: Path, data_root: Path, checkpoint: Path, *,
           report: Path | None = None, workers: int = 1, batches: int | None = None, salt: str = "") -> dict:
    """Verify up to `batches` new 256-shot batches and resume from a local journal."""
    if workers < 1 or (batches is not None and batches < 0):
        raise ValueError("workers must be positive and the new batch limit must be nonnegative")
    if workers > 1 and "fork" not in mp.get_all_start_methods():
        raise ValueError("multiple DQI workers require a platform with fork")
    report = report or checkpoint.with_suffix(".summary.json")
    outputs = {checkpoint.resolve(), report.resolve()}
    if len(outputs) != 2 or source.resolve() in outputs or any(path.is_relative_to(directory.resolve()) for path in outputs):
        raise ValueError("use distinct checkpoint and report paths outside the source and packet directory")

    import kickmix as km
    import numpy as np

    from .packets import verify_equivalence

    official, verifier_sha = _load_verifier(data_root)
    manifest = verify_equivalence(source, directory)
    spec = official.ProblemSpecDQI.benchmark_instance()
    batch_size = official.DEFAULT_BATCH_SIZE
    circuit_sha = manifest["source_sha256"]
    seed = official._initial_seed(circuit_sha, salt)
    config = {
        "checkpoint_schema": 1,
        "circuit_sha256": circuit_sha,
        "packet_manifest_sha256": fingerprint(directory / "manifest.json"),
        "verifier_sha256": verifier_sha,
        "sdk_sha256": fingerprint(Path(km.__file__)),
        "numpy_version": np.__version__,
        "seed_sha256": f"{seed:064x}",
        "salt": salt,
        "expected_shots": spec.num_shots,
        "num_ops": manifest["ops"],
        "max_toffoli_count": manifest["max_toffoli"],
        "batch_size": batch_size,
        "log2_delta": official.DEFAULT_LOG2_DELTA,
    }
    tasks = _batch_tasks(spec.num_shots, batch_size, seed)
    with _checkpoint(checkpoint, config, tasks) as (completed, record):
        pending = [task for task in tasks if task[0] not in completed][:batches]
        if pending:
            replay = _Replay(official, spec, batch_size, directory, manifest)
            with _batch_results(replay, pending, min(workers, len(pending))) as results:
                for i, (task, result) in enumerate(zip(pending, results), 1):
                    record(task, result)
                    if i % 16 == 0 or i == len(pending):
                        print(f"DQI batches: {len(completed)}/{len(tasks)}", file=sys.stderr, flush=True)
        summary = _summarize(official, manifest, config, completed)
        _write_report(report, summary)
    return summary


def _split_command(args):
    from .packets import DEFAULT_CHUNK_OPS, split

    chunk_ops = DEFAULT_CHUNK_OPS if args.chunk_ops is None else args.chunk_ops
    return split(args.circuit, args.packets, chunk_ops)


def _verify_command(args):
    return verify(args.circuit, args.packets, args.data_root, args.checkpoint,
                  report=args.report, workers=args.workers, batches=args.batches, salt=args.salt)


def add_arguments(commands):
    splitter = commands.add_parser("dqi-split", help="Split a canonical KMB into condition-safe packets")
    splitter.add_argument("--circuit", type=Path, required=True)
    splitter.add_argument("--packets", type=Path, required=True, help="New local packet directory")
    splitter.add_argument("--chunk-ops", type=int, help="Operation limit per packet")
    splitter.set_defaults(handler=_split_command)

    verifier = commands.add_parser("dqi-verify", help="Resume official-sampling DQI replay of exact KMB packets")
    verifier.add_argument("--data-root", type=Path, required=True)
    verifier.add_argument("--circuit", type=Path, required=True, help="Original canonical KMB")
    verifier.add_argument("--packets", type=Path, required=True)
    verifier.add_argument("--checkpoint", type=Path, required=True)
    verifier.add_argument("--report", type=Path, help="Defaults to the checkpoint name with .summary.json")
    verifier.add_argument("--workers", type=int, default=1)
    verifier.add_argument("--batches", type=int, help="Maximum new batches, or zero to summarize")
    verifier.add_argument("--salt", default="")
    verifier.set_defaults(handler=_verify_command)


def run(args):
    return args.handler(args)
