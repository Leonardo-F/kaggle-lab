# Joint construction spike

Research-only, opt-in. This does not change the default solver, optimizer or verifier.
We test whether changing multiple recipes as a package can beat selecting the shortest intact program.
The cold arm starts from a previously verified independently generated solution, **not** a new from-zero solver.

## Tests

- Single: import an alternative recipe at one value already present in the current graph.
- Joint: also import an ancestor cone or a target pair that shares a missing donor intermediate.
- Hub: generate a new intermediate from inverse arithmetic equalities of two or more roots, then find one legal two-operand instruction for that intermediate. In internal mode the roots include up to 48 existing high-fanout intermediates.
- A candidate only wins when the reachable graph is strictly smaller, the unchanged scheduler compiles it, and replay succeeds. Each exported subset was separately replayed with the public verifier.

## Reproduction

Run unit checks from this directory with `python -m unittest -q`. Run the prototype on a frozen puzzle subset and explicit seeds:

```bash
python joint.py subset.csv winner.csv trial.csv --source v14=v14.csv --source astra=astra.csv --arm joint --budget 750 --jobs 8
python hub.py subset.csv winner.csv hub.csv --internal --budget 1500 --jobs 8
python ../../src/verify.py subset.csv hub.csv
```

For the historical joint controls we additionally passed the prior 142224, R06, 143139, 149304 and 150450 candidates, in that order, after fresh V14, Astra and the pre-exchange cold portfolio. The pure-cold controls did not read historical programs.
Both graft arms have the same evaluation cap; many cases exhaust the search space earlier, so actual numbers of tested graphs differ.

## Frozen inputs

- Full historical seed score **142159**: `d5032c08384172b865b2767f72dbc192b4a011e821e52867f3d94c34a24fe558`.
- Full cold seed score **150450**: `f9133e6be535b2380b192754826906cd567dc326d8bed84b49dab64338c048d6`.
- All cohorts come from the same verified input: `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`.
- The 32 initial cases are all ≥50 median target bits, excluding the earlier 48 development/validation cases. The internal verification group is 32 disjoint cases with that same bit-length constraint. The 253-case exploratory expansion includes all 157 ≥50-bit cases and 96 lower-bit cases with the smallest absolute 150450-versus-142224 gap.

| Cohort | Input SHA-256 |
|---|---|
| dev | `11f98c6ed4280d047105fe1e516aa11a2b8d6306a78498fb78fbe2dc4adb43fd` |
| validation | `9ee9e388adfb14c2548db4f0f127ea61102119bef8d223ad04afb778e28ea589` |
| internal-verification | `1d4475981ea499fa9994571a29487c28fc89bd77b83394e3478f54f75a29bdbd` |
| expansion | `aa0406893e9d320fc9a864f06c3af91eff1efcdfca76a8eda5456fa84a885853` |

## Measurements

Savings versus the corresponding frozen input on the **same** puzzle IDs.

| Cohort | Seed | Search | Legal | Score | Saved | Evaluations |
|---|---|---|---:|---:|---:|---:|
| dev | cold | hub | 16 | 4074 | 0 | 11492 |
| dev | cold | internal | 16 | 4074 | 0 | 20375 |
| dev | cold | joint | 16 | 4074 | 0 | 876 |
| dev | cold | single | 16 | 4074 | 0 | 292 |
| dev | history | hub | 16 | 3668 | 0 | 11498 |
| dev | history | internal | 16 | 3668 | 0 | 15629 |
| dev | history | joint | 16 | 3668 | 0 | 6348 |
| dev | history | single | 16 | 3668 | 0 | 2203 |
| expansion | cold | internal | 253 | 49576 | 51 | 227102 |
| expansion | history | internal | 253 | 45847 | 0 | 178201 |
| internal-verification | cold | internal | 32 | 7950 | 1 | 35603 |
| internal-verification | history | internal | 32 | 7570 | 0 | 27930 |
| validation | cold | hub | 16 | 4077 | 0 | 11419 |
| validation | cold | joint | 16 | 4077 | 0 | 739 |
| validation | cold | single | 16 | 4077 | 0 | 241 |
| validation | history | hub | 16 | 3673 | 0 | 11432 |
| validation | history | joint | 16 | 3673 | 0 | 6507 |
| validation | history | single | 16 | 3673 | 0 | 2182 |

No candidate from this prototype is presumed better than the historical portfolio. Existing or freshly generated helper values are tested as local graph edits; this is not a test of a global constructor that chooses radices, quotients and target clusters before constructing any program. Avoid scaling these exact local moves without evidence of additional wins.
