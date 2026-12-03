"""Budgeted execution of native graph constructors, with snapshot recovery."""

import os
from pathlib import Path
import subprocess
import tempfile
import time

from .construct import graph_data, puzzle_data, synthesis_data, union_data
from .native.build import BUILD_DIR


def _child_cpu(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def run_kernel(row, name, budget, *, mode=2, seed=1909, prefix=None, graphs=None):
    """Return final and up to four distinct recoverable native DAG texts."""
    if budget <= .04:
        return []
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile(mode="w+t") as inp, tempfile.TemporaryFile(mode="w+t") as out:
        args = [str(BUILD_DIR / name)]
        if name in {"bloom", "rational"}:
            args += ["6", "3", str(mode), str(seed)]
            data = puzzle_data(row)
            if prefix is not None:
                args += ["resume"]
                data += f"\n{len(prefix)}\n" + graph_data(dict(prefix))
        elif name == "factor":
            args += ["6", "3"]
            data = puzzle_data(row)
        elif name == "snapshot_synthesis":
            args += ["4", directory]
            data = synthesis_data(row, graphs[0])
        elif name == "hyper":
            args += ["0", "8"]
            data = union_data(row, graphs)
        else:
            raise ValueError(f"unknown adaptive kernel: {name}")
        inp.write(data)
        inp.seek(0)
        with subprocess.Popen(args, stdin=inp, stdout=out, stderr=subprocess.DEVNULL,
                              env=dict(os.environ, SANTA_PROFILE="0")) as proc:
            try:
                while proc.poll() is None:
                    elapsed = time.monotonic() - started
                    cpu = _child_cpu(proc.pid)
                    if elapsed >= 120 or (cpu if cpu is not None else elapsed) >= max(.01, budget - .04):
                        proc.kill()
                        break
                    time.sleep(.008)
            finally:
                if proc.poll() is None:
                    proc.wait()
        out.seek(0)
        records = [out.read()] if proc.returncode == 0 else []
        snapshots = sorted(Path(directory).glob("*.dag"), key=lambda path: int(path.stem), reverse=True)
        for snapshot in snapshots:
            if len(set(records)) >= 4:
                break
            records.append(snapshot.read_text())
        return [record for record in dict.fromkeys(records) if record][:4]
