"""Packing CSV transport with preservation of archived decimal literals."""
from __future__ import annotations

import csv
import io
import math
import re
from pathlib import Path

from algorithms.constructive.grid import grid_layout
from algorithms.geometry.layout import Tile, extent, layout_score, validate_layout

COLUMNS = ("id", "n", "square_id", "x", "y", "angle")
DECIMAL = re.compile(r"[+-]?(?:(?:\d+(?:\.\d*)?)|(?:\.\d+))(?:[eE][+-]?\d+)?\Z")


def write_baseline(output: Path, max_n: int = 1000) -> int:
    if not 1 <= max_n <= 1000:
        raise ValueError("max_n must lie in [1, 1000]")
    return write_layouts(output, ((n, grid_layout(n)) for n in range(1, max_n + 1)))


def _parse_float(text: str, line_no: int) -> float:
    text = text.strip()
    if len(text) > 2048 or not DECIMAL.fullmatch(text):
        raise ValueError(f"line {line_no}: expected finite decimal literal: {text!r}")
    exponent = text.lower().split('e')[-1] if 'e' in text.lower() else '0'
    if abs(int(exponent)) > 2048:
        raise ValueError(f"line {line_no}: exponent exceeds local magnitude limit 2048")
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"line {line_no}: non-finite coordinate")
    return number


def validate_csv(input_path: Path, complete: bool = False) -> dict[str, float | int]:
    """Check row numbering, puzzle membership, geometry, and local sum score."""
    total_score, groups, rows = 0.0, 0, 0
    current_n = 0
    current_tiles: list[Tile] = []

    def finish() -> float:
        if not current_tiles:
            return 0.0
        if len(current_tiles) != current_n:
            raise ValueError(f"n={current_n}: expected {current_n} tiles, got {len(current_tiles)}")
        pairs = validate_layout(current_tiles)
        if pairs:
            raise ValueError(f"n={current_n}: {len(pairs)} intersecting pairs (first={pairs[0]})")
        length = extent(current_tiles)
        if length < math.sqrt(current_n) - 1e-7:
            raise ValueError(f"n={current_n}: enclosing side below area lower bound")
        return layout_score(current_n, length)

    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Invalid CSV columns; expected {','.join(COLUMNS)}")
        for line_no, row in enumerate(reader, start=2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"line {line_no}: malformed CSV row")
            try:
                index, puzzle, square_id = int(row["id"]), int(row["n"]), int(row["square_id"])
            except ValueError as exc:
                raise ValueError(f"line {line_no}: non-integer id/n/square_id") from exc
            if index != rows:
                raise ValueError(f"line {line_no}: id expected {rows}, got {index}")
            if not 1 <= puzzle <= 1000:
                raise ValueError(f"line {line_no}: n outside range")
            if puzzle != current_n:
                if puzzle != current_n + 1:
                    if current_n == 0 and not complete:
                        pass  # permit a single-puzzle export, starting at any n
                    else:
                        raise ValueError(f"line {line_no}: n must progress consecutively")
                total_score += finish()
                groups += bool(current_tiles)
                current_n, current_tiles = puzzle, []
            if square_id != len(current_tiles):
                raise ValueError(f"line {line_no}: square_id expected {len(current_tiles)}, got {square_id}")
            current_tiles.append(Tile(_parse_float(row["x"], line_no), _parse_float(row["y"], line_no), _parse_float(row["angle"], line_no), row['x'].strip(), row['y'].strip(), row['angle'].strip()))
            rows += 1
    total_score += finish()
    groups += bool(current_tiles)
    if complete and (groups != 1000 or rows != 500500):
        raise ValueError(f"Incomplete submission: {groups} puzzles / {rows} rows; expected 1000 / 500500")
    if groups == 0:
        raise ValueError("No data rows")
    return {"puzzles": groups, "rows": rows, "score_local": total_score}



def coordinate_text(tile, key):
    """Keep input decimals verbatim for tiles that have not been modified."""
    original = getattr(tile, key + '_text')
    return original if original is not None else repr(getattr(tile, key))


def write_layouts(path: Path, layouts) -> int:
    """Write selected complete puzzles, including sparse experiment subsets."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for n, tiles in layouts:
            if not 1 <= n <= 1000 or len(tiles) != n:
                raise ValueError(f'n={n}: wrong tile count or puzzle number')
            for sid, tile in enumerate(tiles):
                writer.writerow((rows, n, sid, *(coordinate_text(tile, key) for key in ('x', 'y', 'angle'))))
                rows += 1
    return rows


def read_rows(text: str, complete: bool = False) -> dict[int, list[dict]]:
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError('Expected exactly ' + ','.join(COLUMNS))
    groups = {}
    for index, row in enumerate(reader):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f'Row {index + 2}: malformed CSV')
        if not all(row[k].strip().isascii() and row[k].strip().isdigit() for k in COLUMNS[:3]):
            raise ValueError(f'Row {index + 2}: ids must be nonnegative integers')
        rid, n, sid = (int(row[k]) for k in COLUMNS[:3])
        if rid != index or not 1 <= n <= 1000:
            raise ValueError(f'Row {index + 2}: nonsequential id or n outside 1..1000')
        group = groups.setdefault(n, [])
        if sid != len(group) or sid >= n:
            raise ValueError(f'n={n}: square_id must progress from 0 to n-1')
        group.append(row)
    if not groups or any(len(rows) != n for n, rows in groups.items()):
        raise ValueError('Empty file or incomplete puzzle')
    if complete and set(groups) != set(range(1, 1001)):
        raise ValueError('Complete submission requires all 1000 puzzles')
    return groups



def read_layouts(path: Path) -> dict[int, list[Tile]]:
    groups = read_rows(path.read_text(encoding='utf-8-sig'))
    layouts = {}
    for n, rows in groups.items():
        fields = [[row[key].strip() for key in ('x', 'y', 'angle')] for row in rows]
        layouts[n] = [
            Tile(*(_parse_float(value, int(row['id']) + 2) for value in texts), *texts)
            for texts, row in zip(fields, rows)
        ]
    return layouts
