"""Original dependency-free baseline generator and numerical geometry checker.

For final competition certification, use the organizer's official high-precision metric:
https://www.kaggle.com/code/metric/squares-in-squares
"""
import argparse
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.constructive.grid import grid_layout
from algorithms.geometry.layout import Tile, extent, layout_bounds, validate_layout, _intersects
from algorithms.validation.csv_io import COLUMNS, _parse_float, validate_csv, write_baseline


def main() -> None:
    parser = argparse.ArgumentParser(description="Squares in Squares: original baseline and local validator")
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("generate", help="Generate deterministic, valid baseline submission")
    make.add_argument("--output", type=Path, default=Path("submission.csv"))
    make.add_argument("--max-n", type=int, default=1000)
    check = sub.add_parser("validate", help="Validate a saved submission file")
    check.add_argument("--input", type=Path, required=True)
    check.add_argument("--complete", action="store_true", help="Require n=1..1000 and all 500,500 rows")
    args = parser.parse_args()
    if args.command == "generate":
        count = write_baseline(args.output, args.max_n)
        print(f"Created {args.output}: {count:,} rows")
    elif args.command == "validate":
        summary = validate_csv(args.input, args.complete)
        print("Local numerical validation passed:", summary)
        print("NOTE: Run the official Kaggle metric for high-precision collision certification.")


if __name__ == "__main__":
    main()
