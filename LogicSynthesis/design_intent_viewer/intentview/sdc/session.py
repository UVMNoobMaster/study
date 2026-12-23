"""A loaded SDC viewing session: SDC files + RTL (+ optional waveform)."""

import json
import os
import traceback

from ..design import load_design
from ..session import display_path, parse_time  # noqa: F401
from ..wave import cadence, format_time, open_wave
from .analysis import SdcAnalysis
from .builder import build_sdc
from .objects import ObjectDB
from .rtlgraph import TimingGraph, scan_modules
from ..schematic.build import geo_cache_put, max_depth, visible_instances
from .schematic import SdcPlan, SdcScopeView, clock_colors
from .tcleval import evaluate_sdc


class SdcConfig:
  """Session settings (also stored as JSON)."""

  FIELDS = ['sdc', 'rtl', 'filelist', 'top', 'defines', 'incdirs', 'wave', 'wave_scope', 'signal_map',
            'sdc_vars', 'sdc_backend', 'rtl_backend', 'wave_reader', 'sdc_search_path', 'bundle_buses',
            'align_ideal', 'wave_convert']
  PATHS = ('wave',)
  PATH_LISTS = ('sdc', 'rtl', 'filelist', 'incdirs', 'sdc_search_path')

  def __init__( self, **kw ):
    self.sdc = []
    self.rtl = []
    self.filelist = []
    self.top = ''
    self.defines = {}
    self.incdirs = []
    self.wave = ''
    self.wave_scope = 'auto'
    self.signal_map = {}
    self.sdc_vars = {}
    self.sdc_backend = 'auto'
    self.rtl_backend = 'auto'
    self.wave_reader = 'auto'
    self.sdc_search_path = []
    self.bundle_buses = True
    self.align_ideal = False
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

    for key in cls.PATHS:
      if( data.get(key) ):
        data[key] = rel(data[key])
    for key in cls.PATH_LISTS:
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
      if( k in self.PATHS and v ):
        v = rel(v)
      elif( k in self.PATH_LISTS and v ):
        v = [rel(x) for x in v]
      data[k] = v
    with open(path, 'w', encoding='utf-8') as fh:
      json.dump(data, fh, indent=2)


class SdcSession:

  def __init__( self, config ):
    self.cfg = config
    self.design = None
    self.modules = {}
    self.graph = None
    self.db = None
    self.si = None
    self.wave = None
    self.analysis = None
    self.plan = None
    self.colors = {}
    self.errors = []
    self.wave_error = ''          # the whole message when the waveform could not be read (how to fix it)
    self.wave_notes = []          # warnings of the waveform conversion (Cadence SHM / VWDB)
    self.rtl_messages = []
    self._geo_cache = {}
    self._effect = None

  @property
  def fs_per_tick( self ):
    return self.analysis.fs_per_tick if self.analysis is not None else 1000

  def fmt_time( self, t, digits=3 ):
    return format_time(t, self.fs_per_tick, digits)

  def end_time( self ):
    return self.analysis.end_time if self.analysis is not None else 1

  def load( self, progress=None ):
    cfg = self.cfg
    say = progress or (lambda m: None)
    if( not cfg.sdc ):
      raise ValueError('no SDC file given')
    for f in cfg.sdc:
      if( not os.path.isfile(f) ):
        raise FileNotFoundError('SDC file not found: %s' % f)
    if( cfg.rtl or cfg.filelist ):
      say('reading RTL ...')
      self.design = load_design(cfg.rtl, cfg.filelist, cfg.top or None, cfg.defines, cfg.incdirs, cfg.rtl_backend)
      self.rtl_messages = list(self.design.messages)
      if( self.design.top is None ):
        self.errors.append('RTL: no top module found (%s)' % '; '.join(self.design.messages[:3]))
        self.design = None
    if( self.design is not None ):
      say('scanning registers and logic ...')
      self.modules, msgs = scan_modules(self.design.files, cfg.defines, cfg.incdirs)
      self.rtl_messages.extend(msgs)
      self.graph = TimingGraph(self.design, self.modules)
      self.db = ObjectDB(self.design, self.graph)
    else:
      from ..design.model import DesignDB, InstNode
      self.design_stub = DesignDB(InstNode('(no RTL)', '(no RTL)'))
      self.design_stub.reindex()
      self.graph = TimingGraph(self.design_stub, {})
      self.db = ObjectDB()
      self.errors.append('no RTL given: object names in the SDC cannot be checked, no paths are analysed')
    say('evaluating SDC ...')
    records, backend = evaluate_sdc(cfg.sdc, self.db, cfg.sdc_backend, cfg.sdc_search_path, cfg.sdc_vars)
    self.si = build_sdc(records, cfg.sdc, backend, self.db, cfg.sdc_vars)
    if( cfg.wave ):
      say('opening waveform ...')
      bad = cadence.check_settings(cfg.wave_convert)
      if( bad ):
        self.wave_notes.append('wave_convert: unknown key(s) %s (use %s)'
                               % (', '.join(bad), ', '.join(cadence.SETTING_KEYS)))
      try:
        self.wave = open_wave(cfg.wave, cfg.wave_reader, say, cfg.wave_convert)
        self.wave_notes += ['waveform: %s' % w for w in self.wave.warnings]
      except Exception as exc:
        self.wave_error = str(exc)
        self.errors.append('waveform: %s' % self.wave_error.split('\n', 1)[0])
        self.wave = None
    self.analyze(say)
    return self

  def analyze( self, progress=None ):
    say = progress or (lambda m: None)
    say('analysing clocks, paths and exceptions ...')
    design = self.design if self.design is not None else getattr(self, 'design_stub', None)
    try:
      self.analysis = SdcAnalysis(self.si, self.db, self.graph, design, self.wave,
                                  None if self.cfg.wave_scope in ('', 'auto') else self.cfg.wave_scope,
                                  self.cfg.signal_map)
      self.analysis.align_ideal = bool(self.cfg.align_ideal)
      self.analysis.run()
    except Exception:
      self.errors.append('analysis failed:\n' + traceback.format_exc())
      raise
    self.colors = clock_colors(self.si.live_clocks())
    for tk in self.analysis.tracks.values():
      ck = tk.meta.get('clock')
      if( ck in self.colors ):
        tk.meta['color'] = self.colors[ck][0]
        ckobj = self.si.clock(ck)
        tk.meta['dashed'] = bool(ckobj is not None and ckobj.virtual)
    self.plan = SdcPlan(self.analysis, self.colors)
    self._geo_cache = {}
    self._effect = None

  # ----- views ---------------------------------------------------------------------------------------
  def scope_paths( self ):
    if( self.design is None ):
      return []
    return [n.path for n in self.design.top.walk() if n.children or not n.path]

  def scope_geometry( self, path, expansion=None ):
    """Block diagram of one scope; expansion (schematic.build.Expansion): how deep the hierarchy is drawn."""
    exp = expansion if (expansion is not None and not expansion.is_default()) else None
    key = path if exp is None else ('exp', path, exp.key(path))
    if( key not in self._geo_cache ):
      view = SdcScopeView(self.design, self.plan, path, self.cfg.bundle_buses, exp)
      geo_cache_put(self._geo_cache, key, view.geometry(), exp is not None)
    return self._geo_cache[key]

  def max_depth( self, path ):
    """Deepest useful hierarchy depth of the block diagram of path (1 = only its children)."""
    return max_depth(self.design.find(path)) if self.design is not None else 1

  def visible_instances( self, path, expansion ):
    return visible_instances(self.design.find(path), expansion) if self.design is not None else 0

  def state_at( self, t ):
    return {'__time_label': ''}

  def effect( self ):
    if( self._effect is None ):
      from .effect import SdcEffectReport
      self._effect = SdcEffectReport(self)
    return self._effect

  # ----- findings / summary ------------------------------------------------------------------------------
  def all_issues( self ):
    rows = []
    an = self.analysis
    for f in an.findings:
      rows.append({'source': 'waveform' if f.start is not None else 'SDC', 'severity': f.severity, 'code': f.code,
                   'time': f.start, 'end': f.end, 'message': f.message + ('  -> ' + f.hint if f.hint else ''),
                   'idx': f.idx, 'file': f.loc[0] if f.loc else '', 'line': f.loc[1] if f.loc else 0})
    for e in self.errors:
      if( '\n' not in e ):
        rows.append({'source': 'load', 'severity': 'warning', 'code': 'LOAD', 'time': None, 'end': None,
                     'message': e, 'idx': -1, 'file': '', 'line': 0})
    for e in self.wave_notes:
      rows.append({'source': 'load', 'severity': 'warning', 'code': 'WAVE_CONVERT', 'time': None, 'end': None,
                   'message': e, 'idx': -1, 'file': '', 'line': 0})
    return rows

  def summary( self ):
    si = self.si
    an = self.analysis
    lines = ['SDC        : %s (engine: %s)' % (', '.join(display_path(f) for f in self.cfg.sdc), si.backend)]
    if( self.design is not None ):
      lines.append('RTL        : top %s, %d instances, %d registers (%s)' % (self.design.top.module,
                                                                          len(self.design.nodes()), len(self.graph.regs),
                                                                          self.design.backend))
    lines.append('clocks     : %s' % ', '.join('%s %s%s' % (c.name, '%g ns' % c.period if c.period else '?',
                                                           ' (gen)' if c.generated else (' (virtual)' if c.virtual else ''))
                                              for c in si.live_clocks()))
    lines.append('constraints: %d I/O delay ports, %d exceptions, %d clock groups, %d case analysis'
                 % (sum(1 for v in si.io.values() if any(e.removed_by is None for e in v)), len(si.exceptions),
                    len(si.groups), len(si.cases)))
    counts = an.summary_counts()
    lines.append('paths      : %d (%s), %d disabled by case analysis' % (
      len(an.timings), ', '.join('%s %d' % kv for kv in counts.items()), len(an.disabled)))
    if( self.wave is not None ):
      lines.append('waveform   : %s (%s, %s), end %s' % (display_path(self.cfg.wave), self.wave.format, self.wave.reader,
                                                       self.fmt_time(self.end_time())))
      if( self.wave.converted is not None ):
        lines.append('converted  : %s (%s)' % (display_path(self.wave.converted.vcd),
                                               'converted before' if self.wave.converted.cached else 'converted now'))
    rows = self.all_issues()
    lines.append('findings   : %d error(s), %d warning(s), %d info' % (
      sum(1 for r in rows if r['severity']=='error'), sum(1 for r in rows if r['severity']=='warning'),
      sum(1 for r in rows if r['severity']=='info')))
    return '\n'.join(lines)
