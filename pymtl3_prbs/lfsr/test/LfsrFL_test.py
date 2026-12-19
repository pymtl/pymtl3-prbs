"""
==========================================================================
LfsrFL_test.py
==========================================================================
Unit tests for LfsrFL.

Author : Yanghui Ou
  Date : Sep 5, 2022; Dec 19, 2026
"""

import pytest

from pymtl3 import *

from ..LfsrFL import LfsrFL
from ...utils import gen_bitmap_ahd, gen_bitmap_std

#-------------------------------------------------------------------------
# Local parameters
#-------------------------------------------------------------------------

prbs7_poly = 'x^7 + x^6 + 1'
seed       = 97

#-------------------------------------------------------------------------
# Legacy bitmap mode tests
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'nbits', [ 8, 10, 16, 32 ] )
def test_prbs7_std( nbits ):
  bmap = gen_bitmap_std( nbits, prbs7_poly )
  dut  = LfsrFL( bmap )

  # Warm-up
  curr = dut.get_next( seed )
  for _ in range( nbits ):
    curr = dut.get_next( curr )

  # Verify full maximal period (2^7 - 1 = 127)
  seq   = [ curr ]
  count = 1
  while True:
    curr = dut.get_next( curr )
    if curr == seq[0]:
      break
    assert curr not in seq
    seq.append( curr )
    count += 1

  assert count == 127

@pytest.mark.parametrize( 'nbits', [ 8, 10, 16, 32 ] )
def test_prbs7_ahd( nbits ):
  bmap = gen_bitmap_ahd( nbits, prbs7_poly )
  dut  = LfsrFL( bmap )

  # Warm-up
  curr = dut.get_next( seed )
  for _ in range( nbits ):
    curr = dut.get_next( curr )

  # Verify full maximal period (2^7 - 1 = 127)
  seq   = [ curr ]
  count = 1
  while True:
    curr = dut.get_next( curr )
    if curr == seq[0]:
      break
    assert curr not in seq
    seq.append( curr )
    count += 1

  assert count == 127

#-------------------------------------------------------------------------
# Decoupled state/data width, preset, invert, and bit-order tests
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs', [
  'PRBS7', 'PRBS9', 'PRBS11', 'PRBS15', 'PRBS23', 'PRBS31',
])
@pytest.mark.parametrize( 'data_nbits', [ 1, 7, 8, 16, 32 ] )
@pytest.mark.parametrize( 'msb_first', [ True, False ] )
def test_lfsr_fl_vs_serial( prbs, data_nbits, msb_first ):
  ser = LfsrFL.from_prbs( 1,          prbs, msb_first=True      )
  par = LfsrFL.from_prbs( data_nbits, prbs, msb_first=msb_first )

  nwords   = 16
  ser_outs = ser.generate( seed, nwords * data_nbits )
  par_outs = par.generate( seed, nwords )

  ser_bits = [ int( b ) for b in ser_outs ]
  par_bits = []
  for w in par_outs:
    if msb_first:
      for k in range( data_nbits-1, -1, -1 ):
        par_bits.append( int( w[k] ) )
    else:
      for k in range( data_nbits ):
        par_bits.append( int( w[k] ) )

  assert par_bits == ser_bits

def test_lfsr_fl_invert_and_zero_seed():
  fl_norm = LfsrFL.from_prbs( 8, 'PRBS15', invert=False )
  fl_inv  = LfsrFL.from_prbs( 8, 'PRBS15', invert=True  )
  fl_dflt = LfsrFL.from_prbs( 8, 'PRBS15' )

  assert fl_dflt.invert is True

  outs_norm = fl_norm.generate( seed, 20 )
  outs_inv  = fl_inv.generate ( seed, 20 )
  outs_dflt = fl_dflt.generate( seed, 20 )

  assert outs_dflt == outs_inv
  for a, b in zip( outs_norm, outs_inv ):
    assert b == ~a

  with pytest.raises( ValueError ):
    fl_norm.generate( 0, 10 )
