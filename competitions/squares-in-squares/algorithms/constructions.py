"""Compatibility entry point for the historical construction commands."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.templates import (
    Candidate, CLEARANCE_SCALE, build_portfolio, diamond_staircase, finish_template, four_corners, main, write_portfolio,
)


if __name__ == "__main__":
    main()
