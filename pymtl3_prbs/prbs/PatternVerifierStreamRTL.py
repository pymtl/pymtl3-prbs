"""
==========================================================================
PatternVerifierStreamRTL.py
==========================================================================
PyMTL3 RecvIfcRTL (val/rdy) stream wrapper around PatternVerifier.

Accepts words whenever enabled (recv.rdy = en) and pauses the verifier
cleanly on bubble cycles (~recv.val) without dropping lock or counting
spurious errors.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from pymtl3 import *
from pymtl3.stdlib.stream.ifcs import RecvIfcRTL

from .PatternVerifier import PatternVerifier
from ..utils import get_prbs_spec

#-------------------------------------------------------------------------
# PatternVerifierStreamRTL
#-------------------------------------------------------------------------

class PatternVerifierStreamRTL( Component ):

  @classmethod
  def from_prbs( cls, data_nbits, prbs='PRBS7', lock_cycles=31,
                 unlock_threshold=4, err_cnt_nbits=32, invert=None,
                 msb_first=True ):
    spec = get_prbs_spec( prbs )
    inv  = spec.invert if invert is None else bool( invert )
    return cls(
      data_nbits,
      poly_str         = spec.poly_str,
      lock_cycles      = lock_cycles,
      unlock_threshold = unlock_threshold,
      err_cnt_nbits    = err_cnt_nbits,
      invert           = inv,
      msb_first        = msb_first,
    )

  def construct( s, data_nbits, poly_str='x^7 + x^6 + 1',
                 lock_cycles=31, unlock_threshold=4, err_cnt_nbits=32,
                 invert=None, msb_first=True ):

    # Components

    s.pv = PatternVerifier(
      data_nbits,
      poly_str         = poly_str,
      lock_cycles      = lock_cycles,
      unlock_threshold = unlock_threshold,
      err_cnt_nbits    = err_cnt_nbits,
      invert           = invert,
      msb_first        = msb_first,
    )

    s.state_nbits = s.pv.state_nbits
    s.data_nbits  = s.pv.data_nbits
    s.StateT      = s.pv.StateT
    s.DataT       = s.pv.DataT
    s.ErrCntT     = s.pv.ErrCntT

    # Interface

    s.recv           = RecvIfcRTL( s.DataT   )
    s.en             = InPort    ()
    s.clear          = InPort    ()
    s.force_relock   = InPort    ()

    s.locked         = OutPort   ()
    s.error          = OutPort   ()
    s.error_vec      = OutPort   ( s.DataT   )
    s.error_count    = OutPort   ( s.ErrCntT )
    s.error_overflow = OutPort   ()

    # Connections

    s.recv.rdy        //= s.en
    s.pv.in_          //= s.recv.msg
    s.pv.en           //= s.en
    s.pv.clear        //= s.clear
    s.pv.force_relock //= s.force_relock

    s.locked         //= s.pv.locked
    s.error          //= s.pv.error
    s.error_vec      //= s.pv.error_vec
    s.error_count    //= s.pv.error_count
    s.error_overflow //= s.pv.error_overflow

    @update
    def up_hold():
      s.pv.hold @= ~s.recv.val

  def line_trace( s ):
    return f'{s.recv}|{s.pv.line_trace()}'
