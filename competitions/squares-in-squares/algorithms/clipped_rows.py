"""Compatibility entry point for the historical construction commands."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.clipped_rows import (
    ClippedRows, add_clipped_rows,
)
