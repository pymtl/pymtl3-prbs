"""
==========================================================================
PatternVerifierFL.py
==========================================================================
Functional-level model for a self-synchronizing parallel PRBS verifier
mirroring PatternVerifier RTL semantics (multi-cycle shift-in lock for
W < M, lockup-state rejection, unlock hysteresis, saturating bit-error
popcount, counter clear, force_relock, and BER reporting).

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from pymtl3 import *

from ..lfsr import LfsrFL
from ..utils import get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# PatternVerifierFL
#-------------------------------------------------------------------------

class PatternVerifierFL:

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

  def __init__( s, data_nbits, poly_str='x^7 + x^6 + 1',
                lock_cycles=31, unlock_threshold=4, err_cnt_nbits=32,
                invert=None, msb_first=True ):
    assert lock_cycles      >= 1, 'lock_cycles must be >= 1'
    assert unlock_threshold >= 1, 'unlock_threshold must be >= 1'
    pop_nbits = clog2( data_nbits + 1 )
    assert err_cnt_nbits >= pop_nbits, (
      f'err_cnt_nbits ({err_cnt_nbits}) must be >= {pop_nbits}'
    )

    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )
    s.lock_cycles        = lock_cycles
    s.unlock_threshold   = unlock_threshold
    s.err_cnt_nbits      = err_cnt_nbits
    s.err_cnt_max        = ( 1 << err_cnt_nbits ) - 1

    s.lfsr = LfsrFL(
      data_nbits,
      poly_str  = s.poly_str,
      invert    = s.invert,
      msb_first = s.msb_first,
    )

    s.state_nbits = s.lfsr.state_nbits
    s.data_nbits  = s.lfsr.data_nbits
    s.StateT      = s.lfsr.StateT
    s.DataT       = s.lfsr.DataT
    s.seed_cycles = ( s.state_nbits + s.data_nbits - 1 ) // s.data_nbits

    s.reset()

  # Reset all verifier state and counters

  def reset( s ):
    s.state              = s.StateT( 0 )
    s.locked             = False
    s.fill_count         = 0
    s.match_count        = 0
    s.err_streak         = 0
    s.error_count        = 0
    s.error_overflow     = False
    s.total_bits_checked = 0

  # Clear error counters without losing lock

  def clear( s ):
    s.error_count        = 0
    s.error_overflow     = False
    s.total_bits_checked = 0

  # Force re-synchronization without clearing error counters

  def force_relock( s ):
    s.locked      = False
    s.fill_count  = 0
    s.match_count = 0
    s.err_streak  = 0

  # Bit error rate across checked bits while locked

  @property
  def ber( s ):
    if s.total_bits_checked == 0:
      return 0.0
    return s.error_count / s.total_bits_checked

  # Normalize received word to MSB-first un-inverted domain and compute
  # the next candidate state for LOCK acquisition.

  def _next_lock_state( s, word ):
    w_uninv = ~word if s.invert else word
    if s.msb_first or ( s.data_nbits == 1 ):
      w_chron = int( w_uninv )
    else:
      w_chron = 0
      raw     = int( w_uninv )
      for i in range( s.data_nbits ):
        if ( raw >> i ) & 1:
          w_chron |= 1 << ( s.data_nbits - 1 - i )

    mask_m = ( 1 << s.state_nbits ) - 1
    if s.data_nbits >= s.state_nbits:
      return s.StateT( w_chron & mask_m )
    shifted = ( int( s.state ) << s.data_nbits ) | w_chron
    return s.StateT( shifted & mask_m )

  # Check one incoming PRBS word; returns ( locked_after, error_vec )

  def check( s, word_in ):
    word                   = s.DataT( word_in )
    expected_state, exp_w  = s.lfsr.step( s.state )
    mismatch_vec           = word ^ exp_w
    matched                = ( mismatch_vec == 0 )
    state_lock_next        = s._next_lock_state( word )

    if not s.locked:
      filled      = ( s.fill_count >= s.seed_cycles )
      nonzero     = ( s.state != 0 ) and ( state_lock_next != 0 )
      valid_match = matched and filled and nonzero

      if not filled:
        s.fill_count += 1
        s.match_count = 0
      elif valid_match:
        if s.match_count + 1 >= s.lock_cycles:
          s.locked      = True
          s.match_count = 0
          s.fill_count  = 0
        else:
          s.match_count += 1
      else:
        s.match_count = 0

      s.state = state_lock_next
      return ( s.locked, s.DataT( 0 ) )

    # Locked (ERROR_COUNT) mode

    s.total_bits_checked += s.data_nbits
    if matched:
      s.err_streak = 0
      s.state      = expected_state
      return ( True, s.DataT( 0 ) )

    bit_errs = bin( int( mismatch_vec ) ).count( '1' )
    if bit_errs > ( s.err_cnt_max - s.error_count ):
      s.error_count    = s.err_cnt_max
      s.error_overflow = True
    else:
      s.error_count += bit_errs

    if s.err_streak + 1 >= s.unlock_threshold:
      s.locked      = False
      s.err_streak  = 0
      s.fill_count  = 0
      s.match_count = 0
      s.state       = state_lock_next
    else:
      s.err_streak += 1
      s.state       = expected_state

    return ( s.locked, mismatch_vec )
