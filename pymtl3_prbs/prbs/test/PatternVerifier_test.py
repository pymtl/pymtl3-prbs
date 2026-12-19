"""
==========================================================================
PatternVerifier_test.py
==========================================================================
Unit tests for PatternVerifier RTL, covering standard PRBS presets,
W < M (multi-cycle shift-in lock) / W == M / W > M widths, polarity
inversion, bit ordering, all-zeros/all-ones lockup rejection, unlock
hysteresis, bit-error popcount, counter clear & saturation overflow,
en/hold/force_relock controls, lock-boundary error edge case, and
Verilog translation/import co-simulation.

Author : Yanghui Ou
  Date : Aug 25, 2022; Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts

from ..PatternVerifier import PatternVerifier
from ...lfsr import LfsrFL

#-------------------------------------------------------------------------
# Local parameters
#-------------------------------------------------------------------------

seed = 97

#-------------------------------------------------------------------------
# Helper: instantiate and reset PatternVerifier
#-------------------------------------------------------------------------

def mk_pv( data_nbits, prbs='PRBS7', lock_cycles=16, unlock_threshold=4,
           err_cnt_nbits=32, invert=None, msb_first=True,
           cmdline_opts=None ):
  dut = PatternVerifier.from_prbs(
    data_nbits,
    prbs             = prbs,
    lock_cycles      = lock_cycles,
    unlock_threshold = unlock_threshold,
    err_cnt_nbits    = err_cnt_nbits,
    invert           = invert,
    msb_first        = msb_first,
  )
  if cmdline_opts is not None:
    dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.en           @= 0
  dut.hold         @= 0
  dut.clear        @= 0
  dut.force_relock @= 0
  dut.in_          @= 0
  dut.sim_reset()
  return dut

#-------------------------------------------------------------------------
# test_sanity_check
#-------------------------------------------------------------------------

def test_sanity_check( cmdline_opts ):
  dut = mk_pv( 32, 'PRBS7', cmdline_opts=cmdline_opts )
  dut.sim_tick()
  dut.sim_tick()
  dut.sim_tick()

#-------------------------------------------------------------------------
# test_lock_presets_and_widths
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,invert,msb_first', [
  ( 'PRBS7',  1,  False, True  ),  # Serial W = 1 < M = 7
  ( 'PRBS7',  7,  False, True  ),  # W == M
  ( 'PRBS7',  8,  False, True  ),  # W > M
  ( 'PRBS7',  32, False, False ),  # W >> M, LSB-first
  ( 'PRBS9',  8,  True,  True  ),  # W < M, inverted
  ( 'PRBS15', 8,  None,  True  ),  # W < M, ITU-T invert=True
  ( 'PRBS23', 16, None,  False ),  # W < M, LSB-first, invert=True
  ( 'PRBS31', 1,  None,  True  ),  # Serial PRBS-31 (31-cycle shift-in)
  ( 'PRBS31', 16, None,  True  ),  # 16-bit PRBS-31 (W < M)
  ( 'PRBS31', 32, None,  True  ),  # 32-bit PRBS-31 (W > M)
])
def test_lock_presets_and_widths( prbs, data_nbits, invert, msb_first,
                                  cmdline_opts ):
  dut = mk_pv(
    data_nbits, prbs, lock_cycles=12, unlock_threshold=4,
    invert=invert, msb_first=msb_first, cmdline_opts=cmdline_opts,
  )
  ref = LfsrFL.from_prbs(
    data_nbits, prbs, invert=invert, msb_first=msb_first
  )

  words = ref.generate( seed, 96 )
  dut.en @= 1
  for w in words:
    dut.in_ @= w
    dut.sim_tick()

  assert dut.locked         == 1
  assert dut.error_count    == 0
  assert dut.error_overflow == 0

#-------------------------------------------------------------------------
# test_lockup_state_rejection
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,stuck_val', [
  ( 'PRBS7',  8,  0x00   ),  # Non-inverted stuck-at-0
  ( 'PRBS15', 8,  0xFF   ),  # Inverted PRBS-15 stuck-at-1
  ( 'PRBS31', 16, 0xFFFF ),  # Inverted PRBS-31 stuck-at-1
])
def test_lockup_state_rejection( prbs, data_nbits, stuck_val,
                                 cmdline_opts ):
  dut = mk_pv(
    data_nbits, prbs, lock_cycles=8, cmdline_opts=cmdline_opts
  )
  dut.en  @= 1
  dut.in_ @= stuck_val
  for _ in range( 40 ):
    dut.sim_tick()
    assert dut.locked == 0

#-------------------------------------------------------------------------
# test_hysteresis_and_bit_error_popcount
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'data_nbits', [ 8, 16, 32 ] )
def test_hysteresis_and_bit_error_popcount( data_nbits, cmdline_opts ):
  dut = mk_pv(
    data_nbits, 'PRBS15', lock_cycles=10, unlock_threshold=4,
    cmdline_opts=cmdline_opts,
  )
  ref   = LfsrFL.from_prbs( data_nbits, 'PRBS15' )
  words = ref.generate( seed, 120 )
  T     = mk_bits( data_nbits )

  # Lock cleanly
  dut.en @= 1
  idx = 0
  for _ in range( 30 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked      == 1
  assert dut.error_count == 0

  # Inject isolated multi-bit errors spaced apart: must stay locked and
  # accumulate exact bit-error count (popcount), not word count.
  err_masks = [
    T( 0b00000001 ),  # 1 bit
    T( 0b00000111 ),  # 3 bits
    T( 0b10101010 ),  # 4 bits
    T( 0b11111111 ),  # 8 bits
  ]
  expected_bit_errs = 0
  for mask in err_masks:
    dut.in_ @= words[idx] ^ mask
    dut.sim_tick()
    idx += 1

    # Next cycle in_r holds corrupted word -> error & error_vec fire
    dut.in_ @= words[idx]
    dut.sim_eval_combinational()
    assert dut.locked    == 1
    assert dut.error     == 1
    assert dut.error_vec == mask
    dut.sim_tick()
    idx += 1

    expected_bit_errs += bin( int( mask ) ).count( '1' )
    assert dut.locked      == 1
    assert dut.error_count == expected_bit_errs

    # Feed 2 clean words so error streak resets
    for _ in range( 2 ):
      dut.in_ @= words[idx]
      dut.sim_tick()
      idx += 1

  # Now inject 4 consecutive errored words -> must count all 4 and unlock
  burst_mask = T( 0b00000011 )  # 2 bits per word
  for k in range( 4 ):
    dut.in_ @= words[idx] ^ burst_mask
    dut.sim_tick()
    idx += 1
    expected_bit_errs += 2
    if k == 0:
      assert dut.locked == 1
  # Flush pipeline cycle for 4th errored word
  dut.in_ @= words[idx]
  dut.sim_tick()
  idx += 1

  assert dut.locked      == 0
  assert dut.error_count == expected_bit_errs

  # Feed clean words -> verifier must re-lock automatically
  for _ in range( 25 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked      == 1
  assert dut.error_count == expected_bit_errs

#-------------------------------------------------------------------------
# test_counter_clear_and_saturation
#-------------------------------------------------------------------------

def test_counter_clear_and_saturation( cmdline_opts ):
  # 4-bit counter saturates at 15 (minimum width for 8-bit popcount = 4)
  dut = mk_pv(
    8, 'PRBS7', lock_cycles=6, unlock_threshold=10, err_cnt_nbits=4,
    cmdline_opts=cmdline_opts,
  )
  ref   = LfsrFL.from_prbs( 8, 'PRBS7' )
  words = ref.generate( seed, 80 )

  dut.en @= 1
  idx = 0
  for _ in range( 15 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked == 1

  # Two 8-bit errors -> 8 + 8 = 16 > 15 -> saturate at 15 + overflow
  for _ in range( 2 ):
    dut.in_ @= words[idx] ^ Bits8( 0xFF )
    dut.sim_tick()
    idx += 1
  dut.in_ @= words[idx]
  dut.sim_tick()
  idx += 1

  assert dut.locked         == 1
  assert dut.error_count    == 15
  assert dut.error_overflow == 1

  # Clear counter without losing lock
  dut.clear @= 1
  dut.in_   @= words[idx]
  dut.sim_tick()
  idx += 1
  dut.clear @= 0

  assert dut.locked         == 1
  assert dut.error_count    == 0
  assert dut.error_overflow == 0

#-------------------------------------------------------------------------
# test_en_hold_force_relock_and_boundary_error
#-------------------------------------------------------------------------

def test_en_hold_force_relock_and_boundary_error( cmdline_opts ):
  dut = mk_pv(
    8, 'PRBS7', lock_cycles=5, unlock_threshold=4,
    cmdline_opts=cmdline_opts,
  )
  ref   = LfsrFL.from_prbs( 8, 'PRBS7' )
  words = ref.generate( seed, 100 )

  # Corrupt the 5th matching cycle during LOCK -> must NOT lock
  dut.en @= 1
  idx = 0
  for _ in range( 5 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  # Corrupt next word right at lock boundary
  dut.in_ @= words[idx] ^ Bits8( 0xFF )
  dut.sim_tick()
  idx += 1
  dut.in_ @= words[idx]
  dut.sim_tick()
  idx += 1
  assert dut.locked == 0

  # Finish locking normally
  for _ in range( 10 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked      == 1
  assert dut.error_count == 0

  # Hold for 5 cycles with garbage on in_ -> stay locked with 0 errors
  dut.hold @= 1
  for _ in range( 5 ):
    dut.in_ @= Bits8( 0x00 )
    dut.sim_tick()
  dut.hold @= 0
  assert dut.locked      == 1
  assert dut.error_count == 0

  # Resume stream cleanly
  for _ in range( 10 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked      == 1
  assert dut.error_count == 0

  # Pulse force_relock -> drops lock immediately, then re-locks
  dut.force_relock @= 1
  dut.in_          @= words[idx]
  dut.sim_tick()
  idx += 1
  dut.force_relock @= 0
  assert dut.locked == 0

  for _ in range( 10 ):
    dut.in_ @= words[idx]
    dut.sim_tick()
    idx += 1
  assert dut.locked      == 1
  assert dut.error_count == 0

  # Deassert en while locked -> must return to IDLE and drop locked
  dut.en  @= 0
  dut.in_ @= words[idx]
  dut.sim_tick()
  assert dut.locked == 0

  # Deassert en during LOCK -> must return to IDLE (not stay in LOCK)
  dut.en  @= 1
  dut.in_ @= words[idx]
  dut.sim_tick()
  dut.en  @= 0
  for _ in range( 3 ):
    dut.sim_tick()
    assert dut.locked == 0
