"""
==========================================================================
LfsrGeneric.py
==========================================================================
Generate an RTL LFSR instance based on an input bitmap, with compact XOR
tap matrices sized to the maximum active tap count per row.

Author : Yanghui Ou
  Date : Sep 6, 2022; Dec 19, 2026
"""

from pymtl3 import *
from pymtl3.stdlib.basic_rtl import Reg

#-------------------------------------------------------------------------
# Helper functions
#-------------------------------------------------------------------------
# Return the highest active state-bit order (1-indexed) across the bitmap.

def _max_order( bitmap ):
  max_ord = 0
  for expr in bitmap:
    val = int( expr )
    if val:
      max_ord = max( max_ord, val.bit_length() )
  return max_ord

# Return the number of active taps (ones) in each row of the bitmap.

def _num_terms( bitmap ):
  return [ bin( int( expr ) ).count( '1' ) for expr in bitmap ]

#-------------------------------------------------------------------------
# LfsrGeneric
#-------------------------------------------------------------------------

class LfsrGeneric( Component ):

  def construct( s, nbits, bitmap ):

    # Checks

    assert nbits == len( bitmap ), f'invalid bitmap for {nbits}-bit'

    # Local parameters

    s.nbits   = nbits
    s.T       = mk_bits( nbits )
    max_order = _max_order( bitmap )
    num_terms = _num_terms( bitmap )
    max_terms = max( max( num_terms ), 1 )
    assert max_order <= nbits, f'bitmap order {max_order} exceeds {nbits}'

    # Interface

    s.in_ = InPort ( nbits )
    s.out = OutPort( nbits )

    # Compact XOR input matrix (nbits x max_terms instead of nbits^2)

    s.xor_in = [ Wire( max_terms ) for _ in range( nbits ) ]

    # Components

    s.lfsr = Reg( s.T )

    # Connections

    s.lfsr.in_ //= s.in_

    for i, expr in enumerate( bitmap ):
      taps = [ j for j in range( expr.nbits ) if expr[j] ]
      for k in range( max_terms ):
        if k < len( taps ):
          s.xor_in[i][k] //= s.lfsr.out[taps[k]]
        else:
          s.xor_in[i][k] //= b1(0)

    # Logic

    if nbits == 1:
      @update
      def up_out_1b():
        s.out @= reduce_xor( s.xor_in[0] )
    else:
      @update
      def up_out_nb():
        for i in range( nbits ):
          s.out[i] @= reduce_xor( s.xor_in[i] )

  def line_trace( s ):
    return f'{s.in_}({s.lfsr.out}){s.out}'
