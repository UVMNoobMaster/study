"""Supply network resolution.

``connect_supply_net`` joins supply nets and supply ports (also ports of
power switches and of sub-scopes loaded with ``load_upf -scope``).  The
connected components ("supply groups") are what actually carry a voltage.
A group is driven either by a power switch output port, or by a top-level
supply input port (always on unless mapped to a waveform signal).
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SupplyGroup:
  gid: str
  nets: list = field(default_factory=list)
  ports: list = field(default_factory=list)
  driver_switch: str = ''
  sources: list = field(default_factory=list)
  states: dict = field(default_factory=dict)
  nominal: Optional[float] = None

  @property
  def can_be_off( self ):
    return bool(self.driver_switch) or any(v is None for v in self.states.values())


class SupplyNetwork:

  def __init__( self, pi ):
    self.pi = pi
    self._parent = {}
    for net in pi.supply_nets:
      self._add('net:' + net)
    for port in pi.supply_ports:
      self._add('port:' + port)
    for net, port in pi.connections:
      self._add('net:' + net)
      self._add('port:' + port)
      self._union('net:' + net, 'port:' + port)
    self.groups = {}
    self._node_group = {}
    self._build_groups()

  # ----- union find ---------------------------------------------------------
  def _add( self, node ):
    if( node not in self._parent ):
      self._parent[node] = node

  def _find( self, node ):
    root = node
    while( self._parent[root]!=root ):
      root = self._parent[root]
    while( self._parent[node]!=root ):
      nxt = self._parent[node]
      self._parent[node] = root
      node = nxt
    return root

  def _union( self, a, b ):
    ra = self._find(a)
    rb = self._find(b)
    if( ra!=rb ):
      self._parent[rb] = ra

  # ----- groups ----------------------------------------------------------------
  def _build_groups( self ):
    members = {}
    for node in self._parent:
      members.setdefault(self._find(node), []).append(node)
    for root, nodes in members.items():
      nets = [n[4:] for n in nodes if n.startswith('net:')]
      ports = [n[5:] for n in nodes if n.startswith('port:')]
      gid = self._representative(nets, ports)
      grp = SupplyGroup(gid, sorted(nets, key=_depth), sorted(ports, key=_depth))
      for p in ports:
        port = self.pi.supply_ports.get(p)
        if( port is None ):
          continue
        if( port.owner_switch and port.direction=='out' ):
          grp.driver_switch = port.owner_switch
        is_source = (not port.owner_switch) and '/' not in p.replace('#net', '') and port.direction in ('in', '', 'inout')
        if( is_source ):
          grp.sources.append(p)
        for sname, volt in port.states.items():
          grp.states.setdefault(sname, volt)
      volts = [v for v in grp.states.values() if v is not None]
      grp.nominal = max(volts) if volts else None
      self.groups[gid] = grp
      for n in nodes:
        self._node_group[n] = gid
    for grp in self.groups.values():
      if( grp.nominal is None and grp.driver_switch ):
        sw = self.pi.switches.get(grp.driver_switch)
        if( sw is not None ):
          for net in sw.input_ports.values():
            src = self.group_of_net(net)
            if( src is not None and src.nominal is not None ):
              grp.nominal = src.nominal
              break

  def _representative( self, nets, ports ):
    if( nets ):
      explicit = [n for n in nets if n in self.pi.supply_nets and not self.pi.supply_nets[n].implicit]
      pool = explicit or nets
      order = list(self.pi.supply_nets.keys())
      return sorted(pool, key=lambda n: (_depth(n), order.index(n) if n in order else 1 << 20))[0]
    return sorted(ports, key=_depth)[0] if ports else '?'

  def group_of_net( self, net ):
    gid = self._node_group.get('net:' + net)
    if( gid is None ):
      gid = self._node_group.get('port:' + net)
    return self.groups.get(gid) if gid else None

  def group_of_port( self, port ):
    gid = self._node_group.get('port:' + port)
    return self.groups.get(gid) if gid else None

  # ----- domain helpers ----------------------------------------------------------
  def supply_set_nets( self, ss_name ):
    ss = self.pi.supply_sets.get(ss_name)
    if( ss is None ):
      return {}
    return dict(ss.functions)

  def domain_nets( self, dom ):
    """(power_net, ground_net) of a domain's primary supply."""
    funcs = self.supply_set_nets(dom.supply.get('primary', ''))
    power = funcs.get('power') or dom.primary_power_net
    ground = funcs.get('ground') or dom.primary_ground_net
    return power, ground

  def domain_power_group( self, dom ):
    power, _ = self.domain_nets(dom)
    return self.group_of_net(power) if power else None

  def domain_voltage( self, dom ):
    grp = self.domain_power_group(dom)
    return grp.nominal if grp is not None else None

  def domain_switchable( self, dom ):
    grp = self.domain_power_group(dom)
    if( grp is None ):
      return False
    return grp.can_be_off

  def domain_switch( self, dom ):
    grp = self.domain_power_group(dom)
    if( grp is not None and grp.driver_switch ):
      return grp.driver_switch
    sws = self.pi.switches_of(dom.name)
    return sws[0].name if sws else ''


def _depth( name ):
  return name.count('/')
