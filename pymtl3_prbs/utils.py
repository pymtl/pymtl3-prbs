"""
==========================================================================
utils.py
==========================================================================
Utility functions and standard presets for LFSR and PRBS generation.

Each output or next-state bit is represented as a bitmask over the LFSR
state vector `x[0..M-1]`, where `x[0]` is the newest state bit and
`x[M-1]` is the oldest state bit. For example, `0b0101` represents
`x[0] ^ x[2]`.

Author : Yanghui Ou
  Date : Sep 1, 2022; Dec 19, 2026
"""

from collections import namedtuple
import re

from pymtl3 import *

#-------------------------------------------------------------------------
# Standard PRBS presets (ITU-T O.150 / IEEE 802.3)
#-------------------------------------------------------------------------
# Standard PRBS-15, PRBS-23, and PRBS-31 streams are transmitted inverted
# (XNOR / all-ones forbidden state) per ITU-T O.150 and IEEE 802.3.

PrbsSpec = namedtuple( 'PrbsSpec', [ 'name', 'poly_str', 'degree', 'invert' ] )

PRBS_PRESETS = {
  'PRBS7'  : PrbsSpec( 'PRBS7',  'x^7 + x^6 + 1',   7,  False ),
  'PRBS9'  : PrbsSpec( 'PRBS9',  'x^9 + x^5 + 1',   9,  False ),
  'PRBS11' : PrbsSpec( 'PRBS11', 'x^11 + x^9 + 1',  11, False ),
  'PRBS15' : PrbsSpec( 'PRBS15', 'x^15 + x^14 + 1', 15, True  ),
  'PRBS20' : PrbsSpec( 'PRBS20', 'x^20 + x^3 + 1',  20, False ),
  'PRBS23' : PrbsSpec( 'PRBS23', 'x^23 + x^18 + 1', 23, True  ),
  'PRBS31' : PrbsSpec( 'PRBS31', 'x^31 + x^28 + 1', 31, True  ),
}

_RE_TERM = re.compile( r'^(?:1|[xX](?:\^([1-9]\d*))?)$' )

#-------------------------------------------------------------------------
# get_prbs_spec
#-------------------------------------------------------------------------
# Look up a standard PRBS specification by name (e.g., 'PRBS7', 'prbs31').

def get_prbs_spec( prbs ):
  if isinstance( prbs, PrbsSpec ):
    return prbs
  if not isinstance( prbs, str ):
    raise ValueError( f'Unsupported PRBS preset: {prbs!r}' )
  key = prbs.strip().upper().replace( '-', '' ).replace( '_', '' )
  if key not in PRBS_PRESETS:
    valid = ', '.join( PRBS_PRESETS.keys() )
    raise ValueError( f'Unknown PRBS preset {prbs!r}; valid presets: {valid}' )
  return PRBS_PRESETS[key]

#-------------------------------------------------------------------------
# parse_poly
#-------------------------------------------------------------------------
# Parse a GF(2) LFSR polynomial string (e.g., 'x^7 + x^6 + 1' or
# '1 + x^6 + x^7') and return ( degree, taps ), where taps is a sorted
# tuple of positive integer exponents.

def parse_poly( poly_str ):
  if not isinstance( poly_str, str ) or not poly_str.strip():
    raise ValueError( f'{poly_str!r} is not a valid polynomial for LFSR!' )

  raw_terms = poly_str.split( '+' )
  has_const = False
  taps      = set()

  for raw in raw_terms:
    tok = raw.strip()
    m   = _RE_TERM.match( tok )
    if not m:
      raise ValueError( f'{poly_str!r} is not a valid polynomial for LFSR!' )
    if tok == '1':
      if has_const:
        raise ValueError(
          f'Duplicate constant term in polynomial {poly_str!r}!'
        )
      has_const = True
    else:
      order = 1 if m.group(1) is None else int( m.group(1) )
      if order in taps:
        raise ValueError(
          f'Duplicate term x^{order} in polynomial {poly_str!r}!'
        )
      taps.add( order )

  if not has_const or not taps:
    raise ValueError(
      f'{poly_str!r} must contain at least one x^k term and "+ 1"!'
    )

  sorted_taps = tuple( sorted( taps ) )
  return ( sorted_taps[-1], sorted_taps )

#-------------------------------------------------------------------------
# resolve_poly
#-------------------------------------------------------------------------
# Resolve either a standard PRBS preset name (e.g., 'PRBS31') or an
# explicit polynomial string into ( poly_str, invert ).

def resolve_poly( poly_or_prbs, invert=None ):
  if isinstance( poly_or_prbs, PrbsSpec ):
    spec = poly_or_prbs
    return ( spec.poly_str, spec.invert if invert is None else bool( invert ) )

  if isinstance( poly_or_prbs, str ):
    key = poly_or_prbs.strip().upper().replace( '-', '' ).replace( '_', '' )
    if key in PRBS_PRESETS:
      spec = PRBS_PRESETS[key]
      inv  = spec.invert if invert is None else bool( invert )
      return ( spec.poly_str, inv )

  parse_poly( poly_or_prbs )
  return ( poly_or_prbs, False if invert is None else bool( invert ) )

#-------------------------------------------------------------------------
# _poly_to_bits
#-------------------------------------------------------------------------
# Convert polynomial string to a Bits<degree> tap mask where bit (k - 1)
# is set for each x^k term.

def _poly_to_bits( poly_str ):
  degree, taps = parse_poly( poly_str )
  T   = mk_bits( degree )
  ret = T(0)
  for n in taps:
    ret[n-1] = b1(1)
  return ret

#-------------------------------------------------------------------------
# gen_lfsr_bitmaps
#-------------------------------------------------------------------------
# Generate unrolled next-state and output bitmaps for an LFSR advancing
# data_nbits serial steps per cycle. Supports arbitrary data_nbits >= 1,
# including data_nbits < poly_degree (e.g., 8/16-bit PRBS-31) as well as
# data_nbits >= poly_degree (e.g., 32-bit PRBS-7).
#
# Returns ( state_nbits, state_bitmap, out_bitmap ):
#   - state_nbits  : polynomial degree M (minimum required register width)
#   - state_bitmap : list of M Bits<M> masks for next_state[0..M-1]
#   - out_bitmap   : list of W Bits<M> masks for out[0..W-1]
#
# When msb_first=True, out[W-1] is the oldest new serial bit and out[0] is
# the newest new serial bit. When msb_first=False, out[0] is the oldest
# and out[W-1] is the newest.

def gen_lfsr_bitmaps( data_nbits, poly_str, msb_first=True ):
  if data_nbits < 1:
    raise ValueError( f'data_nbits must be >= 1, got {data_nbits}' )

  resolved_poly, _ = resolve_poly( poly_str )
  state_nbits, taps = parse_poly( resolved_poly )
  StateT = mk_bits( state_nbits )

  # Symbolic initial state: state[i] represents input bit x[i]
  state     = [ StateT(1) << i for i in range( state_nbits ) ]
  out_chron = []

  # Unroll data_nbits serial Fibonacci LFSR steps
  for _ in range( data_nbits ):
    new_bit = StateT(0)
    for tap in taps:
      new_bit ^= state[tap-1]
    state = [ new_bit ] + state[:-1]
    out_chron.append( new_bit )

  if msb_first:
    out_bitmap = list( reversed( out_chron ) )
  else:
    out_bitmap = list( out_chron )

  return ( state_nbits, state, out_bitmap )

#-------------------------------------------------------------------------
# gen_bitmap_std
#-------------------------------------------------------------------------
# Generate 1-bit-per-cycle shift bitmap for an nbits-wide register
# (requires nbits >= poly_degree).

def gen_bitmap_std( nbits, poly_str ):
  resolved_poly, _ = resolve_poly( poly_str )
  bitstream = _poly_to_bits( resolved_poly )
  assert nbits >= bitstream.nbits, f'{nbits}-bit is too short for {poly_str}!'
  T = mk_bits( nbits )

  # x[0] <= input tap expression (zero-extended to nbits)
  bitmap = [ zext( bitstream, nbits ) ]

  # x[i] <= x[i-1]
  for i in range( 1, nbits ):
    bitmap.append( T(1) << ( i-1 ) )

  return bitmap

#-------------------------------------------------------------------------
# gen_bitmap_ahd
#-------------------------------------------------------------------------
# Generate nbits-bit lookahead bitmap for an nbits-wide register
# (requires nbits >= poly_degree).

def gen_bitmap_ahd( nbits, poly_str, msb_first=True ):
  resolved_poly, _ = resolve_poly( poly_str )
  degree, _ = parse_poly( resolved_poly )
  assert nbits >= degree, f'{nbits}-bit is too short for {poly_str}!'
  _, _, out_bitmap = gen_lfsr_bitmaps(
    nbits, resolved_poly, msb_first=msb_first
  )
  return [ zext( expr, nbits ) for expr in out_bitmap ]

#-------------------------------------------------------------------------
# format_equations / print_equation
#-------------------------------------------------------------------------
# Format or print Boolean XOR equations represented by a bitmap.

def format_equations( bitmap, lhs_prefix='x', rhs_prefix='x' ):
  lines = []
  for i, expr in enumerate( bitmap ):
    terms = [ f'{rhs_prefix}[{j}]' for j in range( expr.nbits ) if expr[j] ]
    rhs   = ' ^ '.join( terms ) if terms else '0'
    lines.append( f'{lhs_prefix}[{i}] <= {rhs}' )
  return lines

def print_equation( bitmap ):
  for line in format_equations( bitmap ):
    print( line )
