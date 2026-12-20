"""Power intent data model (subset of IEEE 1801 objects).

Naming convention
-----------------
* Hierarchical design paths use '/' and are relative to the design top
  (``''`` is the design top itself, ``u_dsp_core/u_mac`` a sub-instance).
* UPF objects created in a non-top scope are qualified with that scope:
  ``u_dsp_core/PD_DSP``.  Strategy keys are ``<domain>:<strategy>``.
* Supply set handles of a domain are named ``<domain>.<handle>``
  (``PD_CPU.primary``).
"""

from collections import OrderedDict, Counter
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SourceLoc:
  file: str = ''
  line: int = 0

  def short( self ):
    if( not self.file ):
      return ''
    parts = self.file.replace('\\', '/').split('/')
    return '%s:%d' % ('/'.join(parts[-2:]), self.line)


@dataclass
class SupplyPort:
  name: str
  scope: str = ''
  direction: str = 'in'
  domain: str = ''
  owner_switch: str = ''
  states: dict = field(default_factory=OrderedDict)  # state -> voltage(float) or None(off)
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class SupplyNet:
  name: str
  scope: str = ''
  domain: str = ''
  ports: list = field(default_factory=list)
  implicit: bool = False
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class SupplySet:
  name: str
  scope: str = ''
  functions: dict = field(default_factory=OrderedDict)  # power/ground/nwell/pwell -> net
  implicit: bool = False
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class PowerDomain:
  name: str
  scope: str = ''
  elements: list = field(default_factory=list)
  include_scope: bool = False
  exclude_elements: list = field(default_factory=list)
  supply: dict = field(default_factory=OrderedDict)  # handle -> supply set name
  primary_power_net: str = ''
  primary_ground_net: str = ''
  loc: SourceLoc = field(default_factory=SourceLoc)

  def roots( self ):
    """Instance paths that are the roots of this domain's extent."""
    out = []
    if( self.include_scope ):
      out.append(self.scope)
    for e in self.elements:
      if( e not in out ):
        out.append(e)
    return out

  @property
  def short_name( self ):
    return self.name.split('/')[-1]


@dataclass
class SwitchState:
  name: str
  port: str = ''
  expr: str = ''


@dataclass
class PowerSwitch:
  name: str
  scope: str = ''
  domain: str = ''
  output_port: str = ''
  output_net: str = ''
  input_ports: dict = field(default_factory=OrderedDict)    # port -> supply net
  control_ports: dict = field(default_factory=OrderedDict)  # port -> logic path
  ack_ports: list = field(default_factory=list)             # (port, logic path, expr)
  ack_delays: dict = field(default_factory=dict)
  on_states: list = field(default_factory=list)
  off_states: list = field(default_factory=list)
  partial_states: list = field(default_factory=list)
  error_states: list = field(default_factory=list)
  supply_set: str = ''
  lib_cells: list = field(default_factory=list)
  loc: SourceLoc = field(default_factory=SourceLoc)

  @property
  def short_name( self ):
    return self.name.split('/')[-1]


@dataclass
class IsolationStrategy:
  name: str
  domain: str
  scope: str = ''
  elements: list = field(default_factory=list)
  exclude_elements: list = field(default_factory=list)
  applies_to: str = 'both'
  applies_to_given: bool = False
  clamp_value: str = ''
  signals: list = field(default_factory=list)   # logic paths
  senses: list = field(default_factory=list)    # high/low per signal
  location: str = 'self'
  location_given: bool = False
  power_net: str = ''
  ground_net: str = ''
  supply_set: str = ''
  source: str = ''
  sink: str = ''
  diff_supply_only: bool = False
  no_isolation: bool = False
  lib_cells: list = field(default_factory=list)
  loc: SourceLoc = field(default_factory=SourceLoc)

  @property
  def key( self ):
    return '%s:%s' % (self.domain, self.name)

  @property
  def signal( self ):
    return self.signals[0] if self.signals else ''

  @property
  def sense( self ):
    return self.senses[0] if self.senses else 'high'


@dataclass
class RetentionStrategy:
  name: str
  domain: str
  scope: str = ''
  elements: list = field(default_factory=list)
  exclude_elements: list = field(default_factory=list)
  save_signal: str = ''
  save_sense: str = 'high'
  restore_signal: str = ''
  restore_sense: str = 'high'
  power_net: str = ''
  ground_net: str = ''
  supply_set: str = ''
  no_retention: bool = False
  lib_cells: list = field(default_factory=list)
  loc: SourceLoc = field(default_factory=SourceLoc)

  @property
  def key( self ):
    return '%s:%s' % (self.domain, self.name)


@dataclass
class LevelShifterStrategy:
  name: str
  domain: str
  scope: str = ''
  elements: list = field(default_factory=list)
  exclude_elements: list = field(default_factory=list)
  applies_to: str = 'both'
  rule: str = 'both'
  location: str = 'self'
  threshold: Optional[float] = None
  no_shift: bool = False
  force_shift: bool = False
  source: str = ''
  sink: str = ''
  input_supply_set: str = ''
  output_supply_set: str = ''
  lib_cells: list = field(default_factory=list)
  loc: SourceLoc = field(default_factory=SourceLoc)

  @property
  def key( self ):
    return '%s:%s' % (self.domain, self.name)


@dataclass
class Pst:
  name: str
  scope: str = ''
  supplies: list = field(default_factory=list)       # supply net / port names
  states: dict = field(default_factory=OrderedDict)  # state -> [port state per supply]
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class PowerStateDef:
  obj: str
  obj_kind: str
  name: str
  scope: str = ''
  supply_expr: str = ''
  logic_expr: str = ''
  simstate: str = ''
  legal: bool = True
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class StateTransition:
  """describe_state_transition (UPF 2.x) / add_state_transition (UPF 3.x).

  ``pairs`` holds (from_state, to_state) tuples; '*' matches any state.
  """
  name: str
  obj: str
  pairs: list = field(default_factory=list)
  legal: bool = True
  loc: SourceLoc = field(default_factory=SourceLoc)

  def matches( self, a, b ):
    for f, t in self.pairs:
      if( f in ('*', a) and t in ('*', b) ):
        return True
    return False


@dataclass
class UpfMessage:
  severity: str
  text: str
  loc: SourceLoc = field(default_factory=SourceLoc)


@dataclass
class CmdTrace:
  """One evaluated UPF-level event and what it did to the power intent.

  kind    : CMD | UNKNOWN | ERROR | PUTS
  touched : (role, kind, key) tuples; role is create | update | set | use
  modeled : False when upfview does not interpret the command (it is only counted)
  failed  : text of the exception when the arguments could not be interpreted
  """
  idx: int
  kind: str
  name: str
  file: str
  line: int
  args: list = field(default_factory=list)
  scope: str = ''
  touched: list = field(default_factory=list)
  messages: list = field(default_factory=list)   # (severity, text)
  modeled: bool = True
  failed: str = ''

  def touch( self, role, kind, key ):
    item = (role, kind, key)
    if( item not in self.touched ):
      self.touched.append(item)


@dataclass
class PowerIntent:
  top_file: str = ''
  backend: str = ''
  upf_version: str = ''
  design_top: str = ''
  files: list = field(default_factory=list)
  supply_ports: dict = field(default_factory=OrderedDict)
  supply_nets: dict = field(default_factory=OrderedDict)
  supply_sets: dict = field(default_factory=OrderedDict)
  domains: dict = field(default_factory=OrderedDict)
  switches: dict = field(default_factory=OrderedDict)
  isolations: dict = field(default_factory=OrderedDict)
  retentions: dict = field(default_factory=OrderedDict)
  level_shifters: dict = field(default_factory=OrderedDict)
  psts: dict = field(default_factory=OrderedDict)
  power_states: list = field(default_factory=list)
  transitions: list = field(default_factory=list)   # StateTransition
  connections: list = field(default_factory=list)   # (net, port)
  logic_ports: dict = field(default_factory=OrderedDict)
  messages: list = field(default_factory=list)
  command_count: Counter = field(default_factory=Counter)
  ignored: Counter = field(default_factory=Counter)
  trace: list = field(default_factory=list)          # CmdTrace, in evaluation order
  variables: dict = field(default_factory=dict)      # Tcl variables given from outside (--upf-var)
  tcl_vars: dict = field(default_factory=OrderedDict) # global scalar Tcl variables at the end of the UPF

  # ----- convenience ---------------------------------------------------------
  def strategies_of( self, domain ):
    isos = [s for s in self.isolations.values() if s.domain==domain]
    rets = [s for s in self.retentions.values() if s.domain==domain]
    lss = [s for s in self.level_shifters.values() if s.domain==domain]
    return isos, rets, lss

  def switches_of( self, domain ):
    return [s for s in self.switches.values() if s.domain==domain]

  def logic_references( self ):
    """All logic signal paths referenced by the power intent: path -> [usage]."""
    refs = OrderedDict()

    def add( path, usage ):
      if( path ):
        refs.setdefault(path, [])
        if( usage not in refs[path] ):
          refs[path].append(usage)

    for sw in self.switches.values():
      for port, path in sw.control_ports.items():
        add(path, 'switch %s control %s' % (sw.short_name, port))
      for port, path, _ in sw.ack_ports:
        add(path, 'switch %s ack %s' % (sw.short_name, port))
    for iso in self.isolations.values():
      for sig in iso.signals:
        add(sig, 'isolation %s' % iso.name)
    for ret in self.retentions.values():
      add(ret.save_signal, 'retention %s save' % ret.name)
      add(ret.restore_signal, 'retention %s restore' % ret.name)
    return refs
