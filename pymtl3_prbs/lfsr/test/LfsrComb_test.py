"""
==========================================================================
LfsrComb_test.py
==========================================================================
Unit tests for LfsrComb RTL against LfsrFL across standard PRBS presets,
arbitrary data widths (W < M, W == M, W > M), polarity inversion, and bit
ordering, including Verilog translation/import co-simulation.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts

from ..LfsrComb import LfsrComb
from ..LfsrFL import LfsrFL

#-------------------------------------------------------------------------
# Helper
#-------------------------------------------------------------------------

def run_lfsr_comb_test( data_nbits, prbs, invert, msb_first, cmdline_opts ):
  dut = LfsrComb.from_prbs(
    data_nbits, prbs, invert=invert, msb_first=msb_first
  )
  ref = LfsrFL.from_prbs(
    data_nbits, prbs, invert=invert, msb_first=msb_first
  )

  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()

  state = ref.StateT( 97 )
  for i in range( 64 ):
    dut.state_in @= state
    dut.sim_eval_combinational()
    ref_state, ref_out = ref.step( state )
    assert dut.state_next == ref_state, f'state mismatch at step {i}'
    assert dut.out        == ref_out,   f'out mismatch at step {i}'
    dut.sim_tick()
    state = ref_state

#-------------------------------------------------------------------------
# Test cases
#-------------------------------------------------------------------------

def test_sanity_check( cmdline_opts ):
  run_lfsr_comb_test( 8, 'PRBS7', None, True, cmdline_opts )

@pytest.mark.parametrize( 'prbs,data_nbits,invert,msb_first', [
  ( 'PRBS7',  1,  False, True  ),  # W = 1 serial
  ( 'PRBS7',  7,  False, True  ),  # W == M
  ( 'PRBS7',  8,  False, True  ),  # W > M
  ( 'PRBS7',  32, False, False ),  # W >> M, LSB-first
  ( 'PRBS9',  8,  True,  True  ),  # W < M, inverted
  ( 'PRBS15', 8,  None,  True  ),  # W < M, default ITU-T invert=True
  ( 'PRBS23', 16, None,  False ),  # W < M, LSB-first, invert=True
  ( 'PRBS31', 1,  None,  True  ),  # Serial PRBS-31
  ( 'PRBS31', 16, None,  True  ),  # 16-bit PRBS-31 (W < M)
  ( 'PRBS31', 32, None,  True  ),  # 32-bit PRBS-31 (W > M)
])
def test_lfsr_comb_matrix( prbs, data_nbits, invert, msb_first,
                           cmdline_opts ):
  run_lfsr_comb_test( data_nbits, prbs, invert, msb_first, cmdline_opts )
