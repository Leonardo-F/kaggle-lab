"""Build the checked-in C++ scanners and pressure kernel on demand."""
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
SCANNERS = {'tilted-band': 'tilt_sweep', 'rotated-core': 'core_sweep', 'clipped-rows': 'clipped_sweep'}


def build(name: str, directory: Path) -> Path:
    compiler = shutil.which('g++')
    if compiler is None:
        raise RuntimeError('g++ is required for C++ constructions or pressure search')
    shared = name == 'pressure_loss'
    output = directory / (name + ('.so' if shared else ''))
    flags = ['-O3', '-std=c++20'] if shared else ['-O3', '-std=c++17']
    if shared:
        flags += ['-fPIC', '-shared']
    subprocess.run([compiler, *flags, str(ROOT / (name + '.cpp')), '-o', str(output)], check=True)
    return output
