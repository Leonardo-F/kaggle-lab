"""Compatibility command for official v20 certification."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.validation.official import HEADER, METRIC_SHA256, _evaluate, certify_csv, main, official_metric, read_rows


if __name__ == "__main__":
    main()
