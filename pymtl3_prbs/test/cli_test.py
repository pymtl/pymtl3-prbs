"""
==========================================================================
cli_test.py
==========================================================================
Unit tests for the pymtl3-prbs command-line interface.

Author : Yanghui Ou
  Date : Dec 19, 2026
"""

import pytest

from ..cli import main

#-------------------------------------------------------------------------
# test_cli_presets
#-------------------------------------------------------------------------

def test_cli_presets( capsys ):
  rc  = main( [ 'presets' ] )
  out = capsys.readouterr().out
  assert rc == 0
  assert 'PRBS7'  in out
  assert 'PRBS31' in out
  assert 'x^31 + x^28 + 1' in out

#-------------------------------------------------------------------------
# test_cli_equations
#-------------------------------------------------------------------------

def test_cli_equations( capsys ):
  rc  = main( [ 'equations', '--poly', 'PRBS7', '--width', '8' ] )
  out = capsys.readouterr().out
  assert rc == 0
  assert 's_next[0]' in out
  assert 'out[7]'    in out

#-------------------------------------------------------------------------
# test_cli_translate
#-------------------------------------------------------------------------

@pytest.mark.parametrize( 'module', [ 'pg', 'pv', 'pg-stream', 'pv-stream' ] )
def test_cli_translate( module, tmp_path, monkeypatch ):
  monkeypatch.chdir( tmp_path )
  out_name = f'prbs_{module.replace( "-", "_" )}'
  rc = main( [
    'translate',
    '--module', module,
    '--poly',   'PRBS15',
    '--width',  '8',
    '-o',       out_name,
  ] )
  assert rc == 0
  v_files = list( tmp_path.glob( '*.v' ) )
  assert len( v_files ) == 1
  content = v_files[0].read_text()
  assert 'module ' in content
