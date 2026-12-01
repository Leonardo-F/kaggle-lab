"""Candidate layout and its construction provenance."""
from dataclasses import dataclass

from algorithms.geometry.layout import Tile


@dataclass
class Candidate:
    tiles: list[Tile]
    method: str
    source_n: int
    parameters: dict
    side: float
