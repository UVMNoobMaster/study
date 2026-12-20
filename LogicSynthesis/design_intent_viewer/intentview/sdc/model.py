"""SDC data model (what the constraint commands set up).

Times are kept in nanoseconds (``set_units -time`` is applied while building).
Objects are tagged strings from the queries (``port:din``, ``clock:CLK_SYS``)
or plain names that the builder resolved.
"""

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

from ..upf.model import CmdTrace, SourceLoc  # noqa: F401  (shared trace / location types)


@dataclass
class Clock:
  name: str
  period: Optional[float] = None
  waveform: list = field(default_factory=list)      # edge times in one period: rise, fall, rise, fall ...
  sources: list = field(default_factory=list)       # tagged objects (empty = virtual clock)
  add: bool = False
  generated: bool = False
  master_source: str = ''                           # -source object (tagged)
  master_clock: str = ''                            # -master_clock or inferred
  divide_by: Optional[int] = None
  multiply_by: Optional[int] = None
  duty_cycle: Optional[float] = None
  invert: bool = False
  edges: Optional[list] = None
  edge_shift: Optional[list] = None
  combinational: bool = False
  comment: str = ''
  idx: int = -1                                     # trace of the definition
  removed_by: Optional[int] = None                  # trace that deleted / redefined the clock
  lost_sources: dict = field(default_factory=dict)  # source -> trace idx of the clock that took it
  propagated: Optional[int] = None                  # trace idx of set_propagated_clock
  uncertainty: dict = field(default_factory=dict)   # 'setup' / 'hold' -> (value, trace idx)
  latency: dict = field(default_factory=dict)       # 'source' / 'network' -> (value, trace idx)
  transition: Optional[tuple] = None                # (value, trace idx)
  derive_error: str = ''

  @property
  def virtual( self ):
    return not self.sources and not self.generated

  @property
  def alive( self ):
    return self.removed_by is None

  def describe( self ):
    if( self.generated ):
      parts = ['generated from %s' % (self.master_clock or self.master_source.split(':', 1)[-1] or '?')]
      if( self.divide_by ):
        parts.append('/ %d' % self.divide_by)
      if( self.multiply_by ):
        parts.append('x %d' % self.multiply_by)
      if( self.edges ):
        parts.append('edges {%s}' % ' '.join(str(e) for e in self.edges))
      if( self.combinational ):
        parts.append('combinational')
      if( self.invert ):
        parts.append('inverted')
      return ' '.join(parts)
    if( self.virtual ):
      return 'virtual'
    return 'primary'


@dataclass
class IOEntry:
  """Input / output delays of one port relative to one (clock, clock edge, reference pin)."""
  port: str
  kind: str                                        # input | output
  clock: str = ''
  clock_fall: bool = False
  ref_pin: str = ''
  slots: dict = field(default_factory=dict)        # (max|min, rise|fall) -> (value, trace idx)
  idxs: list = field(default_factory=list)
  removed_by: Optional[int] = None
  network_latency_included: bool = False
  source_latency_included: bool = False

  @property
  def key( self ):
    return (self.clock, self.clock_fall, self.ref_pin)

  def value( self, minmax='max', rf='rise' ):
    v = self.slots.get((minmax, rf))
    if( v is None ):
      other = 'min' if minmax=='max' else 'max'
      v = self.slots.get((other, rf))
    if( v is None ):
      v = self.slots.get((minmax, 'fall' if rf=='rise' else 'rise'))
    return v[0] if v is not None else None

  def text( self ):
    mx = self.value('max')
    mn = self.value('min')
    if( mx is None and mn is None ):
      return '-'
    if( mx==mn ):
      val = '%g' % mx
    else:
      val = '%s/%s' % ('%g' % mx if mx is not None else '-', '%g' % mn if mn is not None else '-')
    edge = ' fall' if self.clock_fall else ''
    return '%s @%s%s' % (val, self.clock or '(no clock)', edge)


@dataclass
class TimingException:
  kind: str                                        # false_path | multicycle | max_delay | min_delay
  idx: int = -1
  value: Optional[float] = None                    # multiplier / delay
  setup: bool = True
  hold: bool = True
  start: bool = False                              # -start (MCP)
  end: bool = False                                # -end (MCP)
  froms: list = field(default_factory=list)
  tos: list = field(default_factory=list)
  throughs: list = field(default_factory=list)     # list of lists
  from_edge: str = ''                              # rise | fall (-rise_from / -fall_from)
  to_edge: str = ''
  rise: bool = False
  fall: bool = False
  comment: str = ''
  options: list = field(default_factory=list)      # original options (for display)

  def label( self ):
    if( self.kind=='false_path' ):
      return 'FP'
    if( self.kind=='multicycle' ):
      return 'MCP %s%s' % ('%g' % self.value if self.value is not None else '?',
                           ' -hold' if (self.hold and not self.setup) else '')
    if( self.kind=='max_delay' ):
      return 'MAX %g' % (self.value or 0)
    return 'MIN %g' % (self.value or 0)

  def checks( self ):
    out = []
    if( self.setup ):
      out.append('setup')
    if( self.hold ):
      out.append('hold')
    return out


@dataclass
class ClockGroups:
  name: str
  kind: str                                        # asynchronous | logically_exclusive | physically_exclusive
  groups: list = field(default_factory=list)       # list of lists of clock names
  idx: int = -1
  allow_paths: bool = False

  def separates( self, a, b ):
    ga = [i for i, g in enumerate(self.groups) if a in g]
    gb = [i for i, g in enumerate(self.groups) if b in g]
    if( not ga or not gb ):
      if( len(self.groups)==1 ):
        # one group: its clocks are exclusive with every other clock
        return (bool(ga)!=bool(gb))
      return False
    return all(x!=y for x in ga for y in gb)


@dataclass
class CaseAnalysis:
  value: str
  objects: list = field(default_factory=list)
  idx: int = -1


@dataclass
class DisableTiming:
  objects: list = field(default_factory=list)
  from_pin: str = ''
  to_pin: str = ''
  idx: int = -1


@dataclass
class QueryInfo:
  idx: int                                         # trace index of the command that used it (or -1)
  name: str
  kind: str
  patterns: list
  count: int
  unmatched: list
  quiet: bool
  file: str
  line: int


@dataclass
class SdcMessage:
  severity: str
  text: str
  loc: SourceLoc = field(default_factory=SourceLoc)
  code: str = ''


@dataclass
class SdcIntent:
  files: list = field(default_factory=list)
  backend: str = ''
  top: str = ''
  trace: list = field(default_factory=list)        # CmdTrace (kind CMD / UNKNOWN / ERROR / PUTS)
  tcl_vars: OrderedDict = field(default_factory=OrderedDict)
  variables: dict = field(default_factory=dict)
  clocks: OrderedDict = field(default_factory=OrderedDict)   # name -> Clock (also removed ones)
  clock_history: list = field(default_factory=list)          # every Clock object ever created
  io: OrderedDict = field(default_factory=OrderedDict)       # port -> [IOEntry] (also removed ones)
  exceptions: list = field(default_factory=list)
  groups: list = field(default_factory=list)
  cases: list = field(default_factory=list)
  disables: list = field(default_factory=list)
  props: OrderedDict = field(default_factory=OrderedDict)    # (kind, name) -> {command: (text, trace idx)}
  design_props: OrderedDict = field(default_factory=OrderedDict)   # command -> (text, trace idx)
  queries: list = field(default_factory=list)
  messages: list = field(default_factory=list)
  time_scale: float = 1.0                          # set_units -time -> ns
  scopes: list = field(default_factory=list)       # current_instance changes

  def live_clocks( self ):
    return [c for c in self.clocks.values() if c.alive]

  def clock( self, name ):
    c = self.clocks.get(name)
    return c if (c is not None and c.alive) else None

  def io_entries( self, port, kind=None, alive=True ):
    out = []
    for e in self.io.get(port, []):
      if( alive and e.removed_by is not None ):
        continue
      if( kind is not None and e.kind!=kind ):
        continue
      out.append(e)
    return out

  def msg( self, severity, text, file='', line=0, code='' ):
    self.messages.append(SdcMessage(severity, text, SourceLoc(file, line), code))
