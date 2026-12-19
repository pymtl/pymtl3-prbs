"""
==========================================================================
LfsrComb.py
==========================================================================
Combinational parallel LFSR step engine with decoupled state width M
(polynomial degree) and data width W (arbitrary W >= 1, including W < M
and W > M), compact XOR tap matrices, optional output polarity inversion,
and configurable bit ordering.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from pymtl3 import *

from ..utils import gen_lfsr_bitmaps, get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# Helper functions
#-------------------------------------------------------------------------
# Return the list of active state-bit tap indices for each row of bitmap.

def _bitmap_taps( bitmap ):
  return [
    [ j for j in range( expr.nbits ) if expr[j] ]
    for expr in bitmap
  ]

#-------------------------------------------------------------------------
# LfsrComb
#-------------------------------------------------------------------------
# Combinational LFSR step: maps M-bit state_in to M-bit state_next and
# W-bit out (inverted if invert=True). state_in and state_next are always
# in the internal un-inverted XOR domain where 0 is the lockup state.

class LfsrComb( Component ):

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

  def construct( s, data_nbits, poly_str='x^7 + x^6 + 1',
                 invert=None, msb_first=True ):

    # Local parameters

    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )
    s.data_nbits         = data_nbits

    st_nbits, st_bmap, out_bmap = gen_lfsr_bitmaps(
      data_nbits, s.poly_str, msb_first=s.msb_first
    )

    s.state_nbits = st_nbits
    s.StateT      = mk_bits( st_nbits   )
    s.DataT       = mk_bits( data_nbits )

    # Interface

    s.state_in   = InPort ( s.StateT )
    s.state_next = OutPort( s.StateT )
    s.out        = OutPort( s.DataT  )

    # Compact XOR tap matrices (sized to max active taps per row)

    st_taps  = _bitmap_taps( st_bmap  )
    out_taps = _bitmap_taps( out_bmap )

    st_max  = max( max( len( t ) for t in st_taps  ), 1 )
    out_max = max( max( len( t ) for t in out_taps ), 1 )

    s.st_xor  = [ Wire( st_max  ) for _ in range( st_nbits   ) ]
    s.out_xor = [ Wire( out_max ) for _ in range( data_nbits ) ]
    s.out_raw = Wire( s.DataT )

    for i, taps in enumerate( st_taps ):
      for k in range( st_max ):
        if k < len( taps ):
          s.st_xor[i][k] //= s.state_in[taps[k]]
        else:
          s.st_xor[i][k] //= b1(0)

    for i, taps in enumerate( out_taps ):
      for k in range( out_max ):
        if k < len( taps ):
          s.out_xor[i][k] //= s.state_in[taps[k]]
        else:
          s.out_xor[i][k] //= b1(0)

    # Combinational XOR reduction for next state (unique block names
    # required by PyMTL3 AST cache across parameterizations)

    if st_nbits == 1:
      @update
      def up_state_next_1b():
        s.state_next @= reduce_xor( s.st_xor[0] )
    else:
      @update
      def up_state_next_nb():
        for i in range( st_nbits ):
          s.state_next[i] @= reduce_xor( s.st_xor[i] )

    # Combinational XOR reduction for output word

    if data_nbits == 1:
      @update
      def up_out_raw_1b():
        s.out_raw @= reduce_xor( s.out_xor[0] )
    else:
      @update
      def up_out_raw_nb():
        for i in range( data_nbits ):
          s.out_raw[i] @= reduce_xor( s.out_xor[i] )

    # Optional ITU-T / IEEE output polarity inversion

    if s.invert:
      @update
      def up_out_inv():
        s.out @= ~s.out_raw
    else:
      s.out //= s.out_raw

  def line_trace( s ):
    return f'{s.state_in}->{s.state_next}({s.out})'
