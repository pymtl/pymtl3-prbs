"""
==========================================================================
PatternGeneratorStreamRTL.py
==========================================================================
PyMTL3 SendIfcRTL (val/rdy) stream wrapper around PatternGenerator.

Advances the LFSR only on valid handshake transfers (send.val & send.rdy)
and holds both state and send.msg steady under downstream backpressure.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from pymtl3 import *
from pymtl3.stdlib.stream.ifcs import SendIfcRTL

from .PatternGenerator import PatternGenerator
from ..utils import get_prbs_spec

#-------------------------------------------------------------------------
# PatternGeneratorStreamRTL
#-------------------------------------------------------------------------

class PatternGeneratorStreamRTL( Component ):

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

    # Components

    s.pg = PatternGenerator(
      data_nbits,
      poly_str  = poly_str,
      invert    = invert,
      msb_first = msb_first,
      reg_out   = False,
    )

    s.state_nbits = s.pg.state_nbits
    s.data_nbits  = s.pg.data_nbits
    s.StateT      = s.pg.StateT
    s.DataT       = s.pg.DataT

    # Interface

    s.send         = SendIfcRTL( s.DataT  )
    s.seed         = InPort    ( s.StateT )
    s.en           = InPort    ()
    s.load         = InPort    ()
    s.insert_error = InPort    ()
    s.error_mask   = InPort    ( s.DataT  )

    # Connections

    s.pg.seed         //= s.seed
    s.pg.load         //= s.load
    s.pg.insert_error //= s.insert_error
    s.pg.error_mask   //= s.error_mask
    s.send.msg        //= s.pg.out

    # Handshake logic: send.val never depends on send.rdy

    @update
    def up_stream_ctrl():
      s.send.val @= s.en & ( ~s.load )
      s.pg.en    @= s.send.val & s.send.rdy

  def line_trace( s ):
    return f'{s.pg.line_trace()}|{s.send}'
