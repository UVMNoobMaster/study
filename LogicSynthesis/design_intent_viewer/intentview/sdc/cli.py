"""Command line interface of the SDC viewer.

  sdcview gui     [options]                    interactive viewer (PySide6)
  sdcview check   [options] [--fail-on ...]    findings (static + waveform); non-zero exit for CI
  sdcview sdc     [options] [--only ...]       which SDC statements are in effect
  sdcview clocks  [options]                    clocks and clock-to-clock relationships
  sdcview paths   [options] [--status ...]     RTL timing paths and the constraint that decides each
  sdcview ports   [options]                    input / output delays per port
  sdcview pins    [options] [--format md|csv]  pin table with the SDC clock and constraints of every pin
  sdcview report  [options] -o r.html          interactive HTML report (+ --drawio / --svg-dir)
  sdcview info    [options]                    summary
  sdcview init    [options] -o session.json    write a session file

Inputs: SDC files (positional or --sdc, read in order like read_sdc a b c), the
RTL (-f file list / --rtl, --top) and optionally a waveform (--wave) to compare
clock periods, case analysis values and input arrival times with the SDC.
"""

import argparse
import json
import os
import sys

from .. import __version__, ensure_utf8_stdio, print_old_install_note
from ..report.sdc_text import (check_text, clocks_text, path_rows, paths_markdown, paths_text, ports_text,
                               session_json)
from ..report.upf_effect import effect_json, effect_markdown, effect_text, parse_only, write_text
from ..session import display_path
from ..upf.cli import depth_arg
from ..wave import cadence
from .session import SdcConfig, SdcSession


def _kv( items ):
  out = {}
  for it in items or []:
    k, _, v = it.partition('=')
    out[k] = v
  return out


def add_common( p ):
  g = p.add_argument_group('inputs')
  g.add_argument('sdc_files', nargs='*', help='SDC files (read in this order)')
  g.add_argument('-c', '--config', help='session file (JSON); command line options override it')
  g.add_argument('--sdc', action='append', default=None, help='SDC file, repeatable (same as positional)')
  g.add_argument('--rtl', nargs='*', default=None, help='Verilog / SystemVerilog files')
  g.add_argument('-f', '--filelist', action='append', default=None, help='simulator file list (.f), repeatable')
  g.add_argument('--top', help='RTL top module = SDC current_design (default: auto)')
  g.add_argument('-D', '--define', action='append', default=None, help='RTL macro NAME[=VALUE]')
  g.add_argument('-I', '--incdir', action='append', default=None, help='RTL include directory')
  g.add_argument('--wave', help='waveform dump (VCD / FST / GHW, or Cadence SHM: .shm folder / .trn, VWDB: .vwdb folder) to compare with the SDC')
  g.add_argument('--wave-convert', action='append', default=None, metavar='KEY=VALUE',
                 help='Cadence SHM / VWDB to VCD: simvisdbutil=PATH, vwdb2vcd=PATH, '
                      '"vwdb2vcd_args={db} -o {vcd}", signals=NAME,NAME (SHM only these), cache_dir=DIR, '
                      'timeout=SECONDS (see intentview wave --help)')
  g.add_argument('--wave-scope', help='waveform scope of the design top (default: auto detect)')
  g.add_argument('--map', action='append', default=None, metavar='SDC_NAME=WAVE_VAR',
                 help='map a port / pin / net to a waveform variable')
  g.add_argument('--sdc-var', action='append', default=None, metavar='NAME=VALUE',
                 help='Tcl variable set before the SDC is read (e.g. SDC_MODE=scan)')
  g.add_argument('--sdc-search', action='append', default=None, help='extra search directory for source')
  g.add_argument('--sdc-backend', choices=['auto', 'tkinter', 'tclsh', 'mini'], help='Tcl engine')
  g.add_argument('--rtl-backend', choices=['auto', 'slang', 'builtin'], help='RTL front end')
  g.add_argument('--wave-reader', choices=['auto', 'wellen', 'python'], help='waveform reader')
  g.add_argument('--no-bundle', action='store_true', help='do not bundle AXI/AHB/APB ports into one line')
  g.add_argument('--quiet', action='store_true', help='no progress messages')


def config_from_args( a ):
  cfg = SdcConfig.load(a.config) if getattr(a, 'config', None) else SdcConfig()
  files = list(getattr(a, 'sdc_files', None) or []) + list(a.sdc or [])
  if( files ):
    cfg.sdc = [os.path.abspath(x) for x in files]
  if( a.rtl is not None ):
    cfg.rtl = [os.path.abspath(x) for x in a.rtl]
  if( a.filelist is not None ):
    cfg.filelist = [os.path.abspath(x) for x in a.filelist]
  if( a.top ):
    cfg.top = a.top
  if( a.define ):
    cfg.defines.update(_kv(a.define))
  if( a.incdir ):
    cfg.incdirs += [os.path.abspath(x) for x in a.incdir]
  if( a.wave ):
    cfg.wave = os.path.abspath(a.wave)
  if( a.wave_scope ):
    cfg.wave_scope = a.wave_scope
  if( a.map ):
    cfg.signal_map.update(_kv(a.map))
  if( a.sdc_var ):
    cfg.sdc_vars.update(_kv(a.sdc_var))
  if( a.sdc_search ):
    cfg.sdc_search_path += [os.path.abspath(x) for x in a.sdc_search]
  if( a.sdc_backend ):
    cfg.sdc_backend = a.sdc_backend
  if( a.rtl_backend ):
    cfg.rtl_backend = a.rtl_backend
  if( a.wave_reader ):
    cfg.wave_reader = a.wave_reader
  if( getattr(a, 'wave_convert', None) ):
    bad = cadence.check_settings(a.wave_convert)
    if( bad ):
      raise SystemExit('error: unknown --wave-convert key(s): %s (use %s)'
                       % (', '.join(bad), ', '.join(cadence.SETTING_KEYS)))
    cfg.wave_convert = dict(cfg.wave_convert or {})
    cfg.wave_convert.update(cadence.settings(a.wave_convert))
  if( a.no_bundle ):
    cfg.bundle_buses = False
  return cfg


def _load( cfg, quiet=False ):
  if( not cfg.sdc ):
    raise SystemExit('error: no SDC given (positional files, --sdc or -c session.json)')

  def progress( msg ):
    if( not quiet ):
      print('[sdcview] %s' % msg, file=sys.stderr)

  s = SdcSession(cfg)
  s.load(progress)
  for e in s.errors:
    print('[sdcview] %s' % e, file=sys.stderr)
  if( '\n' in s.wave_error ):
    print(s.wave_error.split('\n', 1)[1], file=sys.stderr)
  for e in s.wave_notes:
    print('[sdcview] %s' % e, file=sys.stderr)
  return s


def _out( text, path ):
  if( path ):
    write_text(path, text)
    print('written: %s' % path, file=sys.stderr)
  else:
    sys.stdout.write(text)


def cmd_check( a ):
  s = _load(config_from_args(a), a.quiet)
  rows = s.all_issues()
  if( a.json ):
    _out(json.dumps(rows, indent=2, default=str) + '\n', a.output)
  else:
    _out(check_text(s, rows), a.output)
  fail = {'never': (), 'error': ('error',), 'warning': ('error', 'warning')}[a.fail_on]
  return 1 if any(r['severity'] in fail for r in rows) else 0


def cmd_sdc( a ):
  s = _load(config_from_args(a), a.quiet)
  rep = s.effect()
  only = parse_only(a.only)
  if( a.format=='json' ):
    text = json.dumps(effect_json(rep), indent=2, ensure_ascii=False, default=str) + '\n'
  elif( a.format=='md' ):
    title = 'SDC の有効な記述' if a.lang=='ja' else 'SDC statements in effect'
    text = effect_markdown(rep, only=only, lang=a.lang, title=title, ports=False,
                           labels={'vars': 'Tcl 変数 (SDC 評価後の値)' if a.lang=='ja' else
                                   'Tcl variables (values after the SDC)'})
  else:
    text = effect_text(rep, only=only, why=a.why, tcl=a.tcl, title='SDC statements in effect')
  _out(text, a.output)
  if( a.fail_on=='never' ):
    return 0
  bad = ('error',) if a.fail_on=='error' else ('error', 'not_executed', 'no_effect', 'overridden', 'partial')
  cnt = rep.counts()
  return 1 if any(cnt.get(k) for k in bad) else 0


def cmd_clocks( a ):
  s = _load(config_from_args(a), a.quiet)
  if( a.format=='json' ):
    data = session_json(s)
    _out(json.dumps({'clocks': data['clocks'], 'clock_matrix': data['clock_matrix']}, indent=2, default=str) + '\n',
         a.output)
  else:
    _out(clocks_text(s), a.output)
  return 0


def cmd_paths( a ):
  s = _load(config_from_args(a), a.quiet)
  status = set(x.strip() for x in a.status.split(',')) if a.status else None
  rows = path_rows(s, status, a.clock, a.start, a.end)
  if( a.format=='json' ):
    _out(json.dumps([{k: v for k, v in r.items() if k!='timing'} for r in rows], indent=2, default=str) + '\n',
         a.output)
  elif( a.format=='md' ):
    _out(paths_markdown(s, rows, a.lang), a.output)
  else:
    _out(paths_text(s, rows), a.output)
  return 0


def cmd_ports( a ):
  s = _load(config_from_args(a), a.quiet)
  if( a.format=='json' ):
    _out(json.dumps(session_json(s)['ports'], indent=2, default=str) + '\n', a.output)
  else:
    _out(ports_text(s), a.output)
  return 0


def cmd_pins( a ):
  from ..report.html import _polarity
  s = _load(config_from_args(a), a.quiet)
  if( s.design is None ):
    raise SystemExit('error: pins needs RTL (--rtl / -f)')
  ja = a.lang=='ja'
  hdr = (['信号名', '入出力', '信号仕様', 'ビット幅', '極性', 'クロック (SDC)', 'SDC の制約'] if ja else
         ['signal', 'direction', 'description', 'width', 'polarity', 'clock (SDC)', 'SDC constraints'])
  dmap = {'in': '入力' if ja else 'input', 'out': '出力' if ja else 'output', 'inout': '入出力' if ja else 'inout',
          'iface': 'IF' if ja else 'interface', '?': '?'}
  an = s.analysis
  plan = s.plan
  out = []
  for node in s.design.top.walk():
    if( a.module and node.module not in a.module and node.path not in a.module ):
      continue
    if( a.depth is not None and node.path.count('/') + (1 if node.path else 0)>a.depth ):
      continue
    title = '%s (%s)' % (node.module, node.path) if node.path else '%s (top)' % node.module
    out.append('### %s' % title)
    out.append('')
    if( a.format=='md' ):
      out.append('| ' + ' | '.join(hdr) + ' |')
      out.append('|' + '---|' * len(hdr))
    else:
      out.append(','.join(hdr))
    for p in node.ports:
      pin = (node.path + '/' + p.name) if node.path else p.name
      clocks = sorted(an.node_clocks.get(pin, ()))
      if( clocks ):
        ctext = ('クロック ' if ja else 'clock ') + ', '.join(clocks)
      else:
        launch = sorted(plan.launch_clocks(pin))
        ctext = (('データ (%s)' if ja else 'data (%s)') % ', '.join(launch)) if launch else '-'
        if( pin in an.consts ):
          ctext = ('定数 %s' if ja else 'constant %s') % an.consts[pin][0]
      tags = plan.cells_at(node.path, p.name) if node.path else plan.cells_at('', p.name)
      stext = '; '.join(t.tip for t in tags) or '-'
      width = str(p.width) if p.width is not None else '?'
      if( p.msb is not None and p.width and p.width>1 ):
        width += ' [%d:%d]' % (p.msb, p.lsb)
      row = [p.name, dmap.get(p.direction, p.direction), p.comment or '-', width, _polarity(p.name), ctext, stext]
      if( a.format=='md' ):
        out.append('| ' + ' | '.join(x.replace('|', '\\|') for x in row) + ' |')
      else:
        out.append(','.join('"%s"' % x.replace('"', '""') for x in row))
    out.append('')
  _out('\n'.join(out) + '\n', a.output)
  return 0


def cmd_info( a ):
  s = _load(config_from_args(a), a.quiet)
  print(s.summary())
  return 0


def cmd_report( a ):
  s = _load(config_from_args(a), a.quiet)
  from ..report.sdc_html import write_sdc_report
  from ..upf.cli import schematic_pages
  if( a.output ):
    write_sdc_report(s, a.output, a.lang, depth=a.depth)
    print('report : %s' % display_path(os.path.abspath(a.output)))
  pages = schematic_pages(s, a.depth, power_network=None) if (a.drawio or a.svg_dir) else []
  if( a.drawio ):
    from ..render.drawio import export_drawio
    export_drawio(pages, s.colors, a.drawio, agent='SDC Viewer')
    print('drawio : %s' % display_path(os.path.abspath(a.drawio)))
  if( a.svg_dir ):
    from ..render.svg import render_schematic_svg
    os.makedirs(a.svg_dir, exist_ok=True)
    for p, (_, geo) in zip(s.scope_paths(), pages):
      name = (p.replace('/', '__') or 'top') + '.svg'
      with open(os.path.join(a.svg_dir, name), 'w', encoding='utf-8') as fh:
        fh.write(render_schematic_svg(geo, s.colors))
    print('svg    : %s' % display_path(os.path.abspath(a.svg_dir)))
  if( a.json ):
    write_text(a.json, json.dumps(session_json(s), indent=2, default=str) + '\n')
    print('json   : %s' % display_path(os.path.abspath(a.json)))
  return 0


def cmd_init( a ):
  cfg = config_from_args(a)
  out = a.output or 'sdcview_session.json'
  cfg.save(out)
  print('session written: %s' % out)
  return 0


def cmd_gui( a ):
  cfg = config_from_args(a)
  from ..gui.sdc_app import run_sdc_gui
  return run_sdc_gui(cfg if cfg.sdc else None, a.config)


def main( argv=None ):
  ensure_utf8_stdio()
  print_old_install_note()
  ap = argparse.ArgumentParser(prog='sdcview', description='SDC viewer: constraints read with real Tcl and checked '
                               'against the RTL (and a waveform)')
  ap.add_argument('--version', action='version', version='sdcview (intentview %s)' % __version__)
  sub = ap.add_subparsers(dest='command')
  p = sub.add_parser('gui', help='interactive viewer')
  add_common(p)
  p.set_defaults(func=cmd_gui)
  p = sub.add_parser('check', help='print findings; non-zero exit for CI')
  add_common(p)
  p.add_argument('--json', action='store_true')
  p.add_argument('--fail-on', choices=['never', 'error', 'warning'], default='error')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_check)
  p = sub.add_parser('sdc', help='which SDC statements are in effect (applied / overridden / no effect / not executed)')
  add_common(p)
  p.add_argument('--only', help='statuses to list: problems or a comma list (error,overridden,...)')
  p.add_argument('--why', action='store_true', help='all reasons, also for statements in effect')
  p.add_argument('--tcl', action='store_true', help='also list plain Tcl statements')
  p.add_argument('--format', choices=['text', 'md', 'json'], default='text')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja', help='language of --format md')
  p.add_argument('--fail-on', choices=['never', 'error', 'problems'], default='never')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_sdc)
  p = sub.add_parser('clocks', help='clocks and clock relationships')
  add_common(p)
  p.add_argument('--format', choices=['text', 'json'], default='text')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_clocks)
  p = sub.add_parser('paths', help='RTL timing paths and the constraint that decides each')
  add_common(p)
  p.add_argument('--status', help='comma list: timed,multicycle,false_path,clock_groups,max_delay,min_delay,unconstrained')
  p.add_argument('--clock', help='only paths launched or captured by this clock')
  p.add_argument('--from', dest='start', help='start point glob (register cell or port)')
  p.add_argument('--to', dest='end', help='end point glob')
  p.add_argument('--format', choices=['text', 'md', 'json'], default='text')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_paths)
  p = sub.add_parser('ports', help='input / output delays per port')
  add_common(p)
  p.add_argument('--format', choices=['text', 'json'], default='text')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_ports)
  p = sub.add_parser('report', help='interactive HTML report (+ draw.io / SVG / JSON)')
  add_common(p)
  p.add_argument('-o', '--output', help='HTML file')
  p.add_argument('--drawio', help='draw.io file with one page per hierarchy level')
  p.add_argument('--svg-dir', help='directory for one SVG per hierarchy level')
  p.add_argument('--depth', default='1', type=depth_arg,
                 help='hierarchy levels of the block diagrams: 1 = the children of each scope (default), 2 = their '
                      'children drawn inside the boxes too, ..., max = all; the HTML report can switch from 1 to this')
  p.add_argument('--json', help='everything as JSON')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja')
  p.set_defaults(func=cmd_report)
  p = sub.add_parser('pins', help='pin table (Markdown / CSV) with the SDC clock and constraints of every pin')
  add_common(p)
  p.add_argument('--format', choices=['md', 'csv'], default='md')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja')
  p.add_argument('--depth', type=int, help='hierarchy depth (0 = top only)')
  p.add_argument('--module', action='append', help='only these modules / instance paths')
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_pins)
  p = sub.add_parser('info', help='summary')
  add_common(p)
  p.set_defaults(func=cmd_info)
  p = sub.add_parser('init', help='write a session file from the options')
  add_common(p)
  p.add_argument('-o', '--output')
  p.set_defaults(func=cmd_init)
  a = ap.parse_args(argv)
  if( not getattr(a, 'command', None) ):
    ap.print_help()
    return 2
  try:
    return a.func(a)
  except (FileNotFoundError, ValueError, RuntimeError) as exc:
    print('error: %s' % exc, file=sys.stderr)
    return 2


if __name__=='__main__':
  sys.exit(main())
