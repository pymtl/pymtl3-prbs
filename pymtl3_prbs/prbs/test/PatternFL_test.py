"""
==========================================================================
PatternFL_test.py
==========================================================================
Unit tests for PatternGeneratorFL and PatternVerifierFL, including
equivalence against PatternGenerator and PatternVerifier RTL.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import pytest

from pymtl3 import *

from ..PatternGenerator import PatternGenerator
from ..PatternGeneratorFL import PatternGeneratorFL
from ..PatternVerifier import PatternVerifier
from ..PatternVerifierFL import PatternVerifierFL

#-------------------------------------------------------------------------
# test_pg_fl_basics
#-------------------------------------------------------------------------

def test_pg_fl_zero_seed_and_reload():
  pg0 = PatternGeneratorFL.from_prbs( 8, 'PRBS7', seed=0 )
  pg1 = PatternGeneratorFL.from_prbs( 8, 'PRBS7', seed=1 )
  assert pg0.generate( 32 ) == pg1.generate( 32 )

  pg_a = PatternGeneratorFL.from_prbs( 16, 'PRBS15', seed=0x1234 )
  pg_b = PatternGeneratorFL.from_prbs( 16, 'PRBS15', seed=0x55   )
  pg_b.load_seed( 0x1234 )
  assert pg_a.generate( 20 ) == pg_b.generate( 20 )

#-------------------------------------------------------------------------
# test_pg_fl_to_pv_fl_matrix
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,invert,msb_first', [
  ( 'PRBS7',  1,  False, True  ),
  ( 'PRBS7',  8,  False, True  ),
  ( 'PRBS7',  32, False, False ),
  ( 'PRBS15', 8,  None,  True  ),
  ( 'PRBS23', 16, None,  False ),
  ( 'PRBS31', 1,  None,  True  ),
  ( 'PRBS31', 16, None,  True  ),
  ( 'PRBS31', 32, None,  True  ),
])
def test_pg_fl_to_pv_fl_matrix( prbs, data_nbits, invert, msb_first ):
  pg = PatternGeneratorFL.from_prbs(
    data_nbits, prbs, seed=97, invert=invert, msb_first=msb_first
  )
  pv = PatternVerifierFL.from_prbs(
    data_nbits, prbs, lock_cycles=12, unlock_threshold=4,
    invert=invert, msb_first=msb_first,
  )

  # Acquire lock cleanly
  for _ in range( 64 ):
    pv.check( pg.next_word() )
  assert pv.locked      is True
  assert pv.error_count == 0
  assert pv.ber         == 0.0

  # Isolated errors: stay locked, accumulate bit errors
  T    = mk_bits( data_nbits )
  mask = T( 0x5A & ( ( 1 << data_nbits ) - 1 ) )
  if mask == 0:
    mask = T( 1 )
  mask_bits = bin( int( mask ) ).count( '1' )

  locked, err_vec = pv.check( pg.next_word( error_mask=mask ) )
  assert locked  is True
  assert err_vec == mask
  assert pv.error_count == mask_bits
  assert pv.ber > 0.0

  # Clear resets counters without dropping lock; feed clean word to reset
  # error streak before testing 4-word burst unlock.
  pv.clear()
  assert pv.locked      is True
  assert pv.error_count == 0
  assert pv.ber         == 0.0
  pv.check( pg.next_word() )

  # 4 consecutive errors trigger unlock; clean stream re-locks
  for _ in range( 4 ):
    pv.check( pg.next_word( insert_error=True ) )
  assert pv.locked      is False
  assert pv.error_count == 4

  for _ in range( 64 ):
    pv.check( pg.next_word() )
  assert pv.locked      is True
  assert pv.error_count == 4

#-------------------------------------------------------------------------
# test_pv_fl_lockup_saturation_and_relock
#-------------------------------------------------------------------------

def test_pv_fl_lockup_saturation_and_relock():
  pv_norm = PatternVerifierFL.from_prbs( 8, 'PRBS7', lock_cycles=8 )
  for _ in range( 40 ):
    pv_norm.check( 0x00 )
    assert pv_norm.locked is False

  pv_inv = PatternVerifierFL.from_prbs( 8, 'PRBS15', lock_cycles=8 )
  for _ in range( 40 ):
    pv_inv.check( 0xFF )
    assert pv_inv.locked is False

  # 4-bit saturating counter
  pg = PatternGeneratorFL.from_prbs( 8, 'PRBS7', seed=97 )
  pv = PatternVerifierFL.from_prbs(
    8, 'PRBS7', lock_cycles=6, unlock_threshold=10, err_cnt_nbits=4
  )
  for _ in range( 15 ):
    pv.check( pg.next_word() )
  assert pv.locked is True

  pv.check( pg.next_word( error_mask=0xFF ) )
  pv.check( pg.next_word( error_mask=0xFF ) )
  assert pv.error_count    == 15
  assert pv.error_overflow is True

  pv.force_relock()
  assert pv.locked      is False
  assert pv.error_count == 15

#-------------------------------------------------------------------------
# test_fl_matches_rtl
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits', [
  ( 'PRBS7',  8  ),
  ( 'PRBS31', 16 ),
])
def test_fl_matches_rtl( prbs, data_nbits ):
  pg_fl = PatternGeneratorFL.from_prbs( data_nbits, prbs, seed=97 )
  pv_fl = PatternVerifierFL.from_prbs(
    data_nbits, prbs, lock_cycles=10, unlock_threshold=4
  )

  pg_rtl = PatternGenerator.from_prbs( data_nbits, prbs )
  pv_rtl = PatternVerifier.from_prbs(
    data_nbits, prbs, lock_cycles=10, unlock_threshold=4
  )

  pg_rtl.apply( DefaultPassGroup() )
  pv_rtl.apply( DefaultPassGroup() )

  pg_rtl.seed         @= 97
  pg_rtl.en           @= 1
  pg_rtl.load         @= 0
  pg_rtl.insert_error @= 0
  pg_rtl.error_mask   @= 0
  pg_rtl.sim_reset()

  pv_rtl.en           @= 1
  pv_rtl.hold         @= 0
  pv_rtl.clear        @= 0
  pv_rtl.force_relock @= 0
  pv_rtl.in_          @= 0
  pv_rtl.sim_reset()

  # Compare generated words and verifier state/counts over clean + errored
  err_cycles = { 25, 30, 35 }
  for cyc in range( 60 ):
    inj = cyc in err_cycles
    pg_rtl.insert_error @= 1 if inj else 0
    pg_rtl.sim_eval_combinational()
    w_rtl = pg_rtl.out.clone()
    w_fl  = pg_fl.next_word( insert_error=inj )
    assert w_rtl == w_fl

    pv_fl.check( w_fl )
    pv_rtl.in_ @= w_rtl
    pg_rtl.sim_tick()
    pv_rtl.sim_tick()

  # Flush 1-cycle input register latency of pv_rtl
  pv_rtl.sim_tick()
  assert bool( pv_rtl.locked ) == pv_fl.locked
  assert int( pv_rtl.error_count ) == pv_fl.error_count
