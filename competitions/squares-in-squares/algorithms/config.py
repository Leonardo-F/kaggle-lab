"""Explicit, deterministic work limits for constructive and refinement runs."""
from dataclasses import dataclass

FAMILIES = ('templates', 'diagonal-strip', 'off-centre-core', 'tilted-band',
            'rotated-core', 'clipped-rows', 'double-band')
OPTIMIZERS = ('contact', 'pressure')


@dataclass(frozen=True)
class Budget:
    families: tuple[str, ...] = FAMILIES
    pool_size: int = 6
    band_trials: int = 8
    max_drop: int = 1
    borders: bool = True
    crop: bool = False
    optimizers: tuple[str, ...] = ()
    optimize_candidates: int = 2
    lp_steps: int = 2
    pressure_attempts: int = 8

    def __post_init__(self):
        if not set(self.families) <= set(FAMILIES) or not set(self.optimizers) <= set(OPTIMIZERS):
            raise ValueError('Unknown constructor or optimizer')
        if not (2 <= self.pool_size <= 32 and 0 <= self.max_drop <= 20
                and self.band_trials >= 0 and self.optimize_candidates > 0
                and self.lp_steps > 0 and self.pressure_attempts > 0):
            raise ValueError('Invalid solver work limits')
