"""
==========================================================================
PatternStreamRTL_test.py
==========================================================================
Unit and composition tests for PatternGeneratorStreamRTL and
PatternVerifierStreamRTL under backpressure and bubble cycles, including
Verilog translation/import co-simulation.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import pytest

from pymtl3 import *
from pymtl3.stdlib.stream import NormalQueueRTL, SinkRTL, SourceRTL
from pymtl3.stdlib.test_utils import config_model_with_cmdline_opts, run_sim

from ..PatternGeneratorFL import PatternGeneratorFL
from ..PatternGeneratorStreamRTL import PatternGeneratorStreamRTL
from ..PatternVerifierStreamRTL import PatternVerifierStreamRTL

#-------------------------------------------------------------------------
# PgStreamTestHarness
#-------------------------------------------------------------------------

class PgStreamTestHarness( Component ):

  def construct( s, data_nbits, prbs, msgs, seed=97,
                 initial_delay=0, interval_delay=0 ):
    s.dut  = PatternGeneratorStreamRTL.from_prbs( data_nbits, prbs )
    s.sink = SinkRTL(
      s.dut.DataT,
      msgs,
      initial_delay  = initial_delay,
      interval_delay = interval_delay,
    )

    s.dut.seed         //= seed
    s.dut.en           //= 1
    s.dut.load         //= 0
    s.dut.insert_error //= 0
    s.dut.error_mask   //= 0
    s.dut.send         //= s.sink.recv

  def done( s ):
    return s.sink.done()

  def line_trace( s ):
    return f'{s.dut.line_trace()} -> {s.sink.line_trace()}'

#-------------------------------------------------------------------------
# PvStreamTestHarness
#-------------------------------------------------------------------------

class PvStreamTestHarness( Component ):

  def construct( s, data_nbits, prbs, msgs, lock_cycles=10,
                 unlock_threshold=4, initial_delay=0, interval_delay=0 ):
    s.dut = PatternVerifierStreamRTL.from_prbs(
      data_nbits,
      prbs             = prbs,
      lock_cycles      = lock_cycles,
      unlock_threshold = unlock_threshold,
    )
    s.src = SourceRTL(
      s.dut.DataT,
      msgs,
      initial_delay  = initial_delay,
      interval_delay = interval_delay,
    )

    s.dut.en           //= 1
    s.dut.clear        //= 0
    s.dut.force_relock //= 0
    s.src.send         //= s.dut.recv

  def done( s ):
    return s.src.done()

  def line_trace( s ):
    return f'{s.src.line_trace()} -> {s.dut.line_trace()}'

#-------------------------------------------------------------------------
# PgQueuePvStreamHarness
#-------------------------------------------------------------------------

class PgQueuePvStreamHarness( Component ):

  def construct( s, data_nbits, prbs='PRBS15', lock_cycles=12,
                 unlock_threshold=4 ):
    s.pg = PatternGeneratorStreamRTL.from_prbs( data_nbits, prbs )
    s.q  = NormalQueueRTL( s.pg.DataT, num_entries=2 )
    s.pv = PatternVerifierStreamRTL.from_prbs(
      data_nbits,
      prbs             = prbs,
      lock_cycles      = lock_cycles,
      unlock_threshold = unlock_threshold,
    )

    s.seed            = InPort ( s.pg.StateT )
    s.pg_en           = InPort ()
    s.pg_insert_error = InPort ()
    s.pv_en           = InPort ()
    s.pv_locked       = OutPort()
    s.pv_error_count  = OutPort( 32 )

    s.pg.seed         //= s.seed
    s.pg.en           //= s.pg_en
    s.pg.load         //= 0
    s.pg.insert_error //= s.pg_insert_error
    s.pg.error_mask   //= 0

    s.pg.send         //= s.q.recv
    s.q.send          //= s.pv.recv

    s.pv.en           //= s.pv_en
    s.pv.clear        //= 0
    s.pv.force_relock //= 0
    s.pv_locked       //= s.pv.locked
    s.pv_error_count  //= s.pv.error_count

  def line_trace( s ):
    return f'{s.pg.line_trace()}->{s.q.line_trace()}->{s.pv.line_trace()}'

#-------------------------------------------------------------------------
# test_pg_stream_backpressure
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,init_d,intv_d', [
  ( 'PRBS7',  8,  0, 0 ),
  ( 'PRBS7',  8,  3, 2 ),
  ( 'PRBS31', 16, 2, 3 ),
])
def test_pg_stream_backpressure( prbs, data_nbits, init_d, intv_d,
                                 cmdline_opts ):
  ref  = PatternGeneratorFL.from_prbs( data_nbits, prbs, seed=97 )
  msgs = ref.generate( 40 )
  th   = PgStreamTestHarness(
    data_nbits, prbs, msgs, seed=97,
    initial_delay=init_d, interval_delay=intv_d,
  )
  run_sim( th, cmdline_opts, duts=['dut'] )

#-------------------------------------------------------------------------
# test_pv_stream_bubbles_and_errors
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits,init_d,intv_d', [
  ( 'PRBS7',  8,  0, 0 ),
  ( 'PRBS7',  8,  2, 3 ),
  ( 'PRBS31', 16, 1, 2 ),
])
def test_pv_stream_bubbles_and_errors( prbs, data_nbits, init_d, intv_d,
                                       cmdline_opts ):
  ref  = PatternGeneratorFL.from_prbs( data_nbits, prbs, seed=97 )
  msgs = ref.generate( 50 )
  # Inject two isolated bit errors after lock (1 + 2 = 3 bit errors)
  T = mk_bits( data_nbits )
  msgs[30] = msgs[30] ^ T( 0b00000001 )
  msgs[38] = msgs[38] ^ T( 0b00000101 )

  th = PvStreamTestHarness(
    data_nbits, prbs, msgs, lock_cycles=10, unlock_threshold=4,
    initial_delay=init_d, interval_delay=intv_d,
  )
  run_sim( th, cmdline_opts, duts=['dut'] )

  assert th.dut.locked      == 1
  assert th.dut.error_count == 3

#-------------------------------------------------------------------------
# test_pg_queue_pv_stream_composition
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'prbs,data_nbits', [
  ( 'PRBS15', 8  ),
  ( 'PRBS31', 16 ),
])
def test_pg_queue_pv_stream_composition( prbs, data_nbits, cmdline_opts ):
  th = PgQueuePvStreamHarness( data_nbits, prbs, lock_cycles=12 )
  th = config_model_with_cmdline_opts(
    th, cmdline_opts, duts=['pg', 'pv']
  )
  th.apply( DefaultPassGroup( linetrace=True ) )

  th.seed            @= 97
  th.pg_en           @= 1
  th.pg_insert_error @= 0
  th.pv_en           @= 1
  th.sim_reset()

  # Run with periodic upstream bubbles (pg_en=0) and downstream stalls
  for cyc in range( 80 ):
    th.pg_en @= 0 if ( cyc % 5 == 0 ) else 1
    th.sim_tick()

  assert th.pv_locked      == 1
  assert th.pv_error_count == 0

  # Inject 2 isolated single-bit errors while interleaving bubbles
  th.pg_en @= 1
  for _ in range( 2 ):
    th.pg_insert_error @= 1
    th.sim_tick()
    th.pg_insert_error @= 0
    th.pg_en           @= 0
    th.sim_tick()
    th.pg_en           @= 1
    for _ in range( 4 ):
      th.sim_tick()

  assert th.pv_locked      == 1
  assert th.pv_error_count == 2
