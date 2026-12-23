"""Command line interface of the UPF Power Viewer (upfview = intentview upf = python -m intentview.upf).

  upfview gui     [options]        interactive viewer (PySide6)
  upfview report  [options] -o r.html [--drawio d.drawio] [--svg-dir dir] [--wavedrom w.json]
  upfview check   [options] [--json] [--fail-on error|warning|never]
  upfview pseudo  [options] [--scenario s.pseq] [--template t.pseq] [--expand e.pseq] [--vcd p.vcd] ...
  upfview info    [options]        UPF summary
  upfview init    [options] -o session.json
  upfview pins    [options] [--format md|csv]  pin table with domain / inferred cells

Common options select the inputs (or use -c session.json).  Without a waveform
(or with --pseudo) a pseudo waveform is generated from the UPF (+ RTL): the
power-down / power-up sequence of every PST state is derived from the UPF and
checked like a simulation dump.
"""

import argparse
import json
import os
import sys

from .. import __version__, ensure_utf8_stdio, print_old_install_note
from ..session import Session, SessionConfig, display_path, parse_time
from ..wave import cadence


def _kv( items ):
  out = {}
  for it in items or []:
    k, _, v = it.partition('=')
    out[k] = v
  return out


def add_common( p ):
  g = p.add_argument_group('inputs')
  g.add_argument('-c', '--config', help='session file (JSON); command line options override it')
  g.add_argument('--upf', help='top UPF file')
  g.add_argument('--wave', help='waveform dump (VCD / FST / GHW, or Cadence SHM: .shm folder / .trn, VWDB: .vwdb folder)')
  g.add_argument('--wave-convert', action='append', default=None, metavar='KEY=VALUE',
                 help='Cadence SHM / VWDB to VCD: simvisdbutil=PATH, vwdb2vcd=PATH, '
                      '"vwdb2vcd_args={db} -o {vcd}", signals=NAME,NAME (SHM only these), cache_dir=DIR, '
                      'timeout=SECONDS (see intentview wave --help)')
  g.add_argument('--rtl', nargs='*', default=None, help='Verilog / SystemVerilog files')
  g.add_argument('-f', '--filelist', action='append', default=None, help='simulator file list (.f), repeatable')
  g.add_argument('--top', help='RTL top module (default: auto)')
  g.add_argument('-D', '--define', action='append', default=None, help='RTL macro NAME[=VALUE]')
  g.add_argument('-I', '--incdir', action='append', default=None, help='RTL include directory')
  g.add_argument('--wave-scope', help='waveform scope of the UPF design top (default: auto detect)')
  g.add_argument('--map', action='append', default=None, metavar='UPF_PATH=WAVE_VAR',
                 help='map one UPF signal to a waveform variable')
  g.add_argument('--supply-map', action='append', default=None, metavar='SUPPLY=WAVE_VAR',
                 help='drive a supply net/port from a waveform signal (1=ON)')
  g.add_argument('--upf-var', action='append', default=None, metavar='NAME=VALUE', help='Tcl variable for the UPF')
  g.add_argument('--upf-search', action='append', default=None, help='extra search directory for load_upf/source')
  g.add_argument('--upf-backend', choices=['auto', 'tkinter', 'tclsh', 'mini'], help='Tcl engine for UPF')
  g.add_argument('--rtl-backend', choices=['auto', 'slang', 'builtin'], help='RTL front end')
  g.add_argument('--wave-reader', choices=['auto', 'wellen', 'python'], help='waveform reader')
  g.add_argument('--ignore-before', help='ignore waveform violations before this time (e.g. 100ns)')
  g.add_argument('--no-bundle', action='store_true', help='do not bundle AXI/AHB/APB ports into one line')
  g = p.add_argument_group('pseudo waveform (no simulation)')
  g.add_argument('--pseudo', action='store_true',
                 help='generate the waveform from UPF + RTL even if a waveform is given (default when there is none)')
  g.add_argument('--scenario', help='pseudo scenario file (.pseq); default: automatic tour of all PST states')
  g.add_argument('--pseudo-opt', action='append', default=None, metavar='KEY=VALUE',
                 help='step / ack_delay / pulse / hold (e.g. ack_delay=30ns) or auto_ack=off')


def config_from_args( a ):
  cfg = SessionConfig.load(a.config) if getattr(a, 'config', None) else SessionConfig()
  if( a.upf ):
    cfg.upf = os.path.abspath(a.upf)
  if( a.wave ):
    cfg.wave = os.path.abspath(a.wave)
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
  if( a.wave_scope ):
    cfg.wave_scope = a.wave_scope
  if( a.map ):
    cfg.signal_map.update(_kv(a.map))
  if( a.supply_map ):
    cfg.supply_map.update(_kv(a.supply_map))
  if( a.upf_var ):
    cfg.upf_vars.update(_kv(a.upf_var))
  if( a.upf_search ):
    cfg.upf_search_path += [os.path.abspath(x) for x in a.upf_search]
  if( a.upf_backend ):
    cfg.upf_backend = a.upf_backend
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
  if( a.ignore_before ):
    cfg.ignore_before = a.ignore_before
  if( a.no_bundle ):
    cfg.bundle_buses = False
  if( getattr(a, 'pseudo', False) ):
    cfg.pseudo = True
  if( getattr(a, 'scenario', None) ):
    cfg.scenario = os.path.abspath(a.scenario)
    cfg.pseudo = True
  if( getattr(a, 'pseudo_opt', None) ):
    cfg.pseudo_options = dict(cfg.pseudo_options or {})
    cfg.pseudo_options.update(_kv(a.pseudo_opt))
  return cfg


def _load( cfg, quiet=False ):
  if( not cfg.upf ):
    raise SystemExit('error: no UPF given (--upf or -c session.json)')

  def progress( msg ):
    if( not quiet ):
      print('[upfview] %s ...' % msg, file=sys.stderr)

  s = Session(cfg)
  s.load(progress)
  for e in s.errors:
    if( '\n' not in e ):
      print('[upfview] %s' % e, file=sys.stderr)
  if( '\n' in s.wave_error ):
    print(s.wave_error.split('\n', 1)[1], file=sys.stderr)
  for e in s.wave_notes:
    print('[upfview] %s' % e, file=sys.stderr)
  return s


def schematic_pages( s, depth=1, power_network='Power network' ):
  """(name, geometry) per scope, drawn depth levels deep (deeper than the GUI's size limit: as deep as fits)."""
  from ..report.html import depth_count
  from ..schematic.build import Expansion, depth_guard
  pages = []
  if( s.design is not None ):
    for path in s.scope_paths():
      node = s.design.find(path)
      d = min(depth_count(depth), s.max_depth(path))
      while( d>1 and depth_guard(s, path, Expansion(d)) ):
        d -= 1
      pages.append(('%s%s' % (node.module, ' [%s]' % path if path else ''),
                    s.scope_geometry(path, Expansion(d) if d>1 else None)))
  if( power_network ):
    pages.append((power_network, s.power_network_geometry()))
  return pages


def cmd_report( a ):
  s = _load(config_from_args(a))
  from ..report.html import write_report
  out = write_report(s, a.output, depth=a.depth)
  print('report  : %s' % out)
  pages = schematic_pages(s, a.depth)
  if( a.drawio ):
    from ..render.drawio import export_drawio
    export_drawio(pages, s.colors, a.drawio)
    print('draw.io : %s' % a.drawio)
  if( a.svg_dir ):
    from ..render.svg import render_schematic_svg, render_timeline_svg
    os.makedirs(a.svg_dir, exist_ok=True)
    t = parse_time(a.svg_time, s.fs_per_tick) if (a.svg_time and s.wave is not None) else None
    state = s.state_at(t) if t is not None else None
    for name, geo in pages:
      fname = ''.join(c if c.isalnum() or c in '._-' else '_' for c in name).strip('_') + '.svg'
      with open(os.path.join(a.svg_dir, fname), 'w', encoding='utf-8') as fh:
        fh.write(render_schematic_svg(geo, s.colors, state))
      print('svg     : %s' % os.path.join(a.svg_dir, fname))
    if( s.analysis is not None ):
      with open(os.path.join(a.svg_dir, 'power_timeline.svg'), 'w', encoding='utf-8') as fh:
        fh.write(render_timeline_svg(s.analysis, s.fmt_time, width=1400))
      print('svg     : %s' % os.path.join(a.svg_dir, 'power_timeline.svg'))
  if( a.wavedrom and s.analysis is not None ):
    from ..report.wavedrom import build_wavejson, write_wavedrom
    t0 = 0
    t1 = None
    if( a.wavedrom_window ):
      lo, _, hi = a.wavedrom_window.partition(':')
      t0 = parse_time(lo, s.fs_per_tick) if lo else 0
      t1 = parse_time(hi, s.fs_per_tick) if hi else None
    title = os.path.basename(s.cfg.wave) if s.pseudo is None else 'pseudo power sequence (%s)' % (
      os.path.basename(s.pseudo.scenario_name) or 'auto')
    wj = build_wavejson(s.analysis, s.fmt_time, t0, t1, title=title, groups=_wavedrom_groups(s))
    svg = os.path.splitext(a.wavedrom)[0] + '.svg'
    ok = write_wavedrom(wj, a.wavedrom, svg)
    print('wavedrom: %s%s' % (a.wavedrom, (' + ' + svg) if ok else ' (pip install wavedrom for SVG)'))
  return 0


def _wavedrom_groups( s ):
  from ..report.wavedrom import DEFAULT_GROUPS
  if( s.pseudo is not None ):
    return ('Pseudo scenario',) + tuple(DEFAULT_GROUPS)
  return DEFAULT_GROUPS


def cmd_check( a ):
  s = _load(config_from_args(a), quiet=a.json)
  rows = s.all_issues()
  if( a.json ):
    for r in rows:
      r['time_text'] = s.fmt_time(r['time']) if r['time'] is not None else ''
    print(json.dumps({'summary': s.summary(), 'findings': rows}, indent=2))
  else:
    print(s.summary())
    print('-' * 78)
    if( not rows ):
      print('no findings')
    for r in rows:
      t = s.fmt_time(r['time']) if r['time'] is not None else '-'
      print('%-7s %-10s %-12s %-32s %s' % (r['severity'].upper(), r['source'], t, r['code'], r['message']))
  errors = sum(1 for r in rows if r['severity']=='error')
  warns = sum(1 for r in rows if r['severity']=='warning')
  if( not a.json ):
    print('-' * 78)
    print('%d error(s), %d warning(s)' % (errors, warns))
  if( a.fail_on=='error' and errors ):
    return 1
  if( a.fail_on=='warning' and (errors or warns) ):
    return 1
  return 0


def cmd_info( a ):
  cfg = config_from_args(a)
  cfg.wave = ''
  cfg.pseudo = False
  s = _load(cfg)
  pi = s.pi
  print(s.summary())
  print('\n[power domains]')
  for d in pi.domains.values():
    v = s.network.domain_voltage(d)
    print('  %-24s roots=%-28s supply=%-20s %s %s' % (d.name, ','.join(r or '<top>' for r in d.roots()),
                                                      d.supply.get('primary', ''), '%.2fV' % v if v else '',
                                                      'switchable' if s.network.domain_switchable(d) else 'always-on'))
  print('\n[supply groups]')
  for g in s.network.groups.values():
    print('  %-16s nets=%s driver=%s sources=%s nominal=%s' % (g.gid, ','.join(g.nets), g.driver_switch or '-',
                                                              ','.join(g.sources) or '-', g.nominal))
  print('\n[power switches]')
  for sw in pi.switches.values():
    print('  %-16s domain=%s in=%s out=%s/%s ctrl=%s ack=%s' % (sw.name, sw.domain, dict(sw.input_ports), sw.output_port,
                                                              sw.output_net, dict(sw.control_ports),
                                                              [(p, n) for p, n, _ in sw.ack_ports]))
  print('\n[strategies]')
  for iso in pi.isolations.values():
    print('  ISO %-22s %-20s applies_to=%s clamp=%s signal=%s(%s) location=%s' % (iso.name, iso.domain, iso.applies_to,
                                                                                 iso.clamp_value, iso.signal, iso.sense,
                                                                                 iso.location))
  for ret in pi.retentions.values():
    print('  RET %-22s %-20s save=%s(%s) restore=%s(%s)' % (ret.name, ret.domain, ret.save_signal, ret.save_sense,
                                                           ret.restore_signal, ret.restore_sense))
  for ls in pi.level_shifters.values():
    print('  LS  %-22s %-20s applies_to=%s rule=%s location=%s' % (ls.name, ls.domain, ls.applies_to, ls.rule, ls.location))
  if( s.plan.port_cells ):
    print('\n[inferred cells]')
    for (path, port), cells in s.plan.port_cells.items():
      for c in cells:
        print('  %-36s %-3s %-14s %-12s %s' % ('%s/%s' % (path, port), c.kind, c.name, c.placement,
                                              ('clamp ' + c.clamp) if c.kind=='ISO' else c.rule))
  msgs = [m for m in pi.messages]
  if( msgs ):
    print('\n[UPF messages]')
    for m in msgs:
      print('  %-7s %s (%s)' % (m.severity, m.text, m.loc.short()))
  if( pi.ignored ):
    print('\n[recorded but not modelled] %s' % ', '.join('%s x%d' % kv for kv in pi.ignored.items()))
  return 0


def _polarity( name ):
  import re
  low = name.lower()
  if( re.search(r'(clk|clock)', low) ):
    return 'rise'
  if( re.search(r'(_n|_b|_l)$', low) ):
    return 'Low'
  return 'High'


def cmd_pins( a ):
  cfg = config_from_args(a)
  cfg.wave = ''
  cfg.pseudo = False
  s = _load(cfg, quiet=True)
  if( s.design is None ):
    raise SystemExit('error: pins needs RTL (--rtl / -f)')
  ja = a.lang=='ja'
  hdr = (['信号名', '入出力', '信号仕様', 'ビット幅', '極性', '電源ドメイン', 'UPF 推定セル'] if ja else
         ['signal', 'direction', 'description', 'width', 'polarity', 'power domain', 'inferred UPF cells'])
  dmap = {'in': '入力' if ja else 'input', 'out': '出力' if ja else 'output', 'inout': '入出力' if ja else 'inout',
          'iface': 'IF' if ja else 'interface', '?': '?'}
  out = []
  for node in s.design.top.walk():
    if( a.module and node.module not in a.module and node.path not in a.module ):
      continue
    if( a.depth is not None and node.path.count('/') + (1 if node.path else 0)>a.depth ):
      continue
    dom = s.plan.domain_of.get(node.path, '')
    title = '%s (%s)' % (node.module, node.path) if node.path else '%s (top)' % node.module
    out.append('### %s' % title)
    out.append('')
    if( a.format=='md' ):
      out.append('| ' + ' | '.join(hdr) + ' |')
      out.append('|' + '---|' * len(hdr))
    else:
      out.append(','.join(hdr))
    for p in node.ports:
      cells = s.plan.cells_at(node.path, p.name)
      ctext = ', '.join('%s %s(%s%s)' % (c.kind, c.name, c.placement, ' clamp%s' % c.clamp if c.kind=='ISO' else '')
                        for c in cells) or '-'
      width = str(p.width) if p.width is not None else '?'
      if( p.msb is not None and p.width and p.width>1 ):
        width += ' [%d:%d]' % (p.msb, p.lsb)
      row = [p.name, dmap.get(p.direction, p.direction), p.comment or '-', width, _polarity(p.name), dom or '-', ctext]
      if( a.format=='md' ):
        out.append('| ' + ' | '.join(x.replace('|', '\\|') for x in row) + ' |')
      else:
        out.append(','.join('"%s"' % x.replace('"', '""') for x in row))
    out.append('')
  text = '\n'.join(out)
  if( a.output ):
    with open(a.output, 'w', encoding='utf-8') as fh:
      fh.write(text + '\n')
    print('pin table: %s' % a.output)
  else:
    print(text)
  return 0


def _coverage_text( s ):
  from ..pseudo import fmt_time
  states, trans = s.coverage
  out = []
  objs = []
  for st in states:
    if( st.obj not in objs ):
      objs.append(st.obj)
  for obj in objs:
    rows = [x for x in states if x.obj==obj]
    kind = rows[0].kind
    hit = sum(1 for x in rows if x.hits and x.defined)
    tot = sum(1 for x in rows if x.defined)
    out.append('  %-12s %-24s %d/%d  %s' % (kind, obj, hit, tot, '  '.join(
      '%s%s' % (x.state, '' if x.hits else '(-)') if x.defined else '%s(undeclared)' % x.state for x in rows)))
  for t in trans:
    flag = '' if t.legal is None else (' [declared legal: %s]' % ','.join(t.rules) if t.legal
                                       else ' [DECLARED ILLEGAL: %s]' % ','.join(t.rules))
    out.append('  transition   %-24s %s -> %s  x%d%s%s' % (t.obj, t.frm, t.to, t.count,
                                                          '  first %s' % fmt_time(t.first) if t.first is not None else '',
                                                          flag))
  return '\n'.join(out)


def cmd_pseudo( a ):
  from ..pseudo import fmt_time, write_vcd
  cfg = config_from_args(a)
  cfg.pseudo = True
  s = _load(cfg, quiet=a.quiet)
  res = s.pseudo
  if( res is None ):
    raise SystemExit('error: the pseudo waveform could not be generated')
  print(s.summary())
  if( not a.quiet ):
    print('-' * 100)
    print('%-10s  %-28s  %-56s  %s' % ('time', 'scenario command', 'generated action', 'signal = value'))
    print('-' * 100)
    for t, cmd, act, sv, _ in res.step_rows():
      print('%-10s  %-28s  %-56s  %s' % (fmt_time(t), cmd, act, sv))
    print('-' * 100)
    print('power state coverage')
    print(_coverage_text(s))
  rows = s.all_issues()
  print('-' * 100)
  for r in rows:
    t = s.fmt_time(r['time']) if r['time'] is not None else '-'
    print('%-7s %-11s %-10s %-28s %s' % (r['severity'].upper(), r['source'], t, r['code'], r['message']))
  errors = sum(1 for r in rows if r['severity']=='error')
  warns = sum(1 for r in rows if r['severity']=='warning')
  print('%d error(s), %d warning(s)' % (errors, warns))
  if( a.template ):
    with open(a.template, 'w', encoding='utf-8') as fh:
      fh.write(res.scenario_text)
    print('scenario: %s' % a.template)
  if( a.expand ):
    with open(a.expand, 'w', encoding='utf-8') as fh:
      fh.write(res.expanded_text())
    print('expanded: %s' % a.expand)
  if( a.vcd ):
    write_vcd(res.wave, a.vcd, 'pseudo waveform generated by upfview from %s (scenario %s)'
              % (os.path.basename(s.pi.top_file), res.scenario_name or 'auto'))
    print('vcd     : %s' % a.vcd)
    if( res.supply_map ):
      print('          (to view it as a normal waveform add: %s)'
            % ' '.join('--supply-map %s=%s' % kv for kv in res.supply_map.items()))
  if( a.steps ):
    with open(a.steps, 'w', encoding='utf-8') as fh:
      fh.write('# 疑似電源シーケンス (%s)\n\n' % os.path.basename(s.pi.top_file))
      fh.write('UPF%s から生成した疑似波形の手順です (シミュレーションなし)。シナリオ: `%s`\n\n'
               % (' + RTL' if s.design is not None else '', display_path(res.scenario_name) or 'auto'))
      fh.write(res.steps_markdown(s.fmt_time))
      fh.write('\n## 電源状態カバレッジ\n\n```\n%s\n```\n' % _coverage_text(s))
      if( rows ):
        fh.write('\n## 検出結果\n\n| 時刻 | 重要度 | 発生源 | コード | 内容 |\n|---|---|---|---|---|\n')
        for r in rows:
          t = s.fmt_time(r['time']) if r['time'] is not None else '-'
          fh.write('| %s | %s | %s | %s | %s |\n' % (t, r['severity'], r['source'], r['code'], r['message'].replace('|', '\\|')))
    print('steps   : %s' % a.steps)
  if( a.wavedrom ):
    from ..report.wavedrom import build_wavejson, write_wavedrom
    t0 = 0
    t1 = None
    if( a.wavedrom_window ):
      lo, _, hi = a.wavedrom_window.partition(':')
      t0 = parse_time(lo, s.fs_per_tick) if lo else 0
      t1 = parse_time(hi, s.fs_per_tick) if hi else None
    wj = build_wavejson(s.analysis, s.fmt_time, t0, t1, groups=_wavedrom_groups(s), max_steps=64,
                        title='pseudo power sequence (%s)' % (os.path.basename(res.scenario_name) or 'auto'))
    svg = os.path.splitext(a.wavedrom)[0] + '.svg'
    ok = write_wavedrom(wj, a.wavedrom, svg)
    print('wavedrom: %s%s' % (a.wavedrom, (' + ' + svg) if ok else ' (pip install wavedrom for SVG)'))
  if( a.report ):
    from ..report.html import write_report
    write_report(s, a.report, depth=a.depth)
    print('report  : %s' % a.report)
  if( a.fail_on=='error' and errors ):
    return 1
  if( a.fail_on=='warning' and (errors or warns) ):
    return 1
  return 0


def cmd_upf( a ):
  """Which UPF statements are in effect (static), and what is active at a time (--at)."""
  from ..report.upf_effect import (effect_json, effect_markdown, effect_text, parse_only, ports_markdown, ports_text,
                                  write_text)
  cfg = config_from_args(a)
  if( not a.at ):
    cfg.pseudo = False if not cfg.wave else cfg.pseudo
  s = _load(cfg, quiet=a.quiet or a.format=='json')
  try:
    only = parse_only(a.only)
  except ValueError as exc:
    raise SystemExit('error: %s' % exc)
  at = None
  if( a.at ):
    if( s.analysis is None ):
      raise SystemExit('error: --at needs a waveform or the pseudo waveform (RTL + UPF)')
    at = max(0, min(parse_time(a.at, s.fs_per_tick), s.end_time()))
  rep = s.effect()
  fmt = s.fmt_time
  if( a.format=='json' ):
    out = json.dumps(effect_json(rep, fmt, at), indent=2, ensure_ascii=False) + '\n'
  elif( a.format=='md' ):
    if( a.ports ):
      out = '\n'.join(ports_markdown(rep, a.lang)) + '\n'
    else:
      out = effect_markdown(rep, fmt, at, only, a.lang)
  else:
    out = ports_text(rep) if a.ports else effect_text(rep, fmt, at, only, a.why, a.tcl)
  if( a.output ):
    write_text(a.output, out)
    print('written : %s' % a.output)
  else:
    sys.stdout.write(out)
  cnt = rep.counts()
  if( a.fail_on=='error' and cnt.get('error') ):
    return 1
  bad = sum(cnt.get(k, 0) for k in ('error', 'no_effect', 'overridden', 'not_executed'))
  if( a.fail_on=='problems' and bad ):
    return 1
  return 0


def cmd_init( a ):
  cfg = config_from_args(a)
  cfg.save(a.output)
  print('session file written: %s' % a.output)
  return 0


def cmd_gui( a ):
  try:
    from ..gui.app import run_gui
  except ImportError as exc:
    raise SystemExit('PySide6 is required for the GUI (pip install PySide6): %s' % exc)
  cfg = config_from_args(a)
  return run_gui(cfg if cfg.upf else None, getattr(a, 'config', None))


def depth_arg( text ):
  """--depth: a positive number or 'max'."""
  t = str(text).strip().lower()
  if( t in ('max', 'all') ):
    return 'max'
  try:
    v = int(t)
  except ValueError:
    raise argparse.ArgumentTypeError('depth must be a number >= 1 or "max": %s' % text)
  if( v<1 ):
    raise argparse.ArgumentTypeError('depth must be >= 1: %s' % text)
  return v


def main( argv=None ):
  ensure_utf8_stdio()
  print_old_install_note()
  argv = list(sys.argv[1:] if argv is None else argv)
  commands = ('gui', 'report', 'check', 'pseudo', 'info', 'init', 'pins', 'upf')
  if( not argv or (argv[0] not in commands and argv[0] not in ('-h', '--help', '--version')) ):
    argv = ['gui'] + argv
  ap = argparse.ArgumentParser(prog='upfview', description='UPF Power Viewer %s' % __version__)
  ap.add_argument('--version', action='version', version='upfview %s' % __version__)
  sub = ap.add_subparsers(dest='cmd')
  p = sub.add_parser('gui', help='interactive viewer')
  add_common(p)
  p = sub.add_parser('report', help='write an interactive HTML report (and optional draw.io / SVG / WaveDrom)')
  add_common(p)
  p.add_argument('-o', '--output', default='upfview_report.html')
  p.add_argument('--drawio', help='write schematic pages to a .drawio file')
  p.add_argument('--svg-dir', help='write schematic and timeline SVG files to this directory')
  p.add_argument('--svg-time', help='colour the SVG schematics with the state at this time (e.g. 1.2us)')
  p.add_argument('--wavedrom', help='write the power sequence as WaveDrom JSON (+ SVG if wavedrom is installed)')
  p.add_argument('--wavedrom-window', help='time window for WaveDrom, e.g. 0:2us')
  p.add_argument('--depth', default='1', type=depth_arg,
                 help='hierarchy levels of the block diagrams: 1 = the children of each scope (default), 2 = their '
                      'children drawn inside the boxes too, ..., max = all; the HTML report can switch from 1 to this')
  p = sub.add_parser('check', help='print findings; non-zero exit for CI')
  add_common(p)
  p.add_argument('--json', action='store_true')
  p.add_argument('--fail-on', choices=['error', 'warning', 'never'], default='error')
  p = sub.add_parser('pseudo', help='generate and check a pseudo waveform from UPF + RTL (no simulation)')
  add_common(p)
  p.add_argument('--template', help='write the scenario that was run (the automatic tour if none was given)')
  p.add_argument('--expand', help='write the expanded scenario: one absolute-time line per signal change')
  p.add_argument('--vcd', help='write the pseudo waveform as VCD')
  p.add_argument('--steps', help='write the step table / coverage / findings as Markdown')
  p.add_argument('--wavedrom', help='write the pseudo power sequence as WaveDrom JSON (+ SVG)')
  p.add_argument('--wavedrom-window', help='time window for WaveDrom, e.g. 0:1us')
  p.add_argument('--report', help='write the HTML report')
  p.add_argument('--depth', default='1', type=depth_arg, help='hierarchy levels of the block diagrams in --report '
                                                              '(1 = as before, max = all)')
  p.add_argument('--quiet', action='store_true', help='do not print the step table')
  p.add_argument('--fail-on', choices=['error', 'warning', 'never'], default='never')
  p = sub.add_parser('info', help='print the parsed power intent')
  add_common(p)
  p = sub.add_parser('pins', help='pin table (Markdown/CSV) with power domain and inferred UPF cells')
  add_common(p)
  p.add_argument('--module', action='append', help='only these modules / instance paths')
  p.add_argument('--depth', type=int, help='hierarchy depth (0 = top only)')
  p.add_argument('--format', choices=['md', 'csv'], default='md')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja')
  p.add_argument('-o', '--output')
  p = sub.add_parser('upf', help='which UPF statements are in effect (applied / overridden / no effect / '
                                  'not executed), optionally what is active at a time')
  add_common(p)
  p.add_argument('--at', help='also show what is active at this time (waveform, or the pseudo waveform), e.g. 1us')
  p.add_argument('--only', help='only statements with these statuses, comma separated: applied, partial, '
                                'overridden, no_effect, not_executed, error, unmodeled, or "problems"')
  p.add_argument('--ports', action='store_true', help='print the strategy decision of every domain boundary port')
  p.add_argument('--why', action='store_true', help='print the reasons for statements in effect too')
  p.add_argument('--tcl', action='store_true', help='also list plain Tcl commands (set, puts ...)')
  p.add_argument('--format', choices=['text', 'md', 'json'], default='text')
  p.add_argument('--lang', choices=['ja', 'en'], default='ja', help='language of the Markdown headings')
  p.add_argument('--quiet', action='store_true', help='no progress messages')
  p.add_argument('--fail-on', choices=['never', 'error', 'problems'], default='never',
                 help='exit 1 on error statements / on errors, no-effect, overridden or not-executed statements')
  p.add_argument('-o', '--output')
  p = sub.add_parser('init', help='write a session file from the options')
  add_common(p)
  p.add_argument('-o', '--output', default='upfview_session.json')
  a = ap.parse_args(argv)
  handlers = {'gui': cmd_gui, 'report': cmd_report, 'check': cmd_check, 'pseudo': cmd_pseudo, 'info': cmd_info,
              'init': cmd_init, 'pins': cmd_pins, 'upf': cmd_upf}
  return handlers[a.cmd](a) or 0


if( __name__=='__main__' ):
  sys.exit(main())
