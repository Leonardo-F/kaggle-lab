"""Compatibility entry point for the historical construction commands."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.tilted_band import (
    StripWitness, add_rectangular_cores, critical_sides, improve, main, make_layout,
)


if __name__ == "__main__":
    main()
