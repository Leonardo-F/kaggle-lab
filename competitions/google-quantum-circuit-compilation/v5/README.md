# V5 clean-room

Implementation of the three-task V5 design in [../docs/v5-cleanroom-plan.md](../docs/v5-cleanroom-plan.md).
V5 never imports the legacy `algorithms/`, `experiments/`, or `qcc.py` modules; the
import-hygiene test enforces that.

```bash
cd competitions/google-quantum-circuit-compilation
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B \
  -m unittest discover -s v5/tests -t . -p 'test_*.py' -v
```

Current slice (M1):

- `v5/spec.py` — frozen official contract constants and verifier SHA-256 checks.
- `v5/common/cost.py` — official task cost formulas and `overall_score`.
- `v5/common/official.py` — subprocess wrapper for the unmodified official verifier.
- `v5/invsqrt/model.py` — numerical model for the V5 Invsqrt phase oracle:
  256-entry quadratic table (7 mantissa bits + parity, 14 residual bits) with
  phase integer scale `2**40`. Full-domain (`x = 1..3,133,452`) max |error| /
  tolerance = 0.627.

To run the official verifier wrapper set `V5_OFFICIAL_ROOT` to the extracted
official data directory (the directory containing `verifiers/`).
