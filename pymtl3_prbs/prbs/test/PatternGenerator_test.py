"""
==========================================================================
PatternGenerator_test.py
==========================================================================
Unit tests for PatternGenerator RTL, covering standard PRBS presets,
W < M / W == M / W > M widths, reset initialization, zero-seed protection,
pause/resume (en), dynamic seed reload (load), single- and multi-bit error
injection, polarity inversion, bit ordering, registered outputs, and
Verilog translation/import co-simulation.

Author : Yanghui Ou
  Date : Aug 24, 2022; Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts

from ..PatternGenerator import PatternGenerator
from ...lfsr import LfsrFL

#-------------------------------------------------------------------------
# Local parameters
#-------------------------------------------------------------------------

seed = 97

#-------------------------------------------------------------------------
# test_sanity_check
#-------------------------------------------------------------------------

def test_sanity_check( cmdline_opts ):
  dut = PatternGenerator.from_prbs( 32, 'PRBS7' )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()
  dut.sim_tick()
  dut.sim_tick()
  dut.sim_tick()

#-------------------------------------------------------------------------
# test_presets_and_widths
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,invert,msb_first', [
  ( 'PRBS7',  1,  False, True  ),
  ( 'PRBS7',  7,  False, True  ),
  ( 'PRBS7',  8,  False, True  ),
  ( 'PRBS7',  10, False, True  ),
  ( 'PRBS7',  16, False, True  ),
  ( 'PRBS7',  32, False, False ),
  ( 'PRBS9',  8,  True,  True  ),
  ( 'PRBS15', 8,  None,  True  ),
  ( 'PRBS23', 16, None,  False ),
  ( 'PRBS31', 1,  None,  True  ),
  ( 'PRBS31', 16, None,  True  ),
  ( 'PRBS31', 32, None,  True  ),
])
def test_presets_and_widths( prbs, data_nbits, invert, msb_first,
                             cmdline_opts ):
  dut = PatternGenerator.from_prbs(
    data_nbits, prbs, invert=invert, msb_first=msb_first
  )
  ref = LfsrFL.from_prbs(
    data_nbits, prbs, invert=invert, msb_first=msb_first
  )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  dut.seed         @= seed
  dut.en           @= 1
  dut.load         @= 0
  dut.insert_error @= 0
  dut.error_mask   @= 0
  dut.sim_reset()

  # Verify en=1 immediately out of reset produces valid PRBS stream
  expected = ref.generate( seed, 128 )
  for i, exp_word in enumerate( expected ):
    assert dut.out == exp_word, f'mismatch at cycle {i}'
    dut.sim_tick()

#-------------------------------------------------------------------------
# test_zero_seed_guard
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits', [
  ( 'PRBS7',  8  ),
  ( 'PRBS31', 16 ),
])
def test_zero_seed_guard( prbs, data_nbits, cmdline_opts ):
  dut = PatternGenerator.from_prbs( data_nbits, prbs )
  ref = LfsrFL.from_prbs( data_nbits, prbs )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  dut.seed         @= 0
  dut.en           @= 1
  dut.load         @= 0
  dut.insert_error @= 0
  dut.error_mask   @= 0
  dut.sim_reset()

  # Fallback seed is 1 so generator never locks up
  expected = ref.generate( 1, 64 )
  for i, exp_word in enumerate( expected ):
    assert dut.out == exp_word, f'zero-seed fallback mismatch at {i}'
    dut.sim_tick()

#-------------------------------------------------------------------------
# test_pause_resume_and_load
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'data_nbits', [ 8, 16 ] )
def test_pause_resume_and_load( data_nbits, cmdline_opts ):
  dut = PatternGenerator.from_prbs( data_nbits, 'PRBS15' )
  ref = LfsrFL.from_prbs( data_nbits, 'PRBS15' )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  expected_s1 = ref.generate( seed, 60 )
  expected_s2 = ref.generate( 0x1234, 30 )

  dut.seed         @= seed
  dut.en           @= 0
  dut.load         @= 0
  dut.insert_error @= 0
  dut.error_mask   @= 0
  dut.sim_reset()

  # Hold while en=0: output stays at word 0
  for _ in range( 3 ):
    assert dut.out == expected_s1[0]
    dut.sim_tick()

  # Advance 20 cycles
  dut.en @= 1
  for i in range( 20 ):
    assert dut.out == expected_s1[i]
    dut.sim_tick()

  # Pause for 5 cycles: state and output must hold at word 20
  dut.en @= 0
  for _ in range( 5 ):
    assert dut.out == expected_s1[20]
    dut.sim_tick()

  # Resume from word 20 without losing sequence phase
  dut.en @= 1
  for i in range( 20, 40 ):
    assert dut.out == expected_s1[i]
    dut.sim_tick()

  # Dynamically reload new seed via load=1
  dut.seed @= 0x1234
  dut.load @= 1
  dut.sim_tick()
  dut.load @= 0

  for i in range( 20 ):
    assert dut.out == expected_s2[i]
    dut.sim_tick()

#-------------------------------------------------------------------------
# test_error_injection
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'data_nbits', [ 1, 8, 16, 32 ] )
def test_error_injection( data_nbits, cmdline_opts ):
  dut = PatternGenerator.from_prbs( data_nbits, 'PRBS7' )
  ref = LfsrFL.from_prbs( data_nbits, 'PRBS7' )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  dut.seed         @= seed
  dut.en           @= 1
  dut.load         @= 0
  dut.insert_error @= 0
  dut.error_mask   @= 0
  dut.sim_reset()

  expected = ref.generate( seed, 80 )

  # Clean prefix
  for i in range( 20 ):
    assert dut.out == expected[i]
    dut.sim_tick()

  # Single-bit error via insert_error (must flip bit 0 only)
  dut.insert_error @= 1
  dut.sim_eval_combinational()
  for i in range( 20, 35 ):
    assert dut.out == ( expected[i] ^ mk_bits( data_nbits )(1) )
    dut.sim_tick()
  dut.insert_error @= 0

  # Multi-bit error via error_mask (non-corrupting)
  mask = mk_bits( data_nbits )( 0xA5 & ( ( 1 << data_nbits ) - 1 ) )
  if mask == 0:
    mask = mk_bits( data_nbits )( 1 )
  dut.error_mask @= mask
  dut.sim_eval_combinational()
  for i in range( 35, 50 ):
    assert dut.out == ( expected[i] ^ mask )
    dut.sim_tick()
  dut.error_mask @= 0
  dut.sim_eval_combinational()

  # Sequence resumes cleanly after error injection ends
  for i in range( 50, 80 ):
    assert dut.out == expected[i]
    dut.sim_tick()

#-------------------------------------------------------------------------
# test_reg_out
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits', [
  ( 'PRBS7',  8  ),
  ( 'PRBS31', 16 ),
])
def test_reg_out( prbs, data_nbits, cmdline_opts ):
  dut = PatternGenerator.from_prbs( data_nbits, prbs, reg_out=True )
  ref = LfsrFL.from_prbs( data_nbits, prbs )
  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )

  expected = ref.generate( seed, 40 )

  dut.seed         @= seed
  dut.en           @= 0
  dut.load         @= 0
  dut.insert_error @= 0
  dut.error_mask   @= 0
  dut.sim_reset()

  assert dut.out == 0

  # Enable and capture first 15 words (1-cycle pipeline latency)
  dut.en @= 1
  for i in range( 15 ):
    dut.sim_tick()
    assert dut.out == expected[i]

  # Pause: registered output holds word 14
  dut.en @= 0
  for _ in range( 3 ):
    dut.sim_tick()
    assert dut.out == expected[14]

  # Resume and inject 1-bit error on word 15
  dut.en           @= 1
  dut.insert_error @= 1
  dut.sim_tick()
  assert dut.out == ( expected[15] ^ mk_bits( data_nbits )(1) )
  dut.insert_error @= 0

  for i in range( 16, 30 ):
    dut.sim_tick()
    assert dut.out == expected[i]
