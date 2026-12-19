"""
==========================================================================
PatternGenerator.py
==========================================================================
RTL implementation for a parallel PRBS pattern generator.

Features:
- Decoupled LFSR state width M (polynomial degree) and data width W
  (supports arbitrary W >= 1, including W < M and W > M).
- Standard ITU-T O.150 / IEEE 802.3 presets and optional output polarity
  inversion and bit ordering via LfsrComb.
- Reset-to-seed initialization with automatic zero-lockup protection.
- Separate en (advance/hold) and load (synchronous seed reload) controls.
- Non-corrupting single-bit (insert_error) and multi-bit (error_mask)
  error injection.
- Optional registered output (reg_out=True) for high-speed timing closure.

Author : Yanghui Ou
  Date : Aug 24, 2022; Dec 19, 2026
"""

from pymtl3 import *

from ..lfsr import LfsrComb
from ..utils import get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# PatternGenerator
#-------------------------------------------------------------------------

class PatternGenerator( Component ):

  @classmethod
  def from_prbs( cls, data_nbits, prbs='PRBS7', invert=None,
                 msb_first=True, reg_out=False ):
    spec = get_prbs_spec( prbs )
    inv  = spec.invert if invert is None else bool( invert )
    return cls(
      data_nbits,
      poly_str  = spec.poly_str,
      invert    = inv,
      msb_first = msb_first,
      reg_out   = reg_out,
    )

  def construct( s, data_nbits, poly_str='x^7 + x^6 + 1',
                 invert=None, msb_first=True, reg_out=False ):

    # Local parameters

    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )
    s.reg_out            = bool( reg_out   )
    s.data_nbits         = data_nbits

    # Components

    s.lfsr = LfsrComb(
      data_nbits,
      poly_str  = s.poly_str,
      invert    = s.invert,
      msb_first = s.msb_first,
    )

    s.state_nbits = s.lfsr.state_nbits
    s.StateT      = s.lfsr.StateT
    s.DataT       = s.lfsr.DataT

    # Interface

    s.seed         = InPort ( s.StateT )  # Initial / reload LFSR state
    s.en           = InPort ()            # Advance when 1; hold when 0
    s.load         = InPort ()            # Synchronous reload of seed
    s.insert_error = InPort ()            # Invert output LSB when 1
    s.error_mask   = InPort ( s.DataT  )  # Multi-bit error mask
    s.out          = OutPort( s.DataT  )  # PRBS output word

    # Internal wires and registers

    s.state_r   = Wire( s.StateT )
    s.safe_seed = Wire( s.StateT )
    s.err_bits  = Wire( s.DataT  )
    s.out_comb  = Wire( s.DataT  )

    # Connections

    s.lfsr.state_in //= s.state_r

    # Guard against all-zero seed lockup (defaults to 1 if seed == 0)

    @update
    def up_safe_seed():
      if s.seed != 0:
        s.safe_seed @= s.seed
      else:
        s.safe_seed @= s.StateT(1)

    # Combine single-bit insert_error and multi-bit error_mask

    if data_nbits == 1:
      @update
      def up_err_bits_1b():
        s.err_bits @= s.error_mask | s.insert_error
    else:
      @update
      def up_err_bits_nb():
        s.err_bits @= s.error_mask | zext( s.insert_error, data_nbits )

    # Combinational output with non-corrupting error injection

    @update
    def up_out_comb():
      s.out_comb @= s.lfsr.out ^ s.err_bits

    # LFSR state register: reset -> safe_seed, load -> safe_seed,
    # en -> state_next, else -> hold

    @update_ff
    def up_state_r():
      if   s.reset: s.state_r <<= s.safe_seed
      elif s.load:  s.state_r <<= s.safe_seed
      elif s.en:    s.state_r <<= s.lfsr.state_next
      else:         s.state_r <<= s.state_r

    # Output stage (combinational or registered)

    if s.reg_out:
      s.out_r = Wire( s.DataT )

      @update_ff
      def up_out_r():
        if   s.reset:            s.out_r <<= 0
        elif s.en & ( ~s.load ): s.out_r <<= s.out_comb
        else:                    s.out_r <<= s.out_r

      s.out //= s.out_r
    else:
      s.out //= s.out_comb

  def line_trace( s ):
    ctrl = 'L' if s.load else ( ' ' if s.en else '#' )
    return f'({ctrl}[{s.state_r}]){s.out}'
