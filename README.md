# pymtl3-prbs

PyMTL3 pseudorandom binary sequence (PRBS) generator, self-synchronizing
verifier, and LFSR IP library.

## Features

- **Decoupled LFSR state width (`M`) and datapath width (`W`)**: supports
  arbitrary `W >= 1`, including serial (`W = 1`), narrow parallel
  (`W < M`, e.g., 8/16-bit PRBS-31), and wide parallel (`W >= M`, e.g.,
  32-bit PRBS-7) without unused state registers.
- **ITU-T O.150 / IEEE 802.3 presets & polarity inversion**: built-in
  presets (`PRBS7`, `PRBS9`, `PRBS11`, `PRBS15`, `PRBS20`, `PRBS23`,
  `PRBS31`) with standard polarity inversion defaults, custom polynomial
  parsing, and configurable bit ordering (`msb_first=True/False`).
- **PatternGenerator**: reset-to-seed initialization, automatic zero-seed
  lockup guard, separate `en` (advance/hold) and `load` (seed reload),
  non-corrupting single-bit (`insert_error`) and multi-bit (`error_mask`)
  error injection, and optional registered output (`reg_out=True`).
- **PatternVerifier**: multi-cycle shift-in self-synchronization for
  `W < M`, lockup-state (all-zeros / inverted all-ones) rejection,
  configurable unlock hysteresis (`unlock_threshold`), bit-error counting
  via popcount, parameterized saturating `error_count` + `error_overflow`,
  `error` / `error_vec`, `clear`, `hold`, and `force_relock`.
- **FL models & PyMTL3 stream wrappers**: `PatternGeneratorFL`,
  `PatternVerifierFL`, `PatternGeneratorStreamRTL` (`SendIfcRTL`), and
  `PatternVerifierStreamRTL` (`RecvIfcRTL`).

## Standard PRBS Presets

| Preset   | Polynomial          | Degree (`M`) | Default `invert` |
| -------- | ------------------- | ------------ | ---------------- |
| `PRBS7`  | `x^7 + x^6 + 1`     | 7            | `False`          |
| `PRBS9`  | `x^9 + x^5 + 1`     | 9            | `False`          |
| `PRBS11` | `x^11 + x^9 + 1`    | 11           | `False`          |
| `PRBS15` | `x^15 + x^14 + 1`   | 15           | `True`           |
| `PRBS20` | `x^20 + x^3 + 1`    | 20           | `False`          |
| `PRBS23` | `x^23 + x^18 + 1`   | 23           | `True`           |
| `PRBS31` | `x^31 + x^28 + 1`   | 31           | `True`           |

## Quickstart

### RTL Generator and Verifier

```python
from pymtl3 import *
from pymtl3_prbs import PatternGenerator, PatternVerifier

pg = PatternGenerator.from_prbs( 16, 'PRBS31' )
pv = PatternVerifier.from_prbs( 16, 'PRBS31', lock_cycles=16, unlock_threshold=4 )
```

### Val/Rdy Stream Wrappers

```python
from pymtl3_prbs import PatternGeneratorStreamRTL, PatternVerifierStreamRTL

pg = PatternGeneratorStreamRTL.from_prbs( 16, 'PRBS31' )
pv = PatternVerifierStreamRTL.from_prbs( 16, 'PRBS31' )
```

### Functional-Level Models

```python
from pymtl3_prbs import PatternGeneratorFL, PatternVerifierFL

pg = PatternGeneratorFL.from_prbs( 16, 'PRBS31', seed=97 )
pv = PatternVerifierFL.from_prbs( 16, 'PRBS31', lock_cycles=12 )
for _ in range( 64 ):
  pv.check( pg.next_word() )
assert pv.locked and pv.error_count == 0
```

## Installation & Testing

```bash
pip install -e ".[dev]"

# Python simulation tests
pytest -v

# Verilog translation + Verilator co-simulation tests
pytest -v --test-verilog=zeros
```
