"""Compatibility entry point for the historical construction commands."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.rotated_core import (
    Core, add_cores, baseline_portfolio, main, read_witnesses,
)


if __name__ == "__main__":
    main()
