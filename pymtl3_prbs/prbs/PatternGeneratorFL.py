"""
==========================================================================
PatternGeneratorFL.py
==========================================================================
Functional-level model for a parallel PRBS pattern generator mirroring
PatternGenerator RTL semantics (decoupled state/data widths, standard
ITU-T/IEEE presets, polarity inversion, bit ordering, zero-seed lockup
guard, seed reload, and non-corrupting error injection).

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from pymtl3 import *

from ..lfsr import LfsrFL
from ..utils import get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# PatternGeneratorFL
#-------------------------------------------------------------------------

class PatternGeneratorFL:

  @classmethod
  def from_prbs( cls, data_nbits, prbs='PRBS7', seed=1, invert=None,
                 msb_first=True ):
    spec = get_prbs_spec( prbs )
    inv  = spec.invert if invert is None else bool( invert )
    return cls(
      data_nbits,
      poly_str  = spec.poly_str,
      seed      = seed,
      invert    = inv,
      msb_first = msb_first,
    )

  def __init__( s, data_nbits, poly_str='x^7 + x^6 + 1', seed=1,
                invert=None, msb_first=True ):
    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )
    s.lfsr               = LfsrFL(
      data_nbits,
      poly_str  = s.poly_str,
      invert    = s.invert,
      msb_first = s.msb_first,
    )

    s.state_nbits = s.lfsr.state_nbits
    s.data_nbits  = s.lfsr.data_nbits
    s.StateT      = s.lfsr.StateT
    s.DataT       = s.lfsr.DataT
    s.state       = s.StateT( 1 )
    s.load_seed( seed )

  # Load a new seed with automatic zero-lockup guard

  def load_seed( s, seed ):
    bits    = s.StateT( seed )
    s.state = bits if bits != 0 else s.StateT( 1 )

  # Advance LFSR and return next output word (optional error injection)

  def next_word( s, insert_error=False, error_mask=0 ):
    s.state, out = s.lfsr.step( s.state )
    err = s.DataT( error_mask )
    if insert_error:
      err = err | s.DataT( 1 )
    return out ^ err

  # Generate nwords consecutive clean PRBS output words

  def generate( s, nwords ):
    return [ s.next_word() for _ in range( nwords ) ]
