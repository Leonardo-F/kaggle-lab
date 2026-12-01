"""Compatibility entry point for the historical construction commands."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.diagonal_strip import (
    MIN_SIDE_GAIN, Margin, Strip, _add_borders, _add_diagonals, search_portfolio, main,
)


if __name__ == "__main__":
    main()
