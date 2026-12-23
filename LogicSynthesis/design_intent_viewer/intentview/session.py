"""A loaded viewing session: UPF + optional RTL + waveform (simulation or pseudo)."""

import json
import os
import re
import traceback

from .design import load_design
from .power.analyzer import PowerAnalysis
from .power.cells import plan_cells
from .power.coverage import coverage_summary, power_state_coverage
from .power.supply import SupplyNetwork
from .render.style import domain_colors
from .schematic.build import PowerNetworkView, ScopeView, geo_cache_put, max_depth, visible_instances
from .upf.builder import load_upf
from .wave import cadence, format_time, open_wave

_UNITS_FS = {'s': 10 ** 15, 'ms': 10 ** 12, 'us': 10 ** 9, 'ns': 10 ** 6, 'ps': 10 ** 3, 'fs': 1}


def parse_time( text, fs_per_tick ):
  """'10ns' / '1.5 us' / '1234' (ticks) -> ticks."""
  if( text is None or text=='' ):
    return 0
  if( isinstance(text, (int, float)) ):
    return int(text)
  m = re.match(r'^\s*([0-9.]+)\s*([a-zA-Z]*)\s*$', str(text))
  if( not m ):
    raise ValueError('bad time "%s"' % text)
  value = float(m.group(1))
  unit = m.group(2).lower()
  if( not unit ):
    return int(value)
  if( unit not in _UNITS_FS ):
    raise ValueError('bad time unit "%s"' % unit)
  return int(round(value * _UNITS_FS[unit] / max(fs_per_tick, 1)))


def display_path( path ):
  """Path relative to the current directory when it lies below it (for reports and logs)."""
  if( not path or not os.path.isabs(path) ):
    return path or ''
  try:
    rel = os.path.relpath(path)
  except ValueError:
    return path
  return path if rel.startswith('..') else rel


class SessionConfig:
  """Session settings (also stored as JSON)."""

  FIELDS = ['upf', 'wave', 'rtl', 'filelist', 'top', 'defines', 'incdirs', 'wave_scope', 'signal_map',
            'supply_map', 'upf_backend', 'rtl_backend', 'wave_reader', 'ignore_before', 'upf_vars',
            'upf_search_path', 'bundle_buses', 'extra_signals', 'pseudo', 'scenario', 'pseudo_options',
            'wave_convert']

  def __init__( self, **kw ):
    self.upf = ''
    self.wave = ''
    self.rtl = []
    self.filelist = []
    self.top = ''
    self.defines = {}
    self.incdirs = []
    self.wave_scope = 'auto'
    self.signal_map = {}
    self.supply_map = {}
    self.upf_backend = 'auto'
    self.rtl_backend = 'auto'
    self.wave_reader = 'auto'
    self.ignore_before = ''
    self.upf_vars = {}
    self.upf_search_path = []
    self.bundle_buses = True
    self.extra_signals = []
    self.pseudo = 'auto'          # auto: pseudo waveform when no waveform is given / True / False
    self.scenario = ''            # pseudo scenario file (.pseq); '' = automatic tour
    self.pseudo_options = {}      # step / ack_delay / pulse / hold / auto_ack
    self.wave_convert = {}        # Cadence SHM / VWDB -> VCD: simvisdbutil / vwdb2vcd / vwdb2vcd_args / signals ...
    for k, v in kw.items():
      if( k in self.FIELDS and v is not None ):
        setattr(self, k, v)

  @classmethod
  def load( cls, path ):
    with open(path, 'r', encoding='utf-8') as fh:
      data = json.load(fh)
    base = os.path.dirname(os.path.abspath(path))

    def rel( p ):
      p = os.path.expandvars(os.path.expanduser(p))
      return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))

    for key in ('upf', 'wave', 'scenario'):
      if( data.get(key) ):
        data[key] = rel(data[key])
    for key in ('rtl', 'filelist', 'incdirs', 'upf_search_path'):
      val = data.get(key)
      if( isinstance(val, str) ):
        val = [val]
      if( val ):
        data[key] = [rel(x) for x in val]
    return cls(**{k: v for k, v in data.items() if k in cls.FIELDS})

  def save( self, path ):
    base = os.path.dirname(os.path.abspath(path))

    def rel( p ):
      try:
        return os.path.relpath(p, base)
      except ValueError:
        return p

    data = {}
    for k in self.FIELDS:
      v = getattr(self, k)
      if( k in ('upf', 'wave', 'scenario') and v ):
        v = rel(v)
      elif( k in ('rtl', 'filelist', 'incdirs', 'upf_search_path') and v ):
        v = [rel(x) for x in v]
      data[k] = v
    with open(path, 'w', encoding='utf-8') as fh:
      json.dump(data, fh, indent=2)


class Session:

  def __init__( self, config ):
    self.cfg = config
    self.pi = None
    self.network = None
    self.design = None
    self.plan = None
    self.wave = None
    self.analysis = None
    self.pseudo = None
    self.coverage = ([], [])
    self.colors = {}
    self.errors = []
    self.wave_error = ''          # the whole message when the waveform could not be read (how to fix it)
    self.wave_notes = []          # warnings of the waveform conversion (Cadence SHM / VWDB)
    self._geo_cache = {}
    self._effect = None

  # ----- loading ----------------------------------------------------------------
  def load( self, progress=None ):
    def step( msg ):
      if( progress is not None ):
        progress(msg)

    cfg = self.cfg
    self.errors = []
    self.wave_error = ''
    self.wave_notes = []
    self._geo_cache = {}
    self._effect = None
    step('reading UPF')
    try:
      self.pi = load_upf(cfg.upf, backend=cfg.upf_backend, search_path=cfg.upf_search_path,
                         variables=cfg.upf_vars)
    except Exception as exc:
      self.errors.append('UPF: %s' % exc)
      self.errors.append(traceback.format_exc())
      raise
    self.network = SupplyNetwork(self.pi)
    self.colors = domain_colors(list(self.pi.domains.keys()))
    if( cfg.rtl or cfg.filelist ):
      step('reading RTL')
      try:
        self.design = load_design(cfg.rtl, cfg.filelist, cfg.top or None, cfg.defines, cfg.incdirs, cfg.rtl_backend)
        if( self.design.top is None ):
          self.errors.append('RTL: no top module elaborated')
          self.design = None
      except Exception as exc:
        self.errors.append('RTL: %s' % exc)
        self.design = None
    step('inferring power cells')
    self.plan = plan_cells(self.pi, self.network, self.design)
    self.wave = None
    self.pseudo = None
    if( cfg.wave and not self.use_pseudo() ):
      step('reading waveform')
      bad = cadence.check_settings(cfg.wave_convert)
      if( bad ):
        self.wave_notes.append('wave_convert: unknown key(s) %s (use %s)'
                               % (', '.join(bad), ', '.join(cadence.SETTING_KEYS)))
      try:
        self.wave = open_wave(cfg.wave, cfg.wave_reader, step, cfg.wave_convert)
        self.wave_notes += ['waveform: %s' % w for w in self.wave.warnings]
      except Exception as exc:
        self.wave_error = str(exc)
        self.errors.append('waveform: %s' % self.wave_error.split('\n', 1)[0])
        self.wave = None
    if( self.use_pseudo() ):
      step('generating the pseudo waveform from UPF + RTL')
      self.generate_pseudo()
    self.analyze(progress)
    return self

  def use_pseudo( self ):
    p = self.cfg.pseudo
    if( p in (True, 1) or str(p).lower() in ('on', 'yes', 'true', '1') ):
      return True
    if( p in (False, 0) or str(p).lower() in ('off', 'no', 'false', '0') ):
      return False
    return not self.cfg.wave

  def generate_pseudo( self, text=None, name=None ):
    """(Re)build the pseudo waveform; text None = scenario file of the config or the automatic tour."""
    from .pseudo import PseudoOptions, run_pseudo
    cfg = self.cfg
    if( text is None ):
      text = ''
      name = 'auto'
      if( cfg.scenario ):
        try:
          with open(cfg.scenario, 'r', encoding='utf-8') as fh:
            text = fh.read()
          name = cfg.scenario
        except OSError as exc:
          self.errors.append('scenario: %s (automatic scenario used)' % exc)
    try:
      opts = PseudoOptions.from_dict(cfg.pseudo_options)
    except ValueError as exc:
      self.errors.append('pseudo options: %s' % exc)
      opts = PseudoOptions()
    self.pseudo = run_pseudo(self.pi, self.network, self.plan, self.design, text, name or 'scenario', opts,
                             None, self._run_analysis)
    self.wave = self.pseudo.wave
    return self.pseudo

  def rerun_pseudo( self, text, name='edited scenario' ):
    self.generate_pseudo(text, name)
    return self.analyze()

  def _run_analysis( self, pseudo ):
    an = PowerAnalysis(self.pi, self.network, pseudo.wave, pseudo.top, None, pseudo.supply_map).run()
    pseudo.add_tracks(an)
    return an

  def analyze( self, progress=None ):
    if( self.wave is None ):
      self.analysis = None
      self.coverage = ([], [])
      return None
    if( progress is not None ):
      progress('analysing power states')
    cfg = self.cfg
    if( self.pseudo is not None ):
      self.analysis = self._run_analysis(self.pseudo)
    else:
      ignore = parse_time(cfg.ignore_before, self.wave.fs_per_tick) if cfg.ignore_before else 0
      self.analysis = PowerAnalysis(self.pi, self.network, self.wave, cfg.wave_scope, cfg.signal_map,
                                    cfg.supply_map, cfg.extra_signals, ignore).run()
    self.coverage = power_state_coverage(self.pi, self.analysis)
    return self.analysis

  def effect( self ):
    """Which UPF statements are in effect (static + at each time of the analysis); cached."""
    from .power.effect import EffectReport
    if( self._effect is None or self._effect.analysis is not self.analysis ):
      self._effect = EffectReport(self.pi, self.plan, self.network, self.design, self.analysis)
    return self._effect

  # ----- helpers --------------------------------------------------------------------
  @property
  def fs_per_tick( self ):
    return self.wave.fs_per_tick if self.wave is not None else 1000

  def fmt_time( self, ticks, digits=3 ):
    return format_time(ticks, self.fs_per_tick, digits)

  def end_time( self ):
    if( self.analysis is not None ):
      return self.analysis.end_time
    return 0

  def state_at( self, t ):
    if( self.analysis is None or t is None ):
      return {}
    st = self.analysis.state_at(t)
    st['__time_label'] = 't = ' + self.fmt_time(t)
    return st

  def scope_paths( self ):
    """Instance paths that can be opened as schematic pages (have children)."""
    if( self.design is None or self.design.top is None ):
      return []
    out = []
    for node in self.design.top.walk():
      if( node.children or node.path=='' ):
        out.append(node.path)
    return out

  def scope_geometry( self, path, expansion=None ):
    """Block diagram of one scope; expansion (schematic.build.Expansion): how deep the hierarchy is drawn."""
    exp = expansion if (expansion is not None and not expansion.is_default()) else None
    key = ('scope', path, self.cfg.bundle_buses, exp.key(path) if exp is not None else None)
    if( key not in self._geo_cache ):
      view = ScopeView(self.design, self.plan, path, self.pi, self.network, bundle=self.cfg.bundle_buses, expansion=exp)
      geo_cache_put(self._geo_cache, key, view.geometry(), exp is not None)
    return self._geo_cache[key]

  def max_depth( self, path ):
    """Deepest useful hierarchy depth of the block diagram of path (1 = only its children)."""
    return max_depth(self.design.find(path)) if self.design is not None else 1

  def visible_instances( self, path, expansion ):
    return visible_instances(self.design.find(path), expansion) if self.design is not None else 0

  def power_network_geometry( self ):
    key = ('pnet',)
    if( key not in self._geo_cache ):
      self._geo_cache[key] = PowerNetworkView(self.pi, self.network).geometry()
    return self._geo_cache[key]

  def all_issues( self ):
    """Static (UPF / structure) + dynamic (waveform) findings as dict rows."""
    rows = []
    for m in self.pi.messages:
      if( m.severity in ('error', 'warning') ):
        rows.append({'source': 'UPF', 'severity': m.severity, 'code': 'UPF_' + m.severity.upper(),
                     'time': None, 'end': None, 'message': '%s (%s)' % (m.text, m.loc.short())})
    for i in self.plan.issues:
      rows.append({'source': 'structure', 'severity': i.severity, 'code': i.code, 'time': None, 'end': None,
                   'message': i.message})
    if( self.pseudo is not None ):
      for i in self.pseudo.issues:
        rows.append({'source': 'pseudo', 'severity': i.severity, 'code': i.code,
                     'time': i.time if (i.time and i.time>0) else None, 'end': None, 'message': i.message})
    if( self.analysis is not None ):
      src = 'pseudo-wave' if self.pseudo is not None else 'waveform'
      for v in self.analysis.violations:
        rows.append({'source': src, 'severity': v.severity, 'code': v.code,
                     'time': v.start if v.code!='SIGNAL_NOT_FOUND' else None, 'end': v.end, 'message': v.message})
    for e in self.errors:
      if( '\n' not in e ):
        rows.append({'source': 'load', 'severity': 'error', 'code': 'LOAD_ERROR', 'time': None, 'end': None,
                     'message': e})
    for e in self.wave_notes:
      rows.append({'source': 'load', 'severity': 'warning', 'code': 'WAVE_CONVERT', 'time': None, 'end': None,
                   'message': e})
    return rows

  def summary( self ):
    pi = self.pi
    lines = ['UPF        : %s (engine: %s, files: %d)' % (display_path(pi.top_file), pi.backend, len(pi.files)),
             'domains    : %d  switches: %d  isolation: %d  retention: %d  level shifters: %d  PST: %d'
             % (len(pi.domains), len(pi.switches), len(pi.isolations), len(pi.retentions), len(pi.level_shifters),
                len(pi.psts))]
    if( self.design is not None ):
      lines.append('RTL        : top %s, %d instances (%s)' % (self.design.top.module, len(self.design.nodes()),
                                                             self.design.backend))
    if( self.pseudo is not None ):
      ps = self.pseudo
      lines.append('waveform   : PSEUDO (generated from UPF%s, no simulation), scenario %s, %d commands, end %s'
                   % (' + RTL' if self.design is not None else '', display_path(ps.scenario_name) or 'auto',
                      sum(1 for x in ps.steps if x.level==0), self.fmt_time(self.end_time())))
    elif( self.wave is not None ):
      lines.append('waveform   : %s (%s, %s), end %s' % (display_path(self.cfg.wave), self.wave.format, self.wave.reader,
                                                        self.fmt_time(self.end_time())))
      if( self.wave.converted is not None ):
        lines.append('converted  : %s (%s)' % (display_path(self.wave.converted.vcd),
                                               'converted before' if self.wave.converted.cached else 'converted now'))
    if( self.analysis is not None ):
      r = self.analysis.resolver
      lines.append('wave scope : %s (%s, %d/%d UPF signals found)'
                   % (r.top or '<root>', 'pseudo' if self.pseudo is not None else ('auto' if r.top_auto else 'given'),
                      len(self.analysis.resolved), len(self.analysis.logic_refs)))
      st, tr = self.coverage
      if( st or tr ):
        lines.append('coverage   : %s' % coverage_summary(st, tr))
    return '\n'.join(lines)
