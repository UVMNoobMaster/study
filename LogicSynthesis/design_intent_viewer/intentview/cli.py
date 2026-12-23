"""intentview: the command that starts the viewers of the Design Intent Viewer.

  intentview upf [arguments ...]   UPF Power Viewer   (the same as the upfview command)
  intentview sdc [arguments ...]   SDC Viewer         (the same as the sdcview command)
  intentview wave WAVE [...]       open a waveform as the viewers do (Cadence SHM / VWDB: converter, cached VCD)
"""

import sys

from . import __version__, ensure_utf8_stdio, old_install_note, package_dir

TOOLS = (
  ('upf', 'upfview', 'UPF Power Viewer',
   'power intent (IEEE 1801 UPF): power on / off, isolation / level shifter / retention cells,\n'
   '                 which UPF statements are in effect'),
  ('sdc', 'sdcview', 'SDC Viewer',
   'timing constraints (SDC): clocks, I/O delays, exceptions and their precedence,\n'
   '                 which SDC statements are in effect'),
)


def usage():
  lines = ['usage: intentview {upf,sdc,wave} [arguments ...]',
           '',
           'Design Intent Viewer %s - viewers for design-intent files with the RTL and the simulation waveforms'
           % __version__,
           '(VCD / FST / GHW, Cadence SHM / VWDB through simvisdbutil / vwdb2vcd)',
           '',
           'viewers:']
  for key, cmd, title, text in TOOLS:
    lines.append('  %-4s  %s (the same as the %s command)' % (key, title, cmd))
    lines.append('                 %s' % text)
  lines += ['',
            'waveform:',
            '  wave  open a waveform as the viewers do: format, signals, and for Cadence SHM / VWDB the converter',
            '        and the cached VCD (intentview wave --help)',
            '',
            'examples:',
            '  intentview upf gui -c upfview_lp_demo.json     (UPF sample: examples/lp_demo)',
            '  intentview sdc check -c sdcview.json           (SDC sample: examples/sdc_demo)',
            '  intentview wave sim/waves.shm                  (Cadence SHM: converted with simvisdbutil)',
            '  intentview upf --help',
            '  intentview sdc --help']
  return '\n'.join(lines)


def main( argv=None ):
  ensure_utf8_stdio()
  argv = list(sys.argv[1:] if argv is None else argv)
  if( not argv or argv[0] in ('-h', '--help', 'help') ):
    print(usage())
    return 0
  if( argv[0] in ('-V', '--version') ):
    print('intentview %s (upfview, sdcview)' % __version__)
    print('  場所: %s' % package_dir())
    note = old_install_note()
    if( note ):
      print(note)
    return 0
  tool, rest = argv[0], argv[1:]
  if( tool in ('upf', 'upfview') ):
    from .upf.cli import main as upf_main
    return upf_main(rest)
  if( tool in ('sdc', 'sdcview') ):
    from .sdc.cli import main as sdc_main
    return sdc_main(rest)
  if( tool=='wave' ):
    from .wave.cli import main as wave_main
    return wave_main(rest)
  print('intentview: unknown command %r - choose upf, sdc or wave (intentview --help)' % tool, file=sys.stderr)
  return 2
