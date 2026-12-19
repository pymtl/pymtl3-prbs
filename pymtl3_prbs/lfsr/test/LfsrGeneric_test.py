"""
==========================================================================
LfsrGeneric_test.py
==========================================================================
Unit tests for LfsrGeneric.

Author : Yanghui Ou
  Date : Aug 23, 2022; Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts

from ..LfsrFL import LfsrFL
from ..LfsrGeneric import LfsrGeneric, _max_order, _num_terms
from ...utils import gen_bitmap_ahd, gen_bitmap_std

#-------------------------------------------------------------------------
# Local parameters
#-------------------------------------------------------------------------

prbs7_poly = 'x^7 + x^6 + 1'
seed       = 97

#-------------------------------------------------------------------------
# test_helpers
#-------------------------------------------------------------------------

def test_bitmap_helpers():
  ahd32 = gen_bitmap_ahd( 32, prbs7_poly )
  assert _max_order( ahd32 ) == 7
  assert max( _num_terms( ahd32 ) ) < 32

#-------------------------------------------------------------------------
# test_rtl_vs_fl
#-------------------------------------------------------------------------

def test_sanity_check( cmdline_opts ):
  ahd_bmap = gen_bitmap_ahd( 8, prbs7_poly )
  dut      = LfsrGeneric( 8, ahd_bmap )
  dut      = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )

  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()
  dut.sim_tick()
  dut.sim_tick()
  dut.sim_tick()

@pytest.mark.parametrize( 'nbits', [ 8, 10, 16, 32 ] )
def test_nbits_ahd( nbits, cmdline_opts ):
  ahd_bmap = gen_bitmap_ahd( nbits, prbs7_poly )
  dut      = LfsrGeneric( nbits, ahd_bmap )
  ref      = LfsrFL( ahd_bmap )

  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()
  dut.sim_tick()

  dut.in_ @= seed
  dut.sim_tick()
  ref_curr = ref.get_next( seed )
  assert dut.out == ref_curr

  for i in range( 100 ):
    dut.in_ @= dut.out
    dut.sim_tick()
    ref_curr = ref.get_next( ref_curr )
    assert dut.out == ref_curr, (
      f'failed at {i}-th iteration: {dut.out} (dut) != {ref_curr} (ref)'
    )

@pytest.mark.parametrize( 'nbits', [ 7, 8, 16 ] )
def test_nbits_std( nbits, cmdline_opts ):
  std_bmap = gen_bitmap_std( nbits, prbs7_poly )
  dut      = LfsrGeneric( nbits, std_bmap )
  ref      = LfsrFL( std_bmap )

  dut = config_model_with_cmdline_opts( dut, cmdline_opts, duts=[] )
  dut.apply( DefaultPassGroup( linetrace=True ) )
  dut.sim_reset()
  dut.sim_tick()

  dut.in_ @= seed
  dut.sim_tick()
  ref_curr = ref.get_next( seed )
  assert dut.out == ref_curr

  for i in range( 64 ):
    dut.in_ @= dut.out
    dut.sim_tick()
    ref_curr = ref.get_next( ref_curr )
    assert dut.out == ref_curr
