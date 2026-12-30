"""macOS CPU-clock adapter for budget_control.ArmBudget.

Linux uses clock_getcpuclockid() to read a live child's process CPU. macOS
does not expose that function; proc_pid_rusage() supplies the same counter
(in Mach absolute-time units here, converted with mach_timebase_info).
The accounting rules and all search policy stay in budget_control.py.
"""
import ctypes
import math
import os
import signal
import subprocess
import tempfile
import time
import resource
from pathlib import Path

import budget_control as bc
import probe as p


class _TimebaseInfo(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


class _RusageInfoV2(ctypes.Structure):
    _fields_ = [
        ("ri_uuid", ctypes.c_uint8 * 16),
        ("ri_user_time", ctypes.c_uint64),
        ("ri_system_time", ctypes.c_uint64),
        ("ri_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_interrupt_wkups", ctypes.c_uint64),
        ("ri_pageins", ctypes.c_uint64),
        ("ri_wired_size", ctypes.c_uint64),
        ("ri_resident_size", ctypes.c_uint64),
        ("ri_phys_footprint", ctypes.c_uint64),
        ("ri_proc_start_abstime", ctypes.c_uint64),
        ("ri_proc_exit_abstime", ctypes.c_uint64),
        ("ri_child_user_time", ctypes.c_uint64),
        ("ri_child_system_time", ctypes.c_uint64),
        ("ri_child_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_child_interrupt_wkups", ctypes.c_uint64),
        ("ri_child_pageins", ctypes.c_uint64),
        ("ri_child_elapsed_abstime", ctypes.c_uint64),
        ("ri_diskio_bytesread", ctypes.c_uint64),
        ("ri_diskio_byteswritten", ctypes.c_uint64),
    ]


_libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
_libproc.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(_RusageInfoV2)]
_libproc.proc_pid_rusage.restype = ctypes.c_int
_libsystem = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
_libsystem.mach_timebase_info.argtypes = [ctypes.POINTER(_TimebaseInfo)]
_tb = _TimebaseInfo()
_libsystem.mach_timebase_info(ctypes.byref(_tb))
_TB_SCALE = _tb.numer / _tb.denom / 1e9


def child_cpu_seconds(pid):
    """Cumulative user+system CPU seconds for a live process, or None."""
    info = _RusageInfoV2()
    rc = _libproc.proc_pid_rusage(pid, 2, ctypes.byref(info))
    if rc != 0:
        return None
    return (info.ri_user_time + info.ri_system_time) * _TB_SCALE


class MacArmBudget(bc.ArmBudget):
    """ArmBudget.run with macOS live CPU polling; all other logic unchanged."""

    def run(self, cmd, cap, folder, label, data=None, library=None):
        cap = min(cap, self.work_left())
        hard = math.floor(self.hard_left())
        p.require(cap >= bc.MIN_CHILD and hard > cap, "insufficient guarded CPU")

        def limit():
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            resource.setrlimit(resource.RLIMIT_CPU, (hard, hard))
            signal.signal(signal.SIGPROF, signal.SIG_DFL)
            signal.setitimer(signal.ITIMER_PROF, cap)

        env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                   MKL_NUM_THREADS="1", LD_LIBRARY_PATH=str((library or p.LIB).parent),
                   DYLD_LIBRARY_PATH=str((library or p.LIB).parent))
        start = bc.usage()
        outpath = folder / f"{label}.stdout"
        errpath = folder / f"{label}.stderr"
        monitored = 0.0
        sent = False
        wall_start = time.monotonic()
        with tempfile.TemporaryFile(mode="w+t") as inp, outpath.open("w") as out, errpath.open("w") as err:
            if data is not None:
                inp.write(data)
            inp.seek(0)
            with subprocess.Popen(list(map(str, cmd)), stdin=inp, stdout=out, stderr=err,
                                  text=True, preexec_fn=limit, env=env) as proc:
                try:
                    while proc.poll() is None:
                        if time.monotonic() - wall_start > 600:
                            raise TimeoutError("child wall watchdog")
                        observed = child_cpu_seconds(proc.pid)
                        if observed is not None:
                            monitored = max(monitored, observed)
                            parent = time.process_time() - start["parent"]
                            if observed + parent >= cap:
                                try:
                                    proc.send_signal(signal.SIGPROF)
                                    sent = True
                                except ProcessLookupError:
                                    pass
                        time.sleep(.01)
                    code = proc.returncode
                except BaseException:
                    proc.kill()
                    proc.wait()
                    raise
        result = subprocess.CompletedProcess(cmd, code, outpath.read_text(), errpath.read_text())
        counts = bc.difference(start, bc.usage())
        status = "normal" if result.returncode == 0 else ("cpu_guard" if result.returncode == -signal.SIGPROF else "unexpected_failure")
        (folder / f"{label}.stdout").write_text(result.stdout)
        (folder / f"{label}.stderr").write_text(result.stderr)
        rec = dict(label=label, command=list(map(str, cmd)), cpu_guard=cap, rlimit_cpu=hard,
                   cpu=counts, child_cpu=counts["child_user"] + counts["child_system"],
                   returncode=result.returncode, exit_reason=status, arm_cpu_at_return=self.used(),
                   max_live_child_cpu=monitored, supervisor_sent_sigprof=sent,
                   cpu_clock="macos_proc_pid_rusage_mach_scale", timebase_numer=_tb.numer,
                   timebase_denom=_tb.denom)
        self.events.append(rec)
        p.save(folder / f"{label}.cpu.json", rec)
        p.require(status != "unexpected_failure", f"{label}: {result.returncode} {result.stderr[-800:]}")
        p.require(self.hard_left() > 0, "hard CPU cap exceeded during " + label)
        return result, rec

    def hard_left(self):
        return p.F["hard_cpu_s"] - self.used()
