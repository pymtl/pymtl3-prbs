"""
==========================================================================
__init__.py
==========================================================================
Public API exports for the pymtl3_prbs package.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

from ._version import __version__
from .lfsr import LfsrComb, LfsrFL, LfsrGeneric
from .prbs import (
  PatternGenerator,
  PatternGeneratorFL,
  PatternGeneratorStreamRTL,
  PatternVerifier,
  PatternVerifierFL,
  PatternVerifierStreamRTL,
)
from .utils import (
  PRBS_PRESETS,
  PrbsSpec,
  format_equations,
  gen_bitmap_ahd,
  gen_bitmap_std,
  gen_lfsr_bitmaps,
  get_prbs_spec,
  parse_poly,
  print_equation,
  resolve_poly,
)

__all__ = [
  '__version__',
  'PRBS_PRESETS',
  'PrbsSpec',
  'format_equations',
  'gen_bitmap_ahd',
  'gen_bitmap_std',
  'gen_lfsr_bitmaps',
  'get_prbs_spec',
  'parse_poly',
  'print_equation',
  'resolve_poly',
  'LfsrComb',
  'LfsrFL',
  'LfsrGeneric',
  'PatternGenerator',
  'PatternGeneratorFL',
  'PatternGeneratorStreamRTL',
  'PatternVerifier',
  'PatternVerifierFL',
  'PatternVerifierStreamRTL',
]
