"""intentview wave: open a waveform the way the viewers do and show what was read.

For a Cadence database (SHM / VWDB) it shows which converter was used and where the converted VCD is, and can
write that VCD elsewhere (--vcd), e.g. to look at it with GTKWave / Surfer or to keep it next to the results."""

import argparse
import os
import shutil
import sys

from .. import __version__, ensure_utf8_stdio
from . import cadence, format_time, open_wave


def build_parser():
  p = argparse.ArgumentParser(
    prog='intentview wave',
    description='Open a waveform (VCD / FST / GHW, Cadence SHM / VWDB) as the viewers do and show what was read. '
                'Cadence databases are converted to VCD with simvisdbutil (SHM) / vwdb2vcd (VWDB) of the Cadence '
                'installation; the VCD is cached and used again while the database does not change.')
  p.add_argument('wave', help='waveform: .vcd / .fst / .ghw, a .shm folder (or its .trn / .dsn), a .vwdb folder')
  p.add_argument('--vcd', metavar='OUT', help='write the VCD converted from a Cadence database to OUT')
  p.add_argument('--wave-convert', action='append', default=None, metavar='KEY=VALUE',
                 help='Cadence conversion setting: simvisdbutil=PATH, vwdb2vcd=PATH, "vwdb2vcd_args={db} -o {vcd}", '
                      'signals=NAME,NAME (SHM: only these, full names with "."), cache_dir=DIR, timeout=SECONDS')
  p.add_argument('--no-cache', action='store_true', help='convert again even if a converted VCD is in the cache')
  p.add_argument('--list', action='store_true', help='print the names of all signals')
  p.add_argument('--wave-reader', choices=['auto', 'wellen', 'python'], default='auto', help='reader of the VCD')
  p.add_argument('--version', action='version', version='intentview %s' % __version__)
  return p


def main( argv=None ):
  ensure_utf8_stdio()
  a = build_parser().parse_args(argv)
  opts = cadence.settings(a.wave_convert)
  bad = cadence.check_settings(opts)
  if( bad ):
    print('intentview wave: unknown --wave-convert key(s): %s (use %s)' % (', '.join(bad), ', '.join(cadence.SETTING_KEYS)),
          file=sys.stderr)
    return 2
  if( a.no_cache ):
    opts['_no_cache'] = True

  def say( msg ):
    print('[intentview] %s' % msg, file=sys.stderr)

  try:
    w = open_wave(a.wave, a.wave_reader, say, opts)
  except Exception as exc:
    print('intentview wave: %s' % exc, file=sys.stderr)
    return 1
  conv = w.converted
  print('waveform    : %s' % a.wave)
  print('format      : %s%s' % (w.format, ' (Cadence)' if conv is not None else ''))
  print('reader      : %s' % w.reader)
  if( conv is not None ):
    print('converter   : %s' % conv.tool)
    print('command     : %s' % conv.command)
    print('VCD (cache) : %s (%s)' % (conv.vcd, 'converted before' if conv.cached else 'converted now'))
  print('signals     : %d in %d scopes, end %s' % (len(w.vars), len(w.scopes), format_time(w.end_time, w.fs_per_tick)))
  tops = sorted(s for s in w.scopes if '.' not in s)
  print('top scopes  : %s' % (', '.join(tops) or '-'))
  for msg in w.warnings:
    print('warning     : %s' % msg)
  if( a.list ):
    for name in sorted(w.vars):
      print(name)
  if( a.vcd ):
    if( conv is None ):
      print('intentview wave: --vcd is for Cadence databases (SHM / VWDB); %s is already %s' % (a.wave, w.format),
            file=sys.stderr)
      return 2
    out = os.path.abspath(a.vcd)
    shutil.copyfile(conv.vcd, out)
    print('written     : %s' % out)
  return 0
