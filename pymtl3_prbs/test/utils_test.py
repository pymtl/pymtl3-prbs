"""
==========================================================================
utils_test.py
==========================================================================
Unit tests for polynomial parsing, PRBS presets, and LFSR bitmaps.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import pytest

from pymtl3 import *

from ..utils import (
  PRBS_PRESETS,
  _poly_to_bits,
  format_equations,
  gen_bitmap_ahd,
  gen_bitmap_std,
  gen_lfsr_bitmaps,
  get_prbs_spec,
  parse_poly,
  resolve_poly,
)

#-------------------------------------------------------------------------
# Helper functions
#-------------------------------------------------------------------------
# Evaluate a single bitmap step on an integer state vector.

def _eval_bitmap( bitmap, state_int ):
  out = 0
  for i, expr in enumerate( bitmap ):
    masked = int( expr ) & state_int
    if bin( masked ).count( '1' ) & 1:
      out |= 1 << i
  return out

# Multiply two M x M GF(2) matrices represented as lists of row bitmasks.

def _gf2_mat_mul( a, b ):
  m   = len( a )
  res = [ 0 ] * m
  for i in range( m ):
    row = 0
    ai  = a[i]
    for k in range( m ):
      if ( ai >> k ) & 1:
        row ^= b[k]
    res[i] = row
  return res

# Raise an M x M GF(2) matrix to power exp via repeated squaring.

def _gf2_mat_pow( mat, exp ):
  m    = len( mat )
  res  = [ 1 << i for i in range( m ) ]
  base = list( mat )
  while exp > 0:
    if exp & 1:
      res = _gf2_mat_mul( res, base )
    base = _gf2_mat_mul( base, base )
    exp >>= 1
  return res

# Return distinct prime factors of n.

def _prime_factors( n ):
  factors = []
  d       = 2
  while d * d <= n:
    if n % d == 0:
      factors.append( d )
      while n % d == 0:
        n //= d
    d += 1
  if n > 1:
    factors.append( n )
  return factors

#-------------------------------------------------------------------------
# test_parse_poly_valid
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'poly_str,exp_deg,exp_taps', [
  ( 'x^7 + x^6 + 1',        7,  ( 6, 7 )      ),
  ( '1 + x^6 + x^7',        7,  ( 6, 7 )      ),
  ( 'X^7+X^6+1',            7,  ( 6, 7 )      ),
  ( '  x^4 + x + 1  ',      4,  ( 1, 4 )      ),
  ( 'x^31 + x^28 + 1',      31, ( 28, 31 )    ),
  ( 'x^8 + x^6 + x^5 + x^4 + 1', 8, ( 4, 5, 6, 8 ) ),
])
def test_parse_poly_valid( poly_str, exp_deg, exp_taps ):
  deg, taps = parse_poly( poly_str )
  assert deg  == exp_deg
  assert taps == exp_taps

#-------------------------------------------------------------------------
# test_parse_poly_invalid
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'bad_poly', [
  '',
  '   ',
  '1',
  'x^7 + x^6',
  'x^7 + x^6 + 1 + garbage',
  '++++ + 1',
  'x^7 + x^0 + 1',
  'x^7 + x^7 + 1',
  'x^7 + x^6 + 1 + 1',
  'x^ + 1',
  'y^7 + y^6 + 1',
  'x^-3 + 1',
])
def test_parse_poly_invalid( bad_poly ):
  with pytest.raises( ValueError ):
    parse_poly( bad_poly )

#-------------------------------------------------------------------------
# test_poly_to_bits
#-------------------------------------------------------------------------

def test_poly_to_bits():
  b = _poly_to_bits( 'x^7 + x^6 + 1' )
  assert b.nbits == 7
  assert b == Bits7( 0b1100000 )

  b_x = _poly_to_bits( 'x^4 + x + 1' )
  assert b_x.nbits == 4
  assert b_x == Bits4( 0b1001 )

#-------------------------------------------------------------------------
# test_prbs_presets_and_primitivity
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'name', list( PRBS_PRESETS.keys() ) )
def test_prbs_presets_primitivity( name ):
  spec = get_prbs_spec( name )
  deg, _ = parse_poly( spec.poly_str )
  assert deg == spec.degree

  # Verify companion matrix has maximal period 2^M - 1 over GF(2)
  m, state_bmap, _ = gen_lfsr_bitmaps( 1, spec.poly_str )
  assert m == spec.degree
  mat    = [ int( row ) for row in state_bmap ]
  ident  = [ 1 << i for i in range( m ) ]
  period = ( 1 << m ) - 1

  assert _gf2_mat_pow( mat, period ) == ident
  for p in _prime_factors( period ):
    assert _gf2_mat_pow( mat, period // p ) != ident

def test_prbs_preset_lookup_and_resolve():
  spec = get_prbs_spec( 'prbs-31' )
  assert spec.name   == 'PRBS31'
  assert spec.degree == 31
  assert spec.invert is True

  assert get_prbs_spec( 'prbs_15' ).name == 'PRBS15'
  assert get_prbs_spec( spec ) is spec

  poly, inv = resolve_poly( 'PRBS31' )
  assert poly == 'x^31 + x^28 + 1'
  assert inv is True

  poly, inv = resolve_poly( 'PRBS31', invert=False )
  assert inv is False

  poly, inv = resolve_poly( 'x^7 + x^6 + 1' )
  assert poly == 'x^7 + x^6 + 1'
  assert inv is False

  poly, inv = resolve_poly( 'x^7 + x^6 + 1', invert=True )
  assert inv is True

  with pytest.raises( ValueError ):
    get_prbs_spec( 'PRBS99' )

#-------------------------------------------------------------------------
# test_gen_bitmap_std_width_fix
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'nbits', [ 7, 8, 16, 32 ] )
def test_gen_bitmap_std_width( nbits ):
  bmap = gen_bitmap_std( nbits, 'x^7 + x^6 + 1' )
  assert len( bmap ) == nbits
  for row in bmap:
    assert row.nbits == nbits

#-------------------------------------------------------------------------
# test_gen_lfsr_bitmaps_serial_equivalence
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs', [ 'PRBS7', 'PRBS9', 'PRBS15', 'PRBS31' ] )
@pytest.mark.parametrize( 'data_nbits', [ 1, 7, 8, 10, 16, 20, 32 ] )
@pytest.mark.parametrize( 'msb_first', [ True, False ] )
def test_gen_lfsr_bitmaps_serial_equiv( prbs, data_nbits, msb_first ):
  spec = get_prbs_spec( prbs )
  m, st_bmap, out_bmap = gen_lfsr_bitmaps(
    data_nbits, spec.poly_str, msb_first=msb_first
  )
  assert m == spec.degree
  assert len( st_bmap  ) == m
  assert len( out_bmap ) == data_nbits
  for row in st_bmap + out_bmap:
    assert row.nbits == m

  # Reference 1-bit serial LFSR
  _, st_1, out_1 = gen_lfsr_bitmaps( 1, spec.poly_str, msb_first=True )
  seed     = 0x5A & ( ( 1 << m ) - 1 )
  nwords   = 12
  ref_bits = []
  s_ref    = seed
  for _ in range( nwords * data_nbits ):
    b     = _eval_bitmap( out_1, s_ref )
    s_ref = _eval_bitmap( st_1,  s_ref )
    ref_bits.append( b )

  # Parallel unrolled LFSR
  par_bits = []
  s_par    = seed
  for _ in range( nwords ):
    word  = _eval_bitmap( out_bmap, s_par )
    s_par = _eval_bitmap( st_bmap,  s_par )
    if msb_first:
      for k in range( data_nbits-1, -1, -1 ):
        par_bits.append( ( word >> k ) & 1 )
    else:
      for k in range( data_nbits ):
        par_bits.append( ( word >> k ) & 1 )

  assert par_bits == ref_bits
  assert s_par    == s_ref

#-------------------------------------------------------------------------
# test_gen_bitmap_ahd_and_format_equations
#-------------------------------------------------------------------------

def test_gen_bitmap_ahd_matches_gen_lfsr_bitmaps():
  ahd = gen_bitmap_ahd( 8, 'x^7 + x^6 + 1' )
  _, _, out_bmap = gen_lfsr_bitmaps( 8, 'x^7 + x^6 + 1', msb_first=True )
  assert len( ahd ) == 8
  for a, b in zip( ahd, out_bmap ):
    assert a.nbits == 8
    assert int( a ) == int( b )

def test_format_equations():
  bmap  = [ Bits4( 0b0101 ), Bits4( 0b0000 ) ]
  lines = format_equations( bmap, lhs_prefix='y', rhs_prefix='x' )
  assert lines == [ 'y[0] <= x[0] ^ x[2]', 'y[1] <= 0' ]
