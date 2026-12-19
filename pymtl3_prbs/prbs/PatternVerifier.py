"""
==========================================================================
PatternVerifier.py
==========================================================================
RTL implementation for a self-synchronizing parallel PRBS verifier.

Features:
- Decoupled LFSR state width M (polynomial degree) and data width W
  (supports arbitrary W >= 1, including multi-cycle shift-in lock when
  W < M and single-cycle load when W >= M).
- Standard ITU-T O.150 / IEEE 802.3 presets, polarity inversion, and
  configurable bit ordering via LfsrComb.
- Lockup-state (all-zeros / inverted all-ones) rejection during lock
  acquisition so a dead line cannot falsely lock.
- Configurable unlock hysteresis (unlock_threshold): stays locked across
  isolated bit errors while counting every bit error accurately.
- Bit-error counting via popcount( in_r ^ expected ), with parameterized
  saturating error_count, sticky error_overflow, per-cycle error /
  error_vec outputs, clear, hold (bubble/stall), and force_relock.

Author : Yanghui Ou
  Date : Aug 24, 2022; Dec 19, 2026
"""

from pymtl3 import *

from ..lfsr import LfsrComb
from ..utils import get_prbs_spec, resolve_poly

#-------------------------------------------------------------------------
# PatternVerifier
#-------------------------------------------------------------------------

class PatternVerifier( Component ):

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

    # Checks

    assert lock_cycles      >= 1, 'lock_cycles must be >= 1'
    assert unlock_threshold >= 1, 'unlock_threshold must be >= 1'
    pop_nbits = clog2( data_nbits + 1 )
    assert err_cnt_nbits >= pop_nbits, (
      f'err_cnt_nbits ({err_cnt_nbits}) must be >= {pop_nbits}'
    )

    # Local parameters

    s.poly_str, s.invert = resolve_poly( poly_str, invert=invert )
    s.msb_first          = bool( msb_first )
    s.data_nbits         = data_nbits
    s.lock_cycles        = lock_cycles
    s.unlock_threshold   = unlock_threshold
    s.err_cnt_nbits      = err_cnt_nbits

    # Components

    s.lfsr = LfsrComb(
      data_nbits,
      poly_str  = s.poly_str,
      invert    = s.invert,
      msb_first = s.msb_first,
    )

    st_nbits      = s.lfsr.state_nbits
    s.state_nbits = st_nbits
    s.StateT      = s.lfsr.StateT
    s.DataT       = s.lfsr.DataT
    s.ErrCntT     = mk_bits( err_cnt_nbits )
    s.PopCntT     = mk_bits( pop_nbits     )

    match_nbits   = max( clog2( lock_cycles      ), 1 )
    streak_nbits  = max( clog2( unlock_threshold ), 1 )
    seed_cycles   = ( st_nbits + data_nbits - 1 ) // data_nbits
    fill_nbits    = clog2( seed_cycles + 1 )
    s.MatchCountT = mk_bits( match_nbits  )
    s.ErrStreakT  = mk_bits( streak_nbits )
    s.FillCountT  = mk_bits( fill_nbits   )

    s.LOCK_LAST   = s.MatchCountT( lock_cycles      - 1 )
    s.UNLOCK_LAST = s.ErrStreakT ( unlock_threshold - 1 )
    s.SEED_CYCLES = s.FillCountT ( seed_cycles          )
    s.ERR_CNT_MAX = s.ErrCntT( ( 1 << err_cnt_nbits ) - 1 )
    s.IN_RST      = (
      s.DataT( ( 1 << data_nbits ) - 1 ) if s.invert else s.DataT(0)
    )

    s.STATE_IDLE        = b2(0)
    s.STATE_LOCK        = b2(1)
    s.STATE_ERROR_COUNT = b2(2)

    # Interface

    s.in_            = InPort ( s.DataT   )  # Incoming PRBS word
    s.en             = InPort ()             # Master enable (0 -> IDLE)
    s.hold           = InPort ()             # Freeze state on idle cycle
    s.clear          = InPort ()             # Clear error_count/overflow
    s.force_relock   = InPort ()             # Force re-synchronization

    s.locked         = OutPort()             # High when locked
    s.error          = OutPort()             # Error pulse (locked cycle)
    s.error_vec      = OutPort( s.DataT   )  # Bitwise mismatch mask
    s.error_count    = OutPort( s.ErrCntT )  # Saturating bit-error count
    s.error_overflow = OutPort()             # Sticky saturation flag

    # Internal registers and wires

    s.in_r            = Wire( s.DataT       )
    s.in_uninv        = Wire( s.DataT       )
    s.in_chron        = Wire( s.DataT       )
    s.lfsr_state_r    = Wire( s.StateT      )
    s.state_lock_next = Wire( s.StateT      )

    s.fsm_r           = Wire( 2 )
    s.fsm_next        = Wire( 2 )
    s.fill_count_r    = Wire( s.FillCountT  )
    s.match_count_r   = Wire( s.MatchCountT )
    s.err_streak_r    = Wire( s.ErrStreakT  )

    s.mismatch_vec    = Wire( s.DataT   )
    s.matched         = Wire()
    s.state_filled    = Wire()
    s.nonzero_state   = Wire()
    s.valid_match     = Wire()
    s.active          = Wire()
    s.count_en        = Wire()

    s.bit_err_cnt     = Wire( s.PopCntT )
    s.bit_err_ext     = Wire( s.ErrCntT )
    s.headroom        = Wire( s.ErrCntT )
    s.will_overflow   = Wire()

    # Input pipeline register (frozen during hold)

    @update_ff
    def up_in_r():
      if   s.reset:  s.in_r <<= s.IN_RST
      elif ~s.hold:  s.in_r <<= s.in_
      else:          s.in_r <<= s.in_r

    # Convert received word to internal un-inverted XOR domain

    if s.invert:
      @update
      def up_in_uninv_inv():
        s.in_uninv @= ~s.in_r
    else:
      s.in_uninv //= s.in_r

    # Normalize bit order to MSB-first (bit 0 = newest received bit)

    if s.msb_first or ( data_nbits == 1 ):
      s.in_chron //= s.in_uninv
    else:
      for i in range( data_nbits ):
        s.in_chron[i] //= s.in_uninv[ data_nbits - 1 - i ]

    # Construct next LFSR state during LOCK acquisition:
    # - W >= M: newest M bits of in_chron seed the full state in 1 cycle
    # - W <  M: shift in_chron into the low W bits of lfsr_state_r

    if data_nbits == st_nbits:
      s.state_lock_next //= s.in_chron
    elif data_nbits > st_nbits:
      s.state_lock_next //= s.in_chron[0:st_nbits]
    elif data_nbits == 1:
      s.state_lock_next[0]          //= s.in_chron
      s.state_lock_next[1:st_nbits] //= s.lfsr_state_r[0:st_nbits-1]
    else:
      s.state_lock_next[0:data_nbits]        //= s.in_chron
      s.state_lock_next[data_nbits:st_nbits] //= (
        s.lfsr_state_r[0:st_nbits-data_nbits]
      )

    # Connect LFSR step engine

    s.lfsr.state_in //= s.lfsr_state_r

    # Comparison, lockup-state guard, and active qualifiers

    @update
    def up_compare():
      s.mismatch_vec  @= s.in_r ^ s.lfsr.out
      s.matched       @= ( s.mismatch_vec == 0 )
      s.state_filled  @= ( s.fill_count_r == s.SEED_CYCLES )
      s.nonzero_state @= ( s.lfsr_state_r != 0 ) & ( s.state_lock_next != 0 )
      s.valid_match   @= s.matched & s.state_filled & s.nonzero_state
      s.active        @= s.en & ( ~s.hold ) & ( ~s.force_relock )
      s.count_en      @= (
        s.active & ( s.fsm_r == s.STATE_ERROR_COUNT ) & ( ~s.matched )
      )
      s.locked        @= ( s.fsm_r == s.STATE_ERROR_COUNT )
      s.error         @= s.count_en
      if s.count_en:
        s.error_vec @= s.mismatch_vec
      else:
        s.error_vec @= 0

    # Combinational bit-error popcount

    if data_nbits == 1:
      s.bit_err_cnt //= s.mismatch_vec
    else:
      @update
      def up_popcount():
        cnt = s.PopCntT(0)
        for i in range( data_nbits ):
          cnt = cnt + zext( s.mismatch_vec[i], pop_nbits )
        s.bit_err_cnt @= cnt

    if err_cnt_nbits == pop_nbits:
      s.bit_err_ext //= s.bit_err_cnt
    else:
      @update
      def up_bit_err_ext():
        s.bit_err_ext @= zext( s.bit_err_cnt, err_cnt_nbits )

    @update
    def up_overflow_check():
      s.headroom      @= s.ERR_CNT_MAX - s.error_count
      s.will_overflow @= s.bit_err_ext > s.headroom

    # FSM next-state logic with unlock hysteresis

    @update
    def up_fsm_next():
      s.fsm_next @= s.fsm_r
      if ~s.en:
        s.fsm_next @= s.STATE_IDLE
      elif s.hold:
        s.fsm_next @= s.fsm_r
      elif s.force_relock:
        s.fsm_next @= s.STATE_LOCK
      elif s.fsm_r == s.STATE_IDLE:
        s.fsm_next @= s.STATE_LOCK
      elif s.fsm_r == s.STATE_LOCK:
        if ( s.match_count_r == s.LOCK_LAST ) & s.valid_match:
          s.fsm_next @= s.STATE_ERROR_COUNT
        else:
          s.fsm_next @= s.STATE_LOCK
      elif s.fsm_r == s.STATE_ERROR_COUNT:
        if ( ~s.matched ) & ( s.err_streak_r == s.UNLOCK_LAST ):
          s.fsm_next @= s.STATE_LOCK
        else:
          s.fsm_next @= s.STATE_ERROR_COUNT
      else:
        s.fsm_next @= s.STATE_IDLE

    # FSM state register

    @update_ff
    def up_fsm_r():
      if s.reset:
        s.fsm_r <<= s.STATE_IDLE
      else:
        s.fsm_r <<= s.fsm_next

    # LFSR state register:
    # - Free-runs via lfsr.state_next while staying in STATE_ERROR_COUNT
    #   so isolated bit errors do not corrupt the local reference LFSR.
    # - Seeds/shifts from state_lock_next during IDLE/LOCK or relock.

    @update_ff
    def up_lfsr_state_r():
      if s.reset:
        s.lfsr_state_r <<= 0
      elif ~s.en:
        s.lfsr_state_r <<= 0
      elif s.hold:
        s.lfsr_state_r <<= s.lfsr_state_r
      elif ( s.fsm_r == s.STATE_ERROR_COUNT ) & (
        s.fsm_next == s.STATE_ERROR_COUNT
      ):
        s.lfsr_state_r <<= s.lfsr.state_next
      else:
        s.lfsr_state_r <<= s.state_lock_next

    # State-fill counter: ensures at least ceil(M/W) words have been
    # shifted into lfsr_state_r during LOCK before allowing lock assertion

    @update_ff
    def up_fill_count_r():
      if s.reset:
        s.fill_count_r <<= 0
      elif ~s.en:
        s.fill_count_r <<= 0
      elif s.hold:
        s.fill_count_r <<= s.fill_count_r
      elif s.force_relock:
        s.fill_count_r <<= 0
      elif s.fsm_r == s.STATE_LOCK:
        if ~s.state_filled:
          s.fill_count_r <<= s.fill_count_r + 1
        else:
          s.fill_count_r <<= s.fill_count_r
      else:
        s.fill_count_r <<= 0

    # Lock acquisition consecutive-match counter

    @update_ff
    def up_match_count_r():
      if s.reset:
        s.match_count_r <<= 0
      elif ~s.en:
        s.match_count_r <<= 0
      elif s.hold:
        s.match_count_r <<= s.match_count_r
      elif s.force_relock:
        s.match_count_r <<= 0
      elif s.fsm_r == s.STATE_LOCK:
        if s.valid_match & ( s.match_count_r != s.LOCK_LAST ):
          s.match_count_r <<= s.match_count_r + 1
        else:
          s.match_count_r <<= 0
      else:
        s.match_count_r <<= 0

    # Loss-of-lock consecutive-error hysteresis counter

    @update_ff
    def up_err_streak_r():
      if s.reset:
        s.err_streak_r <<= 0
      elif ~s.en:
        s.err_streak_r <<= 0
      elif s.hold:
        s.err_streak_r <<= s.err_streak_r
      elif s.force_relock:
        s.err_streak_r <<= 0
      elif s.fsm_r == s.STATE_ERROR_COUNT:
        if s.matched:
          s.err_streak_r <<= 0
        elif s.err_streak_r == s.UNLOCK_LAST:
          s.err_streak_r <<= 0
        else:
          s.err_streak_r <<= s.err_streak_r + 1
      else:
        s.err_streak_r <<= 0

    # Saturating bit-error counter and sticky overflow flag

    @update_ff
    def up_error_count():
      if s.reset | s.clear:
        s.error_count    <<= 0
        s.error_overflow <<= 0
      elif s.count_en:
        if s.will_overflow:
          s.error_count    <<= s.ERR_CNT_MAX
          s.error_overflow <<= 1
        else:
          s.error_count    <<= s.error_count + s.bit_err_ext
          s.error_overflow <<= s.error_overflow
      else:
        s.error_count    <<= s.error_count
        s.error_overflow <<= s.error_overflow

  def line_trace( s ):
    st = (
      'I' if s.fsm_r == s.STATE_IDLE        else
      'L' if s.fsm_r == s.STATE_LOCK        else
      'E' if s.fsm_r == s.STATE_ERROR_COUNT else
      '?'
    )
    cnt = f'{s.match_count_r}:{s.err_streak_r}'
    return f'{s.in_}({st}[{cnt}]{s.in_r}={s.lfsr.out})'
