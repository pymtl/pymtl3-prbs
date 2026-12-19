"""
==========================================================================
LfsrFL.py
==========================================================================
Functional-level model for parallel LFSR with decoupled state width M and
data width W, supporting standard PRBS presets, polarity inversion, and
configurable bit ordering.

Author : Yanghui Ou
  Date : Sep 5, 2022; Dec 19, 2026
"""

from pymtl3 import *

from ..utils import gen_lfsr_bitmaps, get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# Helper functions
#-------------------------------------------------------------------------
# Evaluate a bitmap (list of M-bit tap masks) on an M-bit Bits value.

def _eval_bitmap( bitmap, state_bits, OutT ):
  out   = OutT(0)
  s_int = int( state_bits )
  for i, mask in enumerate( bitmap ):
    masked = int( mask ) & s_int
    if bin( masked ).count( '1' ) & 1:
      out[i] = b1(1)
  return out

#-------------------------------------------------------------------------
# LfsrFL
#-------------------------------------------------------------------------

class LfsrFL:

  @classmethod
  def from_prbs( cls, data_nbits, prbs='PRBS7', invert=None,
                 msb_first=True ):
    spec = get_prbs_spec( prbs )
    inv  = spec.invert if invert is None else bool( invert )
    return cls(
      data_nbits,
      poly_str  = spec.poly_str,
      invert    = inv,
      msb_first = msb_first,
    )

  @classmethod
  def from_bitmap( cls, bitmap ):
    obj              = cls.__new__( cls )
    obj.nbits        = len( bitmap )
    obj.state_nbits  = obj.nbits
    obj.data_nbits   = obj.nbits
    obj.StateT       = mk_bits( obj.state_nbits )
    obj.DataT        = mk_bits( obj.data_nbits  )
    obj.T            = obj.DataT
    obj.state_bitmap = list( bitmap )
    obj.out_bitmap   = list( bitmap )
    obj.bitmap       = obj.out_bitmap
    obj.invert       = False
    obj.msb_first    = True
    obj.poly_str     = None
    return obj

  def __init__( s, data_nbits_or_bitmap, poly_str='x^7 + x^6 + 1',
                invert=None, msb_first=True ):

    # Allow legacy LfsrFL( bitmap ) calls seamlessly
    if isinstance( data_nbits_or_bitmap, ( list, tuple ) ):
      bitmap         = list( data_nbits_or_bitmap )
      s.nbits        = len( bitmap )
      s.state_nbits  = s.nbits
      s.data_nbits   = s.nbits
      s.StateT       = mk_bits( s.state_nbits )
      s.DataT        = mk_bits( s.data_nbits  )
      s.T            = s.DataT
      s.state_bitmap = bitmap
      s.out_bitmap   = bitmap
      s.bitmap       = bitmap
      s.invert       = False
      s.msb_first    = True
      s.poly_str     = None
      return

    data_nbits           = data_nbits_or_bitmap
    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )

    st_nbits, st_bmap, out_bmap = gen_lfsr_bitmaps(
      data_nbits, s.poly_str, msb_first=s.msb_first
    )

    s.state_nbits  = st_nbits
    s.data_nbits   = data_nbits
    s.nbits        = data_nbits
    s.StateT       = mk_bits( st_nbits   )
    s.DataT        = mk_bits( data_nbits )
    s.T            = s.DataT
    s.state_bitmap = st_bmap
    s.out_bitmap   = out_bmap
    s.bitmap       = out_bmap

  # Advance LFSR by data_nbits serial steps; return ( state_next, out )

  def step( s, state ):
    bits_in    = s.StateT( state )
    state_next = _eval_bitmap( s.state_bitmap, bits_in, s.StateT )
    out        = _eval_bitmap( s.out_bitmap,   bits_in, s.DataT  )
    if s.invert:
      out = ~out
    return ( state_next, out )

  # Convenience wrapper returning the output word for the given state

  def get_next( s, in_ ):
    _, out = s.step( in_ )
    return out

  # Generate nwords consecutive outputs starting from a non-zero seed

  def generate( s, seed, nwords ):
    state = s.StateT( seed )
    if state == 0:
      raise ValueError( 'LFSR seed must be non-zero!' )
    outs = []
    for _ in range( nwords ):
      state, out = s.step( state )
      outs.append( out )
    return outs
