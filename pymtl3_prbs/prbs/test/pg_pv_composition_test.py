"""
==========================================================================
pg_pv_composition_test.py
==========================================================================
Composition tests for PatternGenerator connected to PatternVerifier across
standard PRBS presets, W < M / W == M / W > M widths, polarity inversion,
bit ordering, registered outputs, error injection, hysteresis, relock,
and Verilog translation/import co-simulation.

Author : Yanghui Ou
  Date : Aug 25, 2022; Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts

from ..PatternGenerator import PatternGenerator
from ..PatternVerifier import PatternVerifier

#-------------------------------------------------------------------------
# PgPvComposition
#-------------------------------------------------------------------------

class PgPvComposition( Component ):

  def construct( s, data_nbits, prbs='PRBS7', lock_cycles=16,
                 unlock_threshold=4, invert=None, msb_first=True,
                 reg_out=False ):

    # Components

    s.pg = PatternGenerator.from_prbs(
      data_nbits,
      prbs      = prbs,
      invert    = invert,
      msb_first = msb_first,
      reg_out   = reg_out,
    )
    s.pv = PatternVerifier.from_prbs(
      data_nbits,
      prbs             = prbs,
      lock_cycles      = lock_cycles,
      unlock_threshold = unlock_threshold,
      invert           = invert,
      msb_first        = msb_first,
    )

    # Interface

    s.seed            = InPort ( s.pg.StateT )
    s.pg_en           = InPort ()
    s.pg_load         = InPort ()
    s.pg_insert_error = InPort ()
    s.pg_error_mask   = InPort ( s.pg.DataT  )

    s.pv_en           = InPort ()
    s.pv_hold         = InPort ()
    s.pv_clear        = InPort ()
    s.pv_force_relock = InPort ()
    s.pv_locked       = OutPort()
    s.pv_error        = OutPort()
    s.pv_error_vec    = OutPort( s.pg.DataT  )
    s.pv_error_count  = OutPort( 32 )

    # Connections

    s.seed            //= s.pg.seed
    s.pg_en           //= s.pg.en
    s.pg_load         //= s.pg.load
    s.pg_insert_error //= s.pg.insert_error
    s.pg_error_mask   //= s.pg.error_mask

    s.pv_en           //= s.pv.en
    s.pv_hold         //= s.pv.hold
    s.pv_clear        //= s.pv.clear
    s.pv_force_relock //= s.pv.force_relock
    s.pv_locked       //= s.pv.locked
    s.pv_error        //= s.pv.error
    s.pv_error_vec    //= s.pv.error_vec
    s.pv_error_count  //= s.pv.error_count

    s.pg.out //= s.pv.in_

  def line_trace( s ):
    return f'{s.pg.line_trace()}->{s.pv.line_trace()}'

#-------------------------------------------------------------------------
# test_sanity_check
#-------------------------------------------------------------------------

def test_sanity_check( cmdline_opts ):
  dut = PgPvComposition( 32, 'PRBS7' )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()
  dut.sim_tick()
  dut.sim_tick()
  dut.sim_tick()

#-------------------------------------------------------------------------
# test_pg_pv_end_to_end
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,invert,msb_first,reg_out', [
  ( 'PRBS7',  1,  False, True,  False ),
  ( 'PRBS7',  8,  False, True,  False ),
  ( 'PRBS7',  32, False, False, True  ),
  ( 'PRBS15', 8,  None,  True,  False ),
  ( 'PRBS23', 16, None,  False, True  ),
  ( 'PRBS31', 16, None,  True,  False ),
  ( 'PRBS31', 32, None,  True,  True  ),
])
def test_pg_pv_end_to_end( prbs, data_nbits, invert, msb_first, reg_out,
                           cmdline_opts ):
  dut = PgPvComposition(
    data_nbits,
    prbs             = prbs,
    lock_cycles      = 12,
    unlock_threshold = 4,
    invert           = invert,
    msb_first        = msb_first,
    reg_out          = reg_out,
  )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  dut.seed            @= 97
  dut.pg_en           @= 1
  dut.pg_load         @= 0
  dut.pg_insert_error @= 0
  dut.pg_error_mask   @= 0
  dut.pv_en           @= 1
  dut.pv_hold         @= 0
  dut.pv_clear        @= 0
  dut.pv_force_relock @= 0
  dut.sim_reset()

  # Lock cleanly
  for _ in range( 60 ):
    dut.sim_tick()
  assert dut.pv_locked      == 1
  assert dut.pv_error_count == 0

  # Inject 3 isolated single-bit errors via pg_insert_error
  for _ in range( 3 ):
    dut.pg_insert_error @= 1
    dut.sim_tick()
    dut.pg_insert_error @= 0
    for _ in range( 3 ):
      dut.sim_tick()

  assert dut.pv_locked      == 1
  assert dut.pv_error_count == 3

  # Inject a multi-bit error via pg_error_mask
  mask = mk_bits( data_nbits )( 0x5A & ( ( 1 << data_nbits ) - 1 ) )
  if mask == 0:
    mask = mk_bits( data_nbits )( 1 )
  mask_bits = bin( int( mask ) ).count( '1' )

  dut.pg_error_mask @= mask
  dut.sim_tick()
  dut.pg_error_mask @= 0
  for _ in range( 3 ):
    dut.sim_tick()

  assert dut.pv_locked      == 1
  assert dut.pv_error_count == 3 + mask_bits

  # Inject 4 consecutive errored words -> drops lock, then re-locks
  dut.pg_insert_error @= 1
  for _ in range( 4 ):
    dut.sim_tick()
  dut.pg_insert_error @= 0
  dut.sim_tick()
  if reg_out:
    dut.sim_tick()

  assert dut.pv_locked      == 0
  assert dut.pv_error_count == 3 + mask_bits + 4

  # Re-locks cleanly
  for _ in range( 40 ):
    dut.sim_tick()
  assert dut.pv_locked      == 1
  assert dut.pv_error_count == 3 + mask_bits + 4
