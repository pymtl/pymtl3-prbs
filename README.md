<p align="center">
  <img src="https://raw.githubusercontent.com/pymtl/pymtl3-prbs/main/docs/figs/pymtl3-prbs-logo.svg"
       alt="PyMTL3-PRBS Logo" width="84%"/>
</p>

**`pymtl3-prbs`** is a parameterizable, synthesizable PyMTL3 IP library for
pseudorandom binary sequence (**PRBS**) generation, self-synchronizing
verification, and bit-error-rate (**BER**) testing. Built for high-speed
SerDes/PHY links, NoCs, and built-in self-test (BIST), it supports
**arbitrary `GF(2)` LFSR polynomials** (any degree and tap count) as well as
standard ITU-T/IEEE presets, with unified **FL**, **RTL**, and **val/rdy
stream RTL** models, SystemVerilog translation, and Verilator co-simulation
out of the box.

<p align="center">
  <img src="https://raw.githubusercontent.com/pymtl/pymtl3-prbs/main/docs/figs/prbs-system-overview.svg"
       alt="pymtl3-prbs End-to-End Architecture" width="96%"/>
</p>

## Highlights

- **Arbitrary `GF(2)` polynomials & standard presets**: pass *any* `GF(2)`
  LFSR polynomial string of arbitrary degree `M >= 1` and arbitrary tap
  count (trinomials, pentanomials, or custom polynomials such as
  `'x^8 + x^6 + x^5 + x^4 + 1'`), or choose from built-in ITU-T O.150 /
  IEEE 802.3 presets (`PRBS7`, `PRBS9`, `PRBS11`, `PRBS15`, `PRBS20`,
  `PRBS23`, `PRBS31`) with standard polarity inversion defaults and
  configurable bit ordering (`msb_first=True/False`).
- **Decoupled LFSR state width (`M`) and datapath width (`W`)**: supports
  any parallel width `W >= 1`—including serial (`W = 1`), narrow parallel
  (`W < M`, e.g., 8/16-bit PRBS-31), and wide parallel (`W >= M`, e.g.,
  32-bit PRBS-7)—using an exact `M`-bit state register and compact active-tap
  XOR matrices with zero unused flip-flops.
- **Production-ready verification features**: multi-cycle shift-in lock
  acquisition, all-zeros / inverted all-ones lockup rejection, configurable
  unlock hysteresis, bitwise `popcount` error counting, and saturating
  error counters with sticky overflow.
- **Full PyMTL3 modeling & CLI flow**: bit-exact `FL`, `RTL`, and
  `SendIfcRTL`/`RecvIfcRTL` stream wrappers, plus a `pymtl3-prbs` CLI for
  inspecting unrolled XOR equations and emitting synthesizable SystemVerilog.

---

## Installation

```bash
pip install pymtl3-prbs
```

For local development and running the test suite:

```bash
git clone https://github.com/pymtl/pymtl3-prbs.git
cd pymtl3-prbs
pip install -e ".[dev]"
```

Requirements: Python >= 3.8, `pymtl3`, and `verilator` (optional, for
Verilog co-simulation).

---

## Quickstart

### RTL Generator & Verifier

```python
from pymtl3 import *
from pymtl3_prbs import PatternGenerator, PatternVerifier

# Standard preset: 16-bit parallel PRBS-31 (W = 16 < M = 31, invert=True)
pg = PatternGenerator.from_prbs( 16, 'PRBS31', reg_out=False )
pv = PatternVerifier.from_prbs(
  16, 'PRBS31', lock_cycles=16, unlock_threshold=4, err_cnt_nbits=32
)

# Arbitrary GF(2) polynomial (any degree M >= 1 and arbitrary number of taps)
pg_custom = PatternGenerator( 12, poly_str='x^8 + x^6 + x^5 + x^4 + 1' )
pv_custom = PatternVerifier(
  12, poly_str='x^8 + x^6 + x^5 + x^4 + 1', invert=False, msb_first=True
)
```

### Val/Rdy Stream Wrappers

```python
from pymtl3.stdlib.stream import NormalQueueRTL
from pymtl3_prbs import PatternGeneratorStreamRTL, PatternVerifierStreamRTL

pg = PatternGeneratorStreamRTL.from_prbs( 16, 'PRBS31' )
q  = NormalQueueRTL( pg.DataT, num_entries=2 )
pv = PatternVerifierStreamRTL.from_prbs( 16, 'PRBS31' )

pg.send //= q.recv
q.send  //= pv.recv
```

### Functional-Level (FL) Models

```python
from pymtl3_prbs import PatternGeneratorFL, PatternVerifierFL

pg = PatternGeneratorFL.from_prbs( 16, 'PRBS31', seed=97 )
pv = PatternVerifierFL.from_prbs( 16, 'PRBS31', lock_cycles=12 )

for _ in range( 64 ):
  pv.check( pg.next_word() )

assert pv.locked and pv.error_count == 0 and pv.ber == 0.0
```

### Command-Line Interface (`pymtl3-prbs`)

```bash
# List standard PRBS presets
pymtl3-prbs presets

# Inspect unrolled GF(2) next-state and output XOR equations (preset or arbitrary polynomial)
pymtl3-prbs equations --poly PRBS7 --width 8
pymtl3-prbs equations --poly "x^8 + x^6 + x^5 + x^4 + 1" --width 12

# Emit synthesizable SystemVerilog for a 16-bit PRBS-31 verifier
pymtl3-prbs translate --module pv --poly PRBS31 --width 16 -o Prbs31Verifier16b
```

---

## Microarchitecture

### PatternGenerator

`PatternGenerator` maintains an exact `M`-bit LFSR state register
(`state_r`) driven by the combinational unrolled step engine `LfsrComb`.
On `reset` or synchronous `load`, `state_r` initializes to `safe_seed`
(automatically substituting `1` if `seed == 0` to prevent zero-lockup).
Deasserting `en` holds state without losing sequence phase. Single-bit
(`insert_error`) and multi-bit (`error_mask`) error injection is applied
*after* the `state_next` feedback tap so TX errors never corrupt the
generator LFSR. Setting `reg_out=True` inserts an optional pipeline
register (`out_r`) on the output boundary for high-frequency timing closure.

<p align="center">
  <img src="https://raw.githubusercontent.com/pymtl/pymtl3-prbs/main/docs/figs/pattern-generator-uarch.svg"
       alt="PatternGenerator Microarchitecture" width="68%"/>
</p>

| Port           | Dir | Width | Description                                        |
| -------------- | --- | ----- | -------------------------------------------------- |
| `seed`         | In  | `M`   | Initial / reload LFSR state (`0` falls back to `1`) |
| `en`           | In  | `1`   | Advance LFSR when `1`; hold state when `0`         |
| `load`         | In  | `1`   | Synchronously reload `safe_seed` into `state_r`    |
| `insert_error` | In  | `1`   | Non-corrupting LSB error injection                 |
| `error_mask`   | In  | `W`   | Non-corrupting bitwise error-injection mask        |
| `out`          | Out | `W`   | Generated PRBS word (optional `reg_out` pipeline)  |

### PatternVerifier

`PatternVerifier` follows a clean **Control Unit + Datapath** split for
seedless, self-synchronizing BER checking across arbitrary `(M, W)`:

- **Two-phase lock acquisition (`LOCK`)**: the **Sync State Builder**
  normalizes received words into the internal un-inverted MSB-first domain
  and either slices `[0:M]` (`W >= M`) or shifts `W` bits/cycle into
  `lfsr_state_r` (`W < M`). `fill_count_r` guarantees at least `ceil(M/W)`
  words are loaded before `match_count_r` begins counting `lock_cycles`
  consecutive matches, preventing premature lock on narrow serial links.
- **Lockup-state rejection**: the `!= 0 Guard` rejects the illegal LFSR
  fixed point (`0` non-inverted, `~0` inverted) so a dead line cannot
  falsely assert `locked`.
- **Unlock hysteresis (`ERROR_COUNT`)**: while locked, the Mux selects
  free-running `lfsr.state_next` so isolated bit errors never corrupt the
  local reference LFSR. Every mismatched bit is summed via `Popcount` into
  the parameterized saturating `error_count` (`C` bits) with sticky
  `error_overflow`. Lock is dropped only after `unlock_threshold`
  consecutive errored words (or `force_relock` / `~en`).

<p align="center">
  <img src="https://raw.githubusercontent.com/pymtl/pymtl3-prbs/main/docs/figs/pattern-verifier-uarch.svg"
       alt="PatternVerifier Microarchitecture" width="96%"/>
</p>

| Port             | Dir | Width | Description                                           |
| ---------------- | --- | ----- | ----------------------------------------------------- |
| `in_`            | In  | `W`   | Incoming PRBS word                                    |
| `en`             | In  | `1`   | Master enable (`0` returns FSM to `IDLE` & unlocks)   |
| `hold`           | In  | `1`   | Freeze pipeline, LFSR, and FSM on bubble/stall cycles |
| `clear`          | In  | `1`   | Clear `error_count` & `error_overflow` while locked   |
| `force_relock`   | In  | `1`   | Force return to `LOCK` for manual re-synchronization  |
| `locked`         | Out | `1`   | High while in `ERROR_COUNT`                           |
| `error`          | Out | `1`   | Per-cycle error pulse when locked and mismatched      |
| `error_vec`      | Out | `W`   | Bitwise mismatch mask (`in_r ^ expected`) when locked |
| `error_count`    | Out | `C`   | Parameterized saturating bit-error counter            |
| `error_overflow` | Out | `1`   | Sticky saturation indicator                           |

### Stream Wrappers & FL Models

- **`PatternGeneratorStreamRTL`** (`SendIfcRTL`): drives `send.val = en & ~load`
  and advances `PatternGenerator` only on `send.val & send.rdy`, holding
  `send.msg` rock-steady under downstream backpressure with zero
  combinational `rdy -> val` loop.
- **`PatternVerifierStreamRTL`** (`RecvIfcRTL`): drives `recv.rdy = en` and
  maps `pv.hold = ~recv.val`, pausing seamlessly across upstream bubbles
  without dropping lock or counting spurious errors.
- **`PatternGeneratorFL` / `PatternVerifierFL`**: fast pure-Python
  functional-level models matching RTL lock, hysteresis, popcount,
  saturation, and BER semantics (`pv.ber`).

---

## Arbitrary Polynomials & Standard Presets

Every RTL, StreamRTL, FL model, and CLI command accepts **arbitrary `GF(2)`
LFSR polynomials** of any degree `M >= 1` and any number of taps (such as
pentanomials `'x^8 + x^6 + x^5 + x^4 + 1'` or `'x^16 + x^14 + x^13 + x^11 + 1'`),
in any term order (e.g., `'1 + x^6 + x^7'`), with explicit `invert=True/False`
and `msb_first=True/False`. `LfsrComb` symbolically unrolls `W` serial steps
at elaboration time to synthesize minimal active-tap XOR equations for any
`(M, W)` pair.

For convenience, the standard ITU-T O.150 / IEEE 802.3 presets are built in:

| Preset   | Polynomial          | Degree (`M`) | Period (2<sup>M</sup> − 1) | Default `invert` |
| -------- | ------------------- | ------------ | -------------------------- | ---------------- |
| `PRBS7`  | `x^7 + x^6 + 1`     | 7            | 127                | `False`          |
| `PRBS9`  | `x^9 + x^5 + 1`     | 9            | 511                | `False`          |
| `PRBS11` | `x^11 + x^9 + 1`    | 11           | 2,047              | `False`          |
| `PRBS15` | `x^15 + x^14 + 1`   | 15           | 32,767             | `True`           |
| `PRBS20` | `x^20 + x^3 + 1`    | 20           | 1,048,575          | `False`          |
| `PRBS23` | `x^23 + x^18 + 1`   | 23           | 8,388,607          | `True`           |
| `PRBS31` | `x^31 + x^28 + 1`   | 31           | 2,147,483,647      | `True`           |

---

## Verification

```bash
# Fast Python simulation test suite (utils, FL, RTL, StreamRTL, CLI)
pytest -v

# Full SystemVerilog translation + Verilator co-simulation
pytest -v --test-verilog=zeros
```

---

## License

`pymtl3-prbs` is offered under the **BSD 3-Clause License**. See
[LICENSE](https://github.com/pymtl/pymtl3-prbs/blob/main/LICENSE) for details.
