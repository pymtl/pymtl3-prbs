"""
==========================================================================
cli.py
==========================================================================
Command-line interface for pymtl3-prbs: inspect standard PRBS presets,
print unrolled LFSR XOR equations, and translate parameterized PRBS RTL
modules to SystemVerilog.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import argparse
import sys

from pymtl3.passes.backends.verilog import VerilogTranslationPass

from .prbs import (
  PatternGenerator,
  PatternGeneratorStreamRTL,
  PatternVerifier,
  PatternVerifierStreamRTL,
)
from .utils import (
  PRBS_PRESETS,
  format_equations,
  gen_lfsr_bitmaps,
  resolve_poly,
)

#-------------------------------------------------------------------------
# Subcommand handlers
#-------------------------------------------------------------------------

def _cmd_presets( _args ):
  print( f'{"Preset":<8} {"Polynomial":<18} {"Degree":>6} {"Invert":>8}' )
  print( '-' * 44 )
  for spec in PRBS_PRESETS.values():
    inv = 'True' if spec.invert else 'False'
    print( f'{spec.name:<8} {spec.poly_str:<18} {spec.degree:>6} {inv:>8}' )
  return 0

def _cmd_equations( args ):
  poly_str, invert = resolve_poly( args.poly, invert=args.invert )
  msb_first        = not args.lsb_first
  m, st_bmap, out_bmap = gen_lfsr_bitmaps(
    args.width, poly_str, msb_first=msb_first
  )
  print( f'# Polynomial : {poly_str} (M={m}, W={args.width}, '
         f'invert={invert}, msb_first={msb_first})' )
  print( '# Next-state equations:' )
  for line in format_equations( st_bmap, lhs_prefix='s_next', rhs_prefix='s' ):
    print( line )
  print( '# Output equations:' )
  for line in format_equations( out_bmap, lhs_prefix='out', rhs_prefix='s' ):
    print( f'{line}  # inverted' if invert else line )
  return 0

def _cmd_translate( args ):
  msb_first = not args.lsb_first
  mod       = args.module

  if mod == 'pg':
    dut = PatternGenerator(
      args.width,
      poly_str  = args.poly,
      invert    = args.invert,
      msb_first = msb_first,
      reg_out   = args.reg_out,
    )
  elif mod == 'pv':
    dut = PatternVerifier(
      args.width,
      poly_str         = args.poly,
      lock_cycles      = args.lock_cycles,
      unlock_threshold = args.unlock_threshold,
      err_cnt_nbits    = args.err_cnt_nbits,
      invert           = args.invert,
      msb_first        = msb_first,
    )
  elif mod == 'pg-stream':
    dut = PatternGeneratorStreamRTL(
      args.width,
      poly_str  = args.poly,
      invert    = args.invert,
      msb_first = msb_first,
    )
  elif mod == 'pv-stream':
    dut = PatternVerifierStreamRTL(
      args.width,
      poly_str         = args.poly,
      lock_cycles      = args.lock_cycles,
      unlock_threshold = args.unlock_threshold,
      err_cnt_nbits    = args.err_cnt_nbits,
      invert           = args.invert,
      msb_first        = msb_first,
    )
  else:
    raise ValueError( f'Unknown module {mod!r}' )

  dut.elaborate()
  dut.set_metadata( VerilogTranslationPass.enable, True )
  if args.output:
    dut.set_metadata(
      VerilogTranslationPass.explicit_file_name, args.output
    )
  dut.apply( VerilogTranslationPass() )
  return 0

#-------------------------------------------------------------------------
# Parser and entrypoint
#-------------------------------------------------------------------------

def build_parser():
  parser = argparse.ArgumentParser(
    prog        = 'pymtl3-prbs',
    description = 'PyMTL3 PRBS/LFSR generator and verifier IP utility.',
  )
  sub = parser.add_subparsers( dest='command', required=True )

  p_presets = sub.add_parser( 'presets', help='List standard PRBS presets' )
  p_presets.set_defaults( func=_cmd_presets )

  p_eq = sub.add_parser(
    'equations', help='Print unrolled LFSR next-state and output equations'
  )
  p_eq.add_argument( '--poly', default='PRBS7',
                     help='PRBS preset (e.g. PRBS31) or polynomial string' )
  p_eq.add_argument( '--width', type=int, default=8,
                     help='Parallel datapath width W (default: 8)' )
  p_eq.add_argument( '--invert', action='store_true', default=None,
                     help='Force output polarity inversion' )
  p_eq.add_argument( '--no-invert', dest='invert', action='store_false',
                     help='Force non-inverted output polarity' )
  p_eq.add_argument( '--lsb-first', action='store_true',
                     help='Emit LSB-first parallel bit ordering' )
  p_eq.set_defaults( func=_cmd_equations )

  p_tr = sub.add_parser(
    'translate', help='Translate a PRBS RTL module to SystemVerilog'
  )
  p_tr.add_argument(
    '--module', choices=[ 'pg', 'pv', 'pg-stream', 'pv-stream' ],
    default='pg', help='Module to translate (default: pg)',
  )
  p_tr.add_argument( '--poly', default='PRBS7',
                     help='PRBS preset (e.g. PRBS31) or polynomial string' )
  p_tr.add_argument( '--width', type=int, default=8,
                     help='Parallel datapath width W (default: 8)' )
  p_tr.add_argument( '--invert', action='store_true', default=None,
                     help='Force output polarity inversion' )
  p_tr.add_argument( '--no-invert', dest='invert', action='store_false',
                     help='Force non-inverted output polarity' )
  p_tr.add_argument( '--lsb-first', action='store_true',
                     help='Use LSB-first parallel bit ordering' )
  p_tr.add_argument( '--reg-out', action='store_true',
                     help='Enable registered output on PatternGenerator' )
  p_tr.add_argument( '--lock-cycles', type=int, default=31,
                     help='PatternVerifier lock_cycles (default: 31)' )
  p_tr.add_argument( '--unlock-threshold', type=int, default=4,
                     help='PatternVerifier unlock_threshold (default: 4)' )
  p_tr.add_argument( '--err-cnt-nbits', type=int, default=32,
                     help='PatternVerifier error_count width (default: 32)' )
  p_tr.add_argument( '-o', '--output', default=None,
                     help='Explicit output SystemVerilog file base name' )
  p_tr.set_defaults( func=_cmd_translate )

  return parser

def main( argv=None ):
  parser = build_parser()
  args   = parser.parse_args( argv )
  return args.func( args )

if __name__ == '__main__':
  sys.exit( main() )
