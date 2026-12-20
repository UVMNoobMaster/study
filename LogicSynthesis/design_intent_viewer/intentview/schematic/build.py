"""Build layout input (nodes / nets / decorations) for schematic views.

* scope view    : one hierarchy level (children of an instance), ports on
                  the frame, isolation / level shifter cells on the domain
                  boundary ports, retention / power switch badges
* power network : supply ports -> power switches -> power domains
"""

import re
from collections import OrderedDict

from .layout import Decoration, LNet, LNode, LPin, layout

_CLK_RE = re.compile(r'(^|_)(clk|clock|ck)(_|\d|$)|clk', re.I)
_RST_RE = re.compile(r'(^|_)(rst|reset|res|por)(_|n|b|\d|$)', re.I)

BUS_PROTOCOLS = OrderedDict([
  ('AXI', ['awid', 'awaddr', 'awlen', 'awsize', 'awburst', 'awlock', 'awcache', 'awprot', 'awqos',
           'awregion', 'awuser', 'awvalid', 'awready', 'wid', 'wdata', 'wstrb', 'wlast', 'wuser', 'wvalid',
           'wready', 'bid', 'bresp', 'buser', 'bvalid', 'bready', 'arid', 'araddr', 'arlen', 'arsize',
           'arburst', 'arlock', 'arcache', 'arprot', 'arqos', 'arregion', 'aruser', 'arvalid', 'arready',
           'rid', 'rdata', 'rresp', 'rlast', 'ruser', 'rvalid', 'rready']),
  ('AHB', ['haddr', 'htrans', 'hwrite', 'hsize', 'hburst', 'hprot', 'hwdata', 'hrdata', 'hready',
           'hreadyout', 'hresp', 'hsel', 'hmastlock', 'hnonsec', 'hexcl', 'hmaster', 'hexokay', 'hwstrb']),
  ('APB', ['psel', 'penable', 'pwrite', 'paddr', 'pwdata', 'prdata', 'pready', 'pslverr', 'pprot',
           'pstrb', 'pwakeup', 'pnse']),
])


def net_kind( name, width ):
  if( _CLK_RE.search(name) ):
    return 'clock'
  if( _RST_RE.search(name) ):
    return 'reset'
  if( width is not None and width>1 ):
    return 'data'
  return 'other'


def _bus_of( pin_name ):
  low = pin_name.lower()
  for proto, sigs in BUS_PROTOCOLS.items():
    for s in sorted(sigs, key=len, reverse=True):
      for cand in (s, s + '_i', s + '_o', 'i_' + s, 'o_' + s):
        if( low.endswith(cand) ):
          pre_len = len(pin_name) - len(cand)
          prefix = pin_name[:pre_len].rstrip('_')
          if( cand.startswith('i_') or cand.startswith('o_') ):
            prefix = pin_name[:pre_len].rstrip('_')
          return proto, prefix
  return None, None


def _bundles( node_ports ):
  """{port name: (bundle name, proto)} for groups of >= 4 bus signals."""
  groups = OrderedDict()
  for p in node_ports:
    proto, prefix = _bus_of(p.name)
    if( proto is None ):
      continue
    groups.setdefault((prefix, proto), []).append(p)
  out = {}
  for (prefix, proto), members in groups.items():
    if( len(members)>=4 ):
      bname = '%s[%s]' % (prefix, proto) if prefix else proto
      for p in members:
        out[p.name] = (bname, proto)
  return out


def _short_usage( usage ):
  items = []
  for u in usage:
    parts = u.split()
    if( parts[0]=='switch' and len(parts)>=3 ):
      items.append('%s %s' % (parts[1], parts[2]))
    elif( parts[0]=='isolation' ):
      items.append(parts[1])
    elif( parts[0]=='retention' and len(parts)>=3 ):
      items.append('%s %s' % (parts[1], parts[2]))
    else:
      items.append(u)
  text = ', '.join(items)
  return text if len(text)<=40 else text[:38] + '..'


class ScopeView:
  """Layout input for the children of one design scope."""

  def __init__( self, design, plan, scope_path, pi=None, network=None, bundle=True ):
    self.design = design
    self.plan = plan
    self.pi = pi
    self.network = network
    self.scope = design.find(scope_path)
    if( self.scope is None ):
      raise KeyError('scope %s not found' % scope_path)
    self.bundle = bundle
    self.nodes = []
    self.nets = []
    self.decos = []
    self.usage = pi.logic_references() if pi is not None else {}
    self._build()

  def _dom_label( self, path ):
    dname = self.plan.domain_of.get(path, '') if self.plan is not None else ''
    volt = ''
    if( self.pi is not None and self.network is not None and dname in self.pi.domains ):
      v = self.network.domain_voltage(self.pi.domains[dname])
      if( v is not None ):
        volt = ' %.2fV' % v
    return dname, dname + volt

  def _build( self ):
    scope = self.scope
    sp = scope.path
    parent_uf = {}

    def find( x ):
      parent_uf.setdefault(x, x)
      while( parent_uf[x]!=x ):
        parent_uf[x] = parent_uf[parent_uf[x]]
        x = parent_uf[x]
      return x

    for a, b in scope.aliases:
      ra = find(a)
      rb = find(b)
      if( ra!=rb ):
        parent_uf[rb] = ra
    endpoints = OrderedDict()
    width_of = {}

    def add( net, ep, width ):
      root = find(net)
      endpoints.setdefault(root, [])
      if( ep not in endpoints[root] ):
        endpoints[root].append(ep)
      if( width is not None ):
        width_of[root] = max(width_of.get(root, 0), width)

    sdom, slabel = self._dom_label(sp)
    for p in scope.ports:
      if( p.direction=='in' or p.direction=='?' or p.direction=='iface' ):
        node = LNode('in:' + p.name, p.name, 'scope_in', outputs=[LPin(p.name, p.width, p.name, {'port': p})],
                     meta={'path': sp, 'port': p, 'domain': sdom})
        add(p.name, ('drv', node.id, p.name), p.width)
      else:
        node = LNode('out:' + p.name, p.name, 'scope_out', inputs=[LPin(p.name, p.width, p.name, {'port': p})],
                     meta={'path': sp, 'port': p, 'domain': sdom})
        add(p.name, ('load', node.id, p.name), p.width)
      self.nodes.append(node)
    for child in scope.children:
      dname, dlabel = self._dom_label(child.path)
      bundles = _bundles(child.ports) if self.bundle else {}
      ins = []
      outs = []
      seen_bundle = OrderedDict()
      for p in child.ports:
        if( p.name in bundles ):
          bname, proto = bundles[p.name]
          seen_bundle.setdefault(bname, {'proto': proto, 'members': [], 'out': 0, 'in': 0})
          seen_bundle[bname]['members'].append(p)
          seen_bundle[bname]['out' if p.direction in ('out', 'inout') else 'in'] += 1
          continue
        pin = LPin(p.name, p.width, p.name, {'port': p})
        if( p.direction in ('out', 'inout') ):
          outs.append(pin)
        else:
          ins.append(pin)
      bundle_dir = {}
      for bname, info in seen_bundle.items():
        pin = LPin(bname, len(info['members']), bname, {'bundle': info['members'], 'proto': info['proto']})
        is_out = info['out']>=info['in']
        bundle_dir[bname] = 'out' if is_out else 'in'
        (outs if is_out else ins).append(pin)
      badges = self.plan.badges.get(child.path, []) if self.plan is not None else []
      title = '%s (%s)' % (child.module, child.name)
      node = LNode('i:' + child.path, title, 'inst', ins, outs, dlabel,
                   meta={'path': child.path, 'module': child.module, 'inst': child.name, 'domain': dname,
                         'badges': badges, 'has_children': bool(child.children), 'black_box': child.black_box})
      self.nodes.append(node)
      for p in child.ports:
        conn = child.conns.get(p.name)
        pin_name = bundles[p.name][0] if p.name in bundles else p.name
        if( p.name in bundles ):
          role = 'drv' if bundle_dir[pin_name]=='out' else 'load'
        else:
          role = 'drv' if p.direction in ('out', 'inout') else 'load'
        if( conn is None ):
          continue
        if( conn.const or not conn.nets ):
          if( conn.text ):
            self.nets.append(LNet('const:%s.%s' % (child.path, p.name), None, [(node.id, pin_name)] if role=='load' else [],
                                  p.width, 'other', {'stub_label': conn.text}))
          continue
        for n in conn.nets:
          add(n, (role, node.id, pin_name), p.width if p.name not in bundles else None)
      if( self.plan is not None ):
        for p in child.ports:
          pin_name = bundles[p.name][0] if p.name in bundles else p.name
          if( p.name in bundles ):
            side = bundle_dir[pin_name]
          else:
            side = 'out' if p.direction in ('out', 'inout') else 'in'
          for cell in self.plan.cells_at(child.path, p.name):
            if( cell.placement=='fanout' ):
              continue
            placement = 'outside' if cell.placement=='fanout_load' else cell.placement
            self.decos.append(Decoration(node.id, pin_name, side, placement, cell.kind, cell.label, cell))
    if( self.plan is not None ):
      for p in scope.ports:
        for cell in self.plan.cells_at(sp, p.name):
          if( cell.placement in ('fanout', 'fanout_load') ):
            continue
          nid = ('in:' if p.direction in ('in', '?', 'iface') else 'out:') + p.name
          side = 'out' if nid.startswith('in:') else 'in'
          self.decos.append(Decoration(nid, p.name, side, cell.placement, cell.kind, cell.label, cell))
    merged = OrderedDict()
    for root, eps in endpoints.items():
      drivers = [(nid, pin) for role, nid, pin in eps if role=='drv']
      loads = [(nid, pin) for role, nid, pin in eps if role=='load']
      if( len(drivers)>1 ):
        bundle_drv = [d for d in drivers if self._is_bundle_pin(d)]
        if( bundle_drv and len(bundle_drv)<len(drivers) ):
          drivers = [d for d in drivers if not self._is_bundle_pin(d)] + bundle_drv
      key = (tuple(drivers[:1]), tuple(sorted(loads)))
      is_bundle = any(self._is_bundle_pin(ep) for ep in drivers[:1] + loads)
      if( is_bundle and key in merged ):
        merged[key]['names'].append(root)
        continue
      merged[key] = {'names': [root], 'drivers': drivers, 'loads': loads, 'bundle': is_bundle}
    for key, info in merged.items():
      root = info['names'][0]
      drivers = info['drivers']
      loads = info['loads']
      width = width_of.get(root)
      usage = self._net_usage(sp, info['names'], drivers + loads)
      if( usage and not drivers ):
        tag = LNode('upf_in:' + root, '%s \u25c2 %s' % (root, _short_usage(usage)), 'upf_in',
                    outputs=[LPin(root, width, root)], meta={'usage': usage, 'net': root})
        self.nodes.append(tag)
        drivers = [(tag.id, root)]
      elif( usage and not loads ):
        tag = LNode('upf_out:' + root, '%s \u25b8 %s' % (root, _short_usage(usage)), 'upf_out',
                    inputs=[LPin(root, width, root)], meta={'usage': usage, 'net': root})
        self.nodes.append(tag)
        loads = [(tag.id, root)]
      if( info['bundle'] ):
        name = root if len(info['names'])==1 else '%s+%d' % (root, len(info['names']) - 1)
        kind = 'bus'
      else:
        name = root
        kind = net_kind(root, width)
      drv = drivers[0] if drivers else None
      extra = drivers[1:]
      self.nets.append(LNet(name, drv, loads, width, kind, {'nets': info['names'], 'stub_label': name,
                                                            'usage': usage}))
      for k, d in enumerate(extra):
        self.nets.append(LNet('%s#drv%d' % (name, k + 1), d, [], width, kind,
                              {'nets': info['names'], 'stub_label': '%s (multi-driven)' % name}))
    self.title = '%s%s' % (scope.module, '  [%s]' % sp if sp else '')
    self.meta = {'path': sp, 'domain': sdom, 'domain_label': slabel,
                 'badges': self.plan.badges.get(sp, []) if self.plan is not None else []}

  def _net_usage( self, sp, names, endpoints ):
    out = []
    cands = []
    for n in names:
      cands.append(n if not sp else sp + '/' + n)
    for nid, pin in endpoints:
      if( nid.startswith('i:') ):
        cands.append(nid[2:] + '/' + pin)
    for c in cands:
      for u in self.usage.get(c, []):
        if( u not in out ):
          out.append(u)
    return out

  def _is_bundle_pin( self, ep ):
    nid, pin = ep
    for n in self.nodes:
      if( n.id==nid ):
        for p in n.inputs + n.outputs:
          if( p.name==pin ):
            return 'bundle' in p.meta
    return False

  def geometry( self ):
    return layout(self.nodes, self.nets, self.decos, True, self.title, self.meta)


class PowerNetworkView:
  """Supply ports -> power switches -> power domains."""

  def __init__( self, pi, network ):
    self.pi = pi
    self.network = network
    self.nodes = []
    self.nets = []
    self.decos = []
    self._build()

  def _build( self ):
    pi = self.pi
    net = self.network
    group_driver = {}
    for grp in net.groups.values():
      if( grp.driver_switch ):
        group_driver[grp.gid] = ('sw:' + grp.driver_switch, 'out')
      elif( grp.sources ):
        src = grp.sources[0]
        group_driver[grp.gid] = ('src:' + src, 'out')
    loads = OrderedDict()
    used = set()
    for sw in pi.switches.values():
      for n in sw.input_ports.values():
        g = net.group_of_net(n)
        if( g is not None ):
          used.add(g.gid)
    for dom in pi.domains.values():
      for ss_name in list(dom.supply.values()):
        ss = pi.supply_sets.get(ss_name)
        if( ss is not None and ss.functions.get('power') ):
          g = net.group_of_net(ss.functions['power'])
          if( g is not None ):
            used.add(g.gid)
    for strat in list(pi.isolations.values()) + list(pi.retentions.values()):
      ss = pi.supply_sets.get(strat.supply_set)
      if( ss is not None and ss.functions.get('power') ):
        g = net.group_of_net(ss.functions['power'])
        if( g is not None ):
          used.add(g.gid)
    for grp in net.groups.values():
      if( grp.sources and not grp.driver_switch and grp.gid in used ):
        src = grp.sources[0]
        port = pi.supply_ports.get(src)
        volt = '%.2fV' % grp.nominal if grp.nominal is not None else ''
        label = '%s %s' % (src, volt)
        node = LNode('src:' + src, label.strip(), 'supply', [], [LPin('out', 1, grp.gid)],
                     meta={'group': grp.gid, 'port': port})
        self.nodes.append(node)
    for sw in pi.switches.values():
      ins = [LPin('in:' + p, 1, '%s (%s)' % (p, n)) for p, n in sw.input_ports.items()]
      ins += [LPin('ctrl:' + p, 1, '%s = %s' % (p, s)) for p, s in sw.control_ports.items()]
      outs = [LPin('out', 1, '%s (%s)' % (sw.output_port, sw.output_net))]
      outs += [LPin('ack:' + p, 1, 'ack %s' % s) for p, s, _ in sw.ack_ports]
      node = LNode('sw:' + sw.name, 'PSW %s' % sw.short_name, 'switch', ins, outs,
                   ', '.join(sw.lib_cells), meta={'switch': sw.name, 'domain': sw.domain})
      self.nodes.append(node)
      for p, n in sw.input_ports.items():
        grp = net.group_of_net(n)
        if( grp is not None ):
          loads.setdefault(grp.gid, []).append((node.id, 'in:' + p))
    for dom in pi.domains.values():
      ins = []
      handles = OrderedDict()
      for handle, ss_name in dom.supply.items():
        ss = pi.supply_sets.get(ss_name)
        if( ss is None ):
          continue
        pnet = ss.functions.get('power', '')
        if( pnet ):
          handles['%s.power' % handle] = (ss_name, pnet)
      for iso in pi.isolations.values():
        if( iso.domain==dom.name and iso.supply_set ):
          ss = pi.supply_sets.get(iso.supply_set)
          if( ss is not None and ss.functions.get('power') ):
            handles.setdefault('iso:%s' % iso.supply_set.split('/')[-1], (iso.supply_set, ss.functions['power']))
      for ret in pi.retentions.values():
        if( ret.domain==dom.name and ret.supply_set ):
          ss = pi.supply_sets.get(ret.supply_set)
          if( ss is not None and ss.functions.get('power') ):
            handles.setdefault('ret:%s' % ret.supply_set.split('/')[-1], (ret.supply_set, ss.functions['power']))
      for h, (ss_name, pnet) in handles.items():
        ins.append(LPin(h, 1, '%s (%s)' % (h, ss_name.split('/')[-1])))
      v = net.domain_voltage(dom)
      sub = ('%.2fV' % v) if v is not None else ''
      node = LNode('dom:' + dom.name, dom.name, 'domain', ins, [], sub,
                   meta={'domain': dom.name, 'roots': dom.roots()})
      self.nodes.append(node)
      for h, (ss_name, pnet) in handles.items():
        grp = net.group_of_net(pnet)
        if( grp is not None ):
          loads.setdefault(grp.gid, []).append((node.id, h))
    for grp in net.groups.values():
      drv = group_driver.get(grp.gid)
      lds = loads.get(grp.gid, [])
      if( drv is None and not lds ):
        continue
      volt = grp.nominal
      self.nets.append(LNet(grp.gid, (drv[0], 'out') if drv else None, lds, 1, 'supply',
                            {'group': grp.gid, 'nominal': volt, 'stub_label': grp.gid}))
    for sw in pi.switches.values():
      for p, sig in sw.control_ports.items():
        tag = LNode('upf_in:ctrl:%s:%s' % (sw.name, p), sig, 'upf_in', outputs=[LPin('o', 1, sig)],
                    meta={'usage': ['switch %s control %s' % (sw.short_name, p)], 'net': sig})
        self.nodes.append(tag)
        self.nets.append(LNet('ctrl:%s:%s' % (sw.name, p), (tag.id, 'o'), [('sw:' + sw.name, 'ctrl:' + p)], 1,
                              'control', {'stub_label': sig}))
      for p, sig, _ in sw.ack_ports:
        tag = LNode('upf_out:ack:%s:%s' % (sw.name, p), sig, 'upf_out', inputs=[LPin('i', 1, sig)],
                    meta={'usage': ['switch %s ack %s' % (sw.short_name, p)], 'net': sig})
        self.nodes.append(tag)
        self.nets.append(LNet('ack:%s:%s' % (sw.name, p), ('sw:' + sw.name, 'ack:' + p), [(tag.id, 'i')], 1,
                              'control', {'stub_label': sig}))
    self.title = 'Power network'
    self.meta = {'path': None, 'domain': '', 'domain_label': ''}

  def geometry( self ):
    return layout(self.nodes, self.nets, self.decos, False, self.title, self.meta)
