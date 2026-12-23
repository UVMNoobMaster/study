"""Layered schematic layout (independent of any GUI toolkit).

Algorithm (Sugiyama style):
1. cycle removal by DFS, longest-path layering (scope inputs left, scope
   outputs right), one dummy node per (net, layer) for long edges
2. crossing reduction with barycenter sweeps on pin positions
3. y placement: isotonic regression (pool adjacent violators) per layer so
   that connected pins line up and most wires become straight
4. channel routing between layers: every wire is horizontal - vertical -
   horizontal (at most two bends per layer hop); vertical tracks are
   assigned with a constrained left-edge algorithm so horizontal segments of
   different nets never overlap; junction dots where a net branches
5. feedback nets are routed below the drawing on dedicated lanes

Nested boxes (an instance drawn with its inside): the inside is laid out first
as its own layer drawing (``nested=True``: the ports become 'port_in' /
'port_out' nodes on the left / right edge, no frame, no margins); its size is
the size of the box in the drawing one level up, its port positions fix the
pins of the box, and ``embed`` moves the inside into the box afterwards.
"""

from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Optional

PIN_PITCH = 18
HEADER = 34
CHAR_W = 6.4
STUB = 18
DECO_W = 24
DECO_H = 14
DECO_GAP = 4
TRACK = 10
NODE_GAP = 26
MIN_CHANNEL = 36
LANE_GAP = 14
MARGIN = 40
GLYPH_W = 14
LABEL_GAP = 5           # glyph of a scope port -> its name
LABEL_CHAR_W = 6.4      # width per character of the scope port names (upper bound of the renderers)
STUB_CHAR_W = 5.8       # width per character of stub labels
SRC_KINDS = ('scope_in', 'upf_in')
SNK_KINDS = ('scope_out', 'upf_out')
EDGE_KINDS = SRC_KINDS + SNK_KINDS
PORT_KINDS = ('port_in', 'port_out')      # ports on the edge of a box that shows its inside
LEFT_KINDS = SRC_KINDS + ('port_in',)     # always in the first layer
RIGHT_KINDS = ('scope_out', 'port_out')   # always in the last layer
FRAME_CHAR_W = 7.7                        # width per character of the frame title (Qt 9.5 pt bold, the widest renderer)
TAG_GAP = 12                              # scope input glyph -> the UPF tags beside it (inside the frame)
NEST_TOP = HEADER + 8                     # the inside of a box starts below its title band
NEST_PAD = 10                             # room around the inside where no port sits on the edge
TOGGLE_W = 16                             # the "-" button before the title of an open box (GUI)
OPEN_SUBTITLE_ROOM = 104                  # title band of an open box: room besides its 2nd line (button, state text)


@dataclass
class LPin:
  name: str
  width: Optional[int] = 1
  label: str = ''
  meta: dict = field(default_factory=dict)


@dataclass
class LNode:
  id: str
  title: str
  kind: str = 'inst'
  inputs: list = field(default_factory=list)
  outputs: list = field(default_factory=list)
  subtitle: str = ''
  meta: dict = field(default_factory=dict)
  layer: int = 0
  order: float = 0.0
  x: float = 0.0
  y: float = 0.0
  w: float = 0.0
  h: float = 0.0
  in_deco: int = 0
  out_deco: int = 0
  pin_y: dict = field(default_factory=dict)       # (side, pin) -> y offset, for a box that shows its inside
  inner: object = field(default=None, repr=False, compare=False)   # Geometry of the inside (open box)

  def pin_offset( self, name, side ):
    if( self.pin_y ):
      off = self.pin_y.get((side, name))
      if( off is not None ):
        return off
    pins = self.inputs if side=='in' else self.outputs
    for i, p in enumerate(pins):
      if( p.name==name ):
        if( self.kind in EDGE_KINDS or self.kind in PORT_KINDS or self.kind=='dummy' ):
          return PIN_PITCH / 2.0
        return HEADER + (i + 0.5) * PIN_PITCH
    return HEADER / 2.0


@dataclass
class LNet:
  name: str
  driver: Optional[tuple] = None
  loads: list = field(default_factory=list)
  width: Optional[int] = 1
  kind: str = 'other'
  meta: dict = field(default_factory=dict)


@dataclass
class Decoration:
  node: str
  pin: str
  side: str
  placement: str
  kind: str
  label: str
  meta: object = None


@dataclass
class PinGeom:
  node: str
  name: str
  side: str
  x: float
  y: float
  label: str
  width: Optional[int] = 1
  meta: dict = field(default_factory=dict)


@dataclass
class DecoGeom:
  x: float
  y: float
  w: float
  h: float
  deco: Decoration = None


@dataclass
class WireGeom:
  net: str
  segments: list = field(default_factory=list)
  width: Optional[int] = 1
  kind: str = 'other'
  meta: dict = field(default_factory=dict)


@dataclass
class StubGeom:
  x1: float
  y1: float
  x2: float
  y2: float
  label: str
  side: str
  net: str = ''
  kind: str = 'other'
  more: list = field(default_factory=list)    # labels of the other nets ending at the same pin (one stub for all)


@dataclass
class Geometry:
  nodes: dict = field(default_factory=OrderedDict)
  pins: dict = field(default_factory=OrderedDict)
  wires: list = field(default_factory=list)
  junctions: list = field(default_factory=list)
  decos: list = field(default_factory=list)
  stubs: list = field(default_factory=list)
  frame: Optional[tuple] = None
  frame_title: str = ''
  frame_meta: dict = field(default_factory=dict)
  width: float = 0.0
  height: float = 0.0


def pin_text( p ):
  """Text drawn next to a module pin (the renderers add the bus width)."""
  lab = p.label or p.name
  is_bus = bool(p.width) and p.width>1 and 'bundle' not in p.meta
  if( is_bus ):
    lab += ' [%d]' % p.width
  return lab


def scope_label_anchor( node ):
  """(x, y, align) of the name of a scope port: left of an input glyph, right of an output glyph.

  The names sit outside the frame, so no wire inside the scope runs through them (the layout reserves
  the room, see LayeredLayout._scope_label_room).
  """
  gap = node.meta.get('label_gap', LABEL_GAP)
  y = node.y + node.h / 2.0
  if( node.kind=='scope_in' ):
    return node.x - gap, y, 'right'
  return node.x + node.w + gap, y, 'left'


def text_width( text, char_w=CHAR_W ):
  return len(text) * char_w


def frame_label( title, meta ):
  """Text at the top-left of the frame of a scope: module [path] {domain or clocks}."""
  meta = meta or {}
  return title + ('   {%s}' % meta['domain_label'] if meta.get('domain_label') else '')


def frame_label_width( title, meta ):
  """Room the frame title needs (the frame is at least this wide, so its title never crosses the frame line)."""
  return 8 + text_width(frame_label(title, meta), FRAME_CHAR_W) + 8


class _Group:

  def __init__( self, net ):
    self.net = net
    self.lefts = []
    self.rights = []
    self.lane = None
    self.track = None
    self.jog = None       # dogleg: y of the jog to the second vertical (part) that takes the right ends
    self.part = None

  def ys( self ):
    ys = list(self.lefts) + list(self.rights)
    if( self.lane is not None ):
      ys.append(self.lane)
    if( self.jog is not None ):
      ys.append(self.jog)
    return ys

  def span( self ):
    ys = self.ys()
    return min(ys), max(ys)

  def straight( self ):
    return self.lane is None and len(self.lefts)==1 and len(self.rights)==1 and abs(self.lefts[0] - self.rights[0])<0.5


class LayeredLayout:

  def __init__( self, nodes, nets, decorations=None, frame=True, title='', frame_meta=None, nested=False,
                min_width=0.0 ):
    self.nodes = OrderedDict((n.id, n) for n in nodes)
    self.nets = list(nets)
    self.decos = list(decorations or [])
    self.with_frame = frame and not nested
    self.title = title
    self.frame_meta = frame_meta or {}
    self.nested = nested            # the inside of a box: ports on the edges, no frame, no margins
    self.min_width = min_width
    self.mx = 0.0 if nested else float(MARGIN)

  # ----- 1. layering -----------------------------------------------------------
  def _edges( self ):
    edges = []
    for net in self.nets:
      if( net.driver is None or net.driver[0] not in self.nodes ):
        continue
      for ld in net.loads:
        if( ld[0] in self.nodes ):
          edges.append((net.driver[0], net.driver[1], ld[0], ld[1], net))
    return edges

  def _layering( self, edges ):
    succ = defaultdict(list)
    for u, _, v, _, _ in edges:
      if( u!=v ):
        succ[u].append(v)
    order = [n for n in self.nodes if self.nodes[n].kind in LEFT_KINDS] + \
            [n for n in self.nodes if self.nodes[n].kind not in EDGE_KINDS + PORT_KINDS] + \
            [n for n in self.nodes if self.nodes[n].kind in SNK_KINDS + ('port_out',)]
    state = {}
    back = set()
    import sys
    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))

    def dfs( u ):
      state[u] = 1
      for v in succ[u]:
        if( state.get(v)==1 ):
          back.add((u, v))
        elif( v not in state ):
          dfs(v)
      state[u] = 2

    for n in order:
      if( n not in state ):
        dfs(n)
    preds = defaultdict(list)
    for u, _, v, _, _ in edges:
      if( u!=v and (u, v) not in back ):
        preds[v].append(u)
    layer = {}

    def lay( v, guard=0 ):
      if( v in layer ):
        return layer[v]
      if( guard>len(self.nodes) + 2 ):
        return 0
      node = self.nodes[v]
      base = 0 if node.kind in LEFT_KINDS else 1
      lv = base
      for u in preds[v]:
        lv = max(lv, lay(u, guard + 1) + 1)
      layer[v] = lv
      return lv

    for n in order:
      lay(n)
    has_in = any(n.kind in LEFT_KINDS for n in self.nodes.values())
    if( not has_in ):
      lo = min(layer.values()) if layer else 0
      for k in layer:
        layer[k] -= lo
    inner = [layer[n] for n in self.nodes if self.nodes[n].kind not in RIGHT_KINDS]
    last = (max(inner) if inner else 0) + 1
    for n, node in self.nodes.items():
      if( node.kind in RIGHT_KINDS ):
        layer[n] = last
      elif( node.kind in LEFT_KINDS ):
        layer[n] = 0
    for n, node in self.nodes.items():
      node.layer = layer[n]
    return back

  # ----- 2. dummy nodes + ordering ------------------------------------------------
  def _expand( self, edges, back ):
    self.dummies = {}
    self.hops = []
    self.feedback = []
    for u, up, v, vp, net in edges:
      lu = self.nodes[u].layer
      lv = self.nodes[v].layer
      if( (u, v) in back or lv<=lu ):
        self.feedback.append((u, up, v, vp, net))
        continue
      prev = (u, up)
      for L in range(lu + 1, lv):
        key = (net.name, L)
        if( key not in self.dummies ):
          did = '__d_%s_%d' % (net.name, L)
          dn = LNode(did, '', 'dummy', [LPin('i')], [LPin('o')], layer=L, meta={'net': net.name})
          dn.w = 0.0
          dn.h = PIN_PITCH
          self.nodes[did] = dn
          self.dummies[key] = did
        did = self.dummies[key]
        hop = (prev, (did, 'i'), net)
        if( hop not in self.hops ):
          self.hops.append(hop)
        prev = (did, 'o')
      hop = (prev, (v, vp), net)
      if( hop not in self.hops ):
        self.hops.append(hop)

  def _order( self ):
    if( any(n.inner is not None for n in self.nodes.values()) ):
      self._size_nodes()            # pin fractions of the (large) open boxes need their real height
    layers = defaultdict(list)
    for n in self.nodes.values():
      layers[n.layer].append(n)
    self.max_layer = max(layers) if layers else 0
    for L in layers:
      for i, n in enumerate(layers[L]):
        n.order = float(i)
    up_nb = defaultdict(list)
    down_nb = defaultdict(list)
    for (u, up), (v, vp), _ in self.hops:
      nu = self.nodes[u]
      nv = self.nodes[v]
      fu = nu.pin_offset(up, 'out') / max(nu.h or 1.0, 1.0)
      fv = nv.pin_offset(vp, 'in') / max(nv.h or 1.0, 1.0)
      up_nb[v].append((u, fu))
      down_nb[u].append((v, fv))
    self._size_nodes()
    for it in range(8):
      rng = range(1, self.max_layer + 1) if it%2==0 else range(self.max_layer - 1, -1, -1)
      nb = up_nb if it%2==0 else down_nb
      for L in rng:
        row = layers[L]
        bary = {}
        for n in row:
          lst = nb.get(n.id, [])
          if( lst ):
            bary[n.id] = sum(self.nodes[x].order + f for x, f in lst) / len(lst)
          else:
            bary[n.id] = n.order
        row.sort(key=lambda n: (bary[n.id], n.order))
        for i, n in enumerate(row):
          n.order = float(i)
    self.layers = {L: sorted(row, key=lambda n: n.order) for L, row in layers.items()}

  # ----- sizes ------------------------------------------------------------------
  def _size_nodes( self ):
    deco_in_inside = defaultdict(int)
    deco_out_inside = defaultdict(int)
    for d in self.decos:
      node = self.nodes.get(d.node)
      if( node is None or node.kind not in ('inst',) + PORT_KINDS ):
        continue
      if( d.placement=='inside' ):
        if( d.side=='in' ):
          deco_in_inside[(d.node, d.pin)] += 1
        else:
          deco_out_inside[(d.node, d.pin)] += 1
    for n in self.nodes.values():
      if( n.kind=='dummy' ):
        continue
      if( n.inner is not None ):
        n.w = n.inner.width
        n.h = n.inner.height
        n.in_deco = 0
        n.out_deco = 0
        continue
      if( n.kind in PORT_KINDS ):
        pin = (n.outputs or n.inputs)[0]
        k = deco_out_inside[(n.id, pin.name)] if n.kind=='port_in' else deco_in_inside[(n.id, pin.name)]
        n.in_deco = k if n.kind=='port_in' else 0
        n.out_deco = k if n.kind=='port_out' else 0
        n.w = 6 + k * (DECO_W + DECO_GAP) + text_width(pin_text(pin)) + 10
        n.h = PIN_PITCH
        continue
      if( n.kind in ('scope_in', 'scope_out') ):
        n.w = GLYPH_W
        n.h = PIN_PITCH
        continue
      if( n.kind in ('upf_in', 'upf_out') ):
        n.w = text_width(n.title, 6.0) + 18
        n.h = PIN_PITCH
        continue
      in_lab = max([text_width(pin_text(p)) for p in n.inputs] + [0])
      out_lab = max([text_width(pin_text(p)) for p in n.outputs] + [0])
      n.in_deco = max([deco_in_inside[(n.id, p.name)] for p in n.inputs] + [0])
      n.out_deco = max([deco_out_inside[(n.id, p.name)] for p in n.outputs] + [0])
      inner = in_lab + out_lab + 28 + (n.in_deco + n.out_deco) * (DECO_W + DECO_GAP)
      title_w = text_width(n.title, 7.0) + 16 + 30 * len(n.meta.get('badges') or [])
      sub_w = text_width(n.subtitle, 6.0) + 16
      n.w = max(150.0, inner, title_w, sub_w)
      rows = max(len(n.inputs), len(n.outputs), 1)
      n.h = HEADER + rows * PIN_PITCH + 6 + (12 if n.kind in ('inst', 'domain') else 0)

  # ----- 3. y placement -----------------------------------------------------------
  @staticmethod
  def _pav( desired, heights, gap ):
    """Isotonic placement: minimise sum (y - desired)^2 keeping order and gaps."""
    n = len(desired)
    offs = []
    acc = 0.0
    for i in range(n):
      offs.append(acc)
      acc += heights[i] + gap
    targets = [desired[i] - offs[i] for i in range(n)]
    blocks = []
    for i, t in enumerate(targets):
      blocks.append([t, 1, i])
      while( len(blocks)>1 and blocks[-2][0]>blocks[-1][0] ):
        v2, c2, _ = blocks.pop()
        v1, c1, s1 = blocks.pop()
        blocks.append([(v1 * c1 + v2 * c2) / (c1 + c2), c1 + c2, s1])
    z = [0.0] * n
    for v, c, s in blocks:
      for k in range(s, s + c):
        z[k] = v
    return [z[i] + offs[i] for i in range(n)]

  def _place_y( self ):
    for L, row in self.layers.items():
      y = 0.0
      for n in row:
        n.y = y
        y += n.h + NODE_GAP
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for (u, up), (v, vp), _ in self.hops:
      incoming[v].append((u, up, vp))
      outgoing[u].append((v, vp, up))
    for it in range(12):
      down = it%2==0
      rng = range(1, self.max_layer + 1) if down else range(self.max_layer - 1, -1, -1)
      for L in rng:
        row = self.layers.get(L, [])
        if( not row ):
          continue
        desired = []
        for n in row:
          vals = []
          if( down ):
            for u, up, vp in incoming.get(n.id, []):
              nu = self.nodes[u]
              vals.append(nu.y + nu.pin_offset(up, 'out') - n.pin_offset(vp, 'in'))
          else:
            for v, vp, up in outgoing.get(n.id, []):
              nv = self.nodes[v]
              vals.append(nv.y + nv.pin_offset(vp, 'in') - n.pin_offset(up, 'out'))
          if( it>=8 ):
            other = outgoing if down else incoming
            for a, ap, bp in other.get(n.id, []):
              na = self.nodes[a]
              if( down ):
                vals.append(na.y + na.pin_offset(ap, 'in') - n.pin_offset(bp, 'out'))
              else:
                vals.append(na.y + na.pin_offset(ap, 'out') - n.pin_offset(bp, 'in'))
          desired.append(sum(vals) / len(vals) if vals else n.y)
        ys = self._pav(desired, [n.h for n in row], NODE_GAP)
        for n, y in zip(row, ys):
          n.y = y
    top = min((n.y for n in self.nodes.values()), default=0.0)
    first = NEST_TOP if self.nested else MARGIN + 30
    for n in self.nodes.values():
      n.y = round(n.y - top + first)

  # ----- 4. routing -------------------------------------------------------------------
  def _deco_counts( self ):
    out_side = defaultdict(int)
    in_side = defaultdict(int)
    for d in self.decos:
      node = self.nodes.get(d.node)
      if( node is None ):
        continue
      outside = d.placement in ('outside', 'fanout', 'fanout_load')
      if( node.kind in SRC_KINDS ):
        if( d.placement=='inside' ):
          out_side[(d.node, d.pin)] += 1
      elif( node.kind in SNK_KINDS ):
        if( d.placement=='inside' ):
          in_side[(d.node, d.pin)] += 1
      elif( outside ):
        if( d.side=='out' ):
          out_side[(d.node, d.pin)] += 1
        else:
          in_side[(d.node, d.pin)] += 1
    return in_side, out_side

  def _scope_label_room( self ):
    """Footprint width of the scope ports: glyph + the decorations outside it + its name."""
    outside = defaultdict(int)
    for d in self.decos:
      n = self.nodes.get(d.node)
      outside_port = n is not None and n.kind in ('scope_in', 'scope_out') and d.placement!='inside'
      if( outside_port ):
        outside[d.node] += 1
    foot = {}
    for n in self.nodes.values():
      if( n.kind in ('scope_in', 'scope_out') ):
        gap = LABEL_GAP + outside[n.id] * (DECO_W + DECO_GAP)
        n.meta['label_gap'] = gap
        foot[n.id] = n.w + gap + text_width(n.title, LABEL_CHAR_W) + 6
    return foot

  def _stub_groups( self ):
    """Unconnected net ends, one per pin: {(node, pin, side): [net, ...]} (several nets of a bundle pin, or
    several constants, share one stub, so their names are not drawn over each other)."""
    groups = OrderedDict()
    wired = set()
    for net in self.nets:
      if( self._routed(net) ):
        wired.add((net.driver[0], net.driver[1], 'out'))
        for ld in net.loads:
          wired.add((ld[0], ld[1], 'in'))
        continue
      if( net.driver is not None and net.driver[0] in self.nodes ):
        groups.setdefault((net.driver[0], net.driver[1], 'out'), []).append(net)
      for ld in net.loads:
        if( ld[0] in self.nodes ):
          lst = groups.setdefault((ld[0], ld[1], 'in'), [])
          if( net not in lst ):
            lst.append(net)
    # a bundle pin with a wire: the members that end here are part of that wire (the pin explains them)
    return OrderedDict((k, v) for k, v in groups.items() if k not in wired)

  @staticmethod
  def _stub_label( nets ):
    labels = []
    for net in nets:
      lab = net.meta.get('stub_label', net.name)
      if( lab not in labels ):
        labels.append(lab)
    return (labels[0] if len(labels)==1 else '%s +%d' % (labels[0], len(labels) - 1)), labels[1:]

  def _stub_label_room( self, in_side, out_side ):
    """Per layer, the room the labels of unconnected stubs need next to the nodes (no wire crosses them)."""
    need_out = defaultdict(float)
    need_in = defaultdict(float)
    step = DECO_W + DECO_GAP
    for (nid, pin, side), nets in self._stub_groups().items():
      lw = text_width(self._stub_label(nets)[0], STUB_CHAR_W) + 10
      n = self.nodes[nid]
      if( side=='out' ):
        need = out_side[(n.id, pin)] * step + STUB + 4 + lw
        need_out[n.layer] = max(need_out[n.layer], need)
      else:
        need = in_side[(n.id, pin)] * step + STUB + 4 + lw
        need_in[n.layer] = max(need_in[n.layer], need)
    return need_in, need_out

  def _route( self ):
    in_side, out_side = self._deco_counts()
    L_max = self.max_layer
    layer_w = {}
    stub_in = {}
    stub_out = {}
    foot = self._scope_label_room()
    need_in, need_out = self._stub_label_room(in_side, out_side)
    for L in range(0, L_max + 1):
      row = self.layers.get(L, [])
      layer_w[L] = max([foot.get(n.id, n.w) for n in row] + [0.0])
      stub_in[L] = STUB + max([in_side[(n.id, p.name)] for n in row for p in n.inputs] + [0]) * (DECO_W + DECO_GAP)
      stub_out[L] = STUB + max([out_side[(n.id, p.name)] for n in row for p in n.outputs] + [0]) * (DECO_W + DECO_GAP)
      stub_in[L] = max(stub_in[L], need_in.get(L, 0.0))
      stub_out[L] = max(stub_out[L], need_out.get(L, 0.0))
    pin_y = {}
    for n in self.nodes.values():
      for p in n.inputs:
        pin_y[(n.id, p.name, 'in')] = n.y + n.pin_offset(p.name, 'in')
      for p in n.outputs:
        pin_y[(n.id, p.name, 'out')] = n.y + n.pin_offset(p.name, 'out')
    bottom = max((n.y + n.h for n in self.nodes.values() if n.kind!='dummy'), default=MARGIN) + 10
    channels = defaultdict(OrderedDict)
    for (u, up), (v, vp), net in self.hops:
      c = self.nodes[u].layer
      grp = channels[c].setdefault(net.name, _Group(net))
      yl = pin_y[(u, up, 'out')]
      yr = pin_y[(v, vp, 'in')]
      if( yl not in grp.lefts ):
        grp.lefts.append(yl)
      if( yr not in grp.rights ):
        grp.rights.append(yr)
    lanes = OrderedDict()
    fb_info = []
    for u, up, v, vp, net in self.feedback:
      if( net.name not in lanes ):
        lanes[net.name] = bottom + LANE_GAP * (len(lanes) + 1)
      lane_y = lanes[net.name]
      cu = self.nodes[u].layer
      cv = self.nodes[v].layer - 1
      g1 = channels[cu].setdefault(net.name, _Group(net))
      yl = pin_y[(u, up, 'out')]
      if( yl not in g1.lefts ):
        g1.lefts.append(yl)
      g1.lane = lane_y
      g2 = channels[cv].setdefault(net.name, _Group(net))
      yr = pin_y[(v, vp, 'in')]
      if( yr not in g2.rights ):
        g2.rights.append(yr)
      g2.lane = lane_y
      fb_info.append((net.name, cu, cv))
    n_tracks = {}
    for c, groups in channels.items():
      n_tracks[c] = self._assign_tracks(list(groups.values()))
    x = self.mx
    lo_c = min(list(channels.keys()) + [0])
    if( lo_c<0 ):
      x += n_tracks.get(-1, 0) * TRACK + STUB
    layer_x = {}
    chan_x = {}
    if( -1 in channels ):
      chan_x[-1] = self.mx
    has_scope_in = any(n.kind=='scope_in' for n in self.nodes.values())
    has_scope_out = any(n.kind=='scope_out' for n in self.nodes.values())
    frame_left = None
    # nets driven by UPF objects (purple tags) start in the first layer like the scope inputs, but inside the
    # frame: the input glyphs (on the frame line) first, then the tags
    row0 = self.layers.get(0, [])
    tags0 = [n for n in row0 if n.kind=='upf_in']
    port_room = max([foot.get(n.id, n.w) for n in row0 if n.kind=='scope_in'] + [0.0])
    tags_inside = self.with_frame and has_scope_in and bool(tags0)
    if( tags_inside ):
      layer_w[0] = port_room + TAG_GAP + max(n.w for n in tags0)
    for L in range(0, L_max + 1):
      layer_x[L] = x + (stub_in[L] if L>0 else 0)
      if( L==0 and -1 in channels ):
        layer_x[L] = self.mx + n_tracks[-1] * TRACK + stub_in[0]
      if( L==0 ):
        frame_left = layer_x[0] + port_room - GLYPH_W / 2.0 if has_scope_in else layer_x[0] - MARGIN / 2.0
      widen = self.nested and L==L_max and L>0 and layer_x[L] + layer_w[L]<self.min_width
      if( widen ):
        layer_x[L] = self.min_width - layer_w[L]     # a box at least as wide as its title
      title_room = self.with_frame and has_scope_out and L==L_max and L>0
      if( title_room ):                              # the frame (through the output ports) as wide as its title
        need = frame_left + frame_label_width(self.title, self.frame_meta) - GLYPH_W / 2.0
        layer_x[L] = max(layer_x[L], need)
      for n in self.layers.get(L, []):
        if( n.kind=='port_in' ):
          n.x = layer_x[L]                             # on the left edge of the box
        elif( n.kind=='port_out' ):
          n.x = layer_x[L] + layer_w[L] - n.w          # on the right edge of the box
        elif( tags_inside and L==0 ):
          n.x = layer_x[0] + (port_room - n.w if n.kind=='scope_in' else port_room + TAG_GAP)
        else:
          n.x = layer_x[L] + (layer_w[L] - n.w if L==0 else 0.0)
      x = layer_x[L] + layer_w[L] + stub_out[L]
      chan_x[L] = x
      tracks = n_tracks.get(L, 0)
      x += max(tracks * TRACK, MIN_CHANNEL - stub_out[L] - (stub_in[L + 1] if L<L_max else 0), 4)
    total_w = x + MARGIN
    geo = Geometry()
    geo.frame_title = self.title
    geo.frame_meta = self.frame_meta
    for n in self.nodes.values():
      if( n.kind!='dummy' ):
        geo.nodes[n.id] = n
      for p in n.inputs:
        if( n.kind!='dummy' ):
          geo.pins[(n.id, p.name, 'in')] = PinGeom(n.id, p.name, 'in', n.x, pin_y[(n.id, p.name, 'in')],
                                                   p.label or p.name, p.width, p.meta)
      for p in n.outputs:
        if( n.kind!='dummy' ):
          geo.pins[(n.id, p.name, 'out')] = PinGeom(n.id, p.name, 'out', n.x + n.w, pin_y[(n.id, p.name, 'out')],
                                                    p.label or p.name, p.width, p.meta)
    wires = OrderedDict()

    def wire( net ):
      if( net.name not in wires ):
        meta = dict(net.meta)
        meta['driver'] = net.driver
        meta['loads'] = list(net.loads)
        wires[net.name] = WireGeom(net.name, [], net.width, net.kind, meta)
      return wires[net.name]

    for n in self.nodes.values():
      if( n.kind=='dummy' ):
        y = n.y + PIN_PITCH / 2.0
        L = n.layer
        w = wire(next(net for net in self.nets if net.name==n.meta['net']))
        w.segments.append(((layer_x[L] - stub_in[L], y), (layer_x[L] + layer_w[L] + stub_out[L], y)))
    for c, groups in channels.items():
      cx0 = chan_x.get(c, MARGIN)
      for grp in groups.values():
        w = wire(grp.net)
        left_edge = cx0
        right_edge = layer_x[c + 1] - stub_in[c + 1] if c+1 in layer_x else cx0 + TRACK * max(n_tracks.get(c, 1), 1)
        if( grp.straight() ):
          w.segments.append(((left_edge, grp.lefts[0]), (right_edge, grp.rights[0])))
          continue
        tx = cx0 + (grp.track + 0.5) * TRACK
        grp.x = tx
        self._draw_track(geo, w, grp, tx, left_edge, right_edge)
        if( grp.part is not None ):            # dogleg: second vertical for the right ends, jog between the two
          px = cx0 + (grp.part.track + 0.5) * TRACK
          grp.part.x = px
          self._draw_track(geo, w, grp.part, px, left_edge, right_edge)
          w.segments.append(((min(tx, px), grp.jog), (max(tx, px), grp.jog)))
    for name, lane_y in lanes.items():
      xs = []
      for c, groups in channels.items():
        g = groups.get(name)
        if( g is not None and g.lane is not None and getattr(g, 'x', None) is not None ):
          xs.append(g.x)
      if( len(xs)>=2 ):
        w = wires[name]
        w.segments.append(((min(xs), lane_y), (max(xs), lane_y)))
    for n in self.nodes.values():
      if( n.kind=='dummy' ):
        continue
      L = n.layer
      for p in n.outputs:
        y = pin_y[(n.id, p.name, 'out')]
        net = self._net_of(n.id, p.name, 'out')
        if( net is not None and self._routed(net) ):
          wire(net).segments.append(((n.x + n.w, y), (layer_x[L] + layer_w[L] + stub_out[L], y)))
      for p in n.inputs:
        y = pin_y[(n.id, p.name, 'in')]
        for net in self._nets_of_load(n.id, p.name):
          if( self._routed(net) ):
            wire(net).segments.append(((layer_x[L] - stub_in[L], y), (n.x, y)))
    geo.wires = list(wires.values())
    self._stubs(geo, pin_y, in_side, out_side)
    self._place_decos(geo, pin_y)
    if( self.nested ):
      self._finish_nested(geo, lanes)
      return geo
    max_y = max([n.y + n.h for n in self.nodes.values()] + list(lanes.values()) + [MARGIN]) + MARGIN
    geo.width = total_w
    geo.height = max_y + 10
    if( self.with_frame ):
      # the frame goes through the glyphs of the scope ports; without input (output) ports it encloses everything
      # drawn inside (stubs and their names included), and it is never narrower than its title
      left, right = self._inside_extent(geo)
      fx = frame_left if has_scope_in else min(MARGIN / 2.0, left - MARGIN / 2.0)
      outs = [n for n in self.nodes.values() if n.kind=='scope_out']
      if( outs ):
        fx2 = max(n.x for n in outs) + GLYPH_W / 2.0
      else:
        fx2 = max(right + MARGIN / 2.0, fx + frame_label_width(self.title, self.frame_meta))
        geo.width = max(geo.width, fx2 + MARGIN / 2.0)
      geo.frame = (fx, MARGIN - 6, fx2 - fx, max_y - MARGIN)
    self._normalise(geo)
    return geo

  def _inside_extent( self, geo ):
    """x range of what is drawn inside the frame: boxes, tags, wires, stubs with their names, cells (not the scope
    port glyphs and the names / cells outside them)."""
    xs = []
    xe = []
    for n in self.nodes.values():
      if( n.kind in ('dummy', 'scope_in', 'scope_out') ):
        continue
      xs.append(n.x - (6 if n.kind=='inst' else 0))
      xe.append(n.x + n.w + (6 if n.kind=='inst' else 0))
    for w in geo.wires:
      for a, b in w.segments:
        xs.extend((a[0], b[0]))
        xe.extend((a[0], b[0]))
    for st in geo.stubs:
      xs.append(min(st.x1, st.x2))
      xe.append(max(st.x1, st.x2))
      if( st.side=='in' ):
        xs.append(st.x1 - 3 - text_width(st.label, STUB_CHAR_W))
      else:
        xe.append(st.x2 + 3 + text_width(st.label, STUB_CHAR_W))
    for d in geo.decos:
      n = self.nodes.get(d.deco.node)
      outside_port = n is not None and n.kind in ('scope_in', 'scope_out') and d.deco.placement!='inside'
      if( not outside_port ):
        xs.append(d.x)
        xe.append(d.x + d.w)
    if( not xs ):
      return float(MARGIN), float(MARGIN)
    return min(xs), max(xe)

  @staticmethod
  def _draw_track( geo, w, grp, tx, left_edge, right_edge ):
    """Horizontal pieces to the left / right ends, the vertical, and dots where three or more pieces meet."""
    for y in grp.lefts:
      w.segments.append(((left_edge, y), (tx, y)))
    for y in grp.rights:
      w.segments.append(((tx, y), (right_edge, y)))
    y0, y1 = grp.span()
    if( y1>y0 ):
      w.segments.append(((tx, y0), (tx, y1)))
    lefts = list(grp.lefts)
    rights = list(grp.rights)
    if( grp.jog is not None ):                 # the jog leaves the left part to the right, enters the right part
      (rights if grp.part is not None else lefts).append(grp.jog)
    for y in sorted(set(lefts + rights)):
      deg = 0
      if( y>y0 + 0.1 ):
        deg += 1
      if( y<y1 - 0.1 ):
        deg += 1
      if( any(abs(y - a)<0.1 for a in lefts) ):
        deg += 1
      if( any(abs(y - b)<0.1 for b in rights) ):
        deg += 1
      if( deg>=3 ):
        geo.junctions.append((tx, y, grp.net.name))

  def _net_of( self, node, pin, side ):
    for net in self.nets:
      if( net.driver==(node, pin) ):
        return net
    return None

  def _nets_of_load( self, node, pin ):
    return [net for net in self.nets if (node, pin) in net.loads]

  def _routed( self, net ):
    return net.driver is not None and net.driver[0] in self.nodes and any(ld[0] in self.nodes for ld in net.loads)

  @staticmethod
  def _before( routed ):
    """b -> the groups whose vertical must be left of b's: a left end of a on the row of a right end of b."""
    before = defaultdict(set)
    for a in routed:
      for b in routed:
        if( a is b ):
          continue
        if( any(abs(ya - yb)<0.5 for ya in a.lefts for yb in b.rights) ):
          before[b].add(a)
    return before

  @staticmethod
  def _dogleg( remaining, placed, before, rows ):
    """Two nets that swap rows in a channel need each other's vertical first: split one of the cycle into a
    vertical for its left ends and one for its right ends, joined by a jog on a free row.  Returns the new
    right part (None when no group of the cycle can be split)."""
    seen = []
    g = remaining[0]
    while( g not in seen ):                  # walk unplaced predecessors until one repeats: that one is on a cycle
      seen.append(g)
      preds = [p for p in before[g] if p not in placed]
      if( not preds ):
        return None
      g = preds[0]
    cycle = seen[seen.index(g):]
    cands = [c for c in cycle if c.lefts and c.rights and c.lane is None and c.part is None and c.jog is None]
    if( not cands ):
      return None
    g = min(cands, key=lambda c: len(c.lefts) + len(c.rights))
    mid = (sum(g.lefts) / len(g.lefts) + sum(g.rights) / len(g.rights)) / 2.0
    jog = mid
    for k in range(400):
      y = mid + (k + 1) // 2 * 2.0 * (1 if k%2 else -1)
      if( all(abs(y - r)>=4.0 for r in rows) ):
        jog = y
        break
    rows.append(jog)
    part = _Group(g.net)
    part.rights = list(g.rights)
    part.jog = jog
    g.rights = []
    g.jog = jog
    g.part = part
    return part

  def _assign_tracks( self, groups ):
    routed = [g for g in groups if not g.straight()]
    rows = [y for g in groups for y in g.ys()]
    before = self._before(routed)
    placed = []
    remaining = list(routed)
    remaining.sort(key=lambda g: (g.span()[0], g.span()[1]))
    tracks = []
    guard = 0
    while( remaining and guard<10000 ):
      guard += 1
      ready = [g for g in remaining if all(p in placed for p in before[g])]
      if( not ready ):
        part = self._dogleg(remaining, placed, before, rows)
        if( part is not None ):
          remaining.append(part)
          routed.append(part)
          before = self._before(routed)
          continue
        ready = [remaining[0]]
      g = ready[0]
      remaining.remove(g)
      lo = max([p.track for p in before[g] if p.track is not None] + [-1]) + 1
      y0, y1 = g.span()
      t = lo
      while( True ):
        while( t>=len(tracks) ):
          tracks.append([])
        clash = any(not (y1 + 6<s0 or y0 - 6>s1) for s0, s1 in tracks[t])
        if( not clash ):
          break
        t += 1
      tracks[t].append((y0, y1))
      g.track = t
      placed.append(g)
    return len(tracks)

  def _stubs( self, geo, pin_y, in_side, out_side ):
    step = DECO_W + DECO_GAP
    for (nid, pin, side), nets in self._stub_groups().items():
      n = self.nodes[nid]
      y = pin_y.get((n.id, pin, side))
      if( y is None ):
        continue
      label, more = self._stub_label(nets)
      net = nets[0]
      if( side=='out' ):
        x = n.x + n.w + out_side[(n.id, pin)] * step      # past the cells drawn next to the pin
        geo.stubs.append(StubGeom(x, y, x + STUB + 4, y, label, 'out', net.name, net.kind, more))
      else:
        x = n.x - in_side[(n.id, pin)] * step
        geo.stubs.append(StubGeom(x - STUB - 4, y, x, y, label, 'in', net.name, net.kind, more))

  def _place_decos( self, geo, pin_y ):
    count = defaultdict(int)
    for d in self.decos:
      n = self.nodes.get(d.node)
      if( n is None ):
        continue
      y = pin_y.get((n.id, d.pin, d.side))
      if( y is None ):
        continue
      key = (d.node, d.pin, d.side, d.placement in ('inside',))
      k = count[key]
      count[key] += 1
      step = DECO_W + DECO_GAP
      if( n.kind=='port_in' ):                # inside an open box, next to its left edge (before the name)
        x = n.x + 4 + k * step
      elif( n.kind=='port_out' ):             # next to the right edge
        x = n.x + n.w - 4 - DECO_W - k * step
      elif( n.kind in SRC_KINDS ):
        if( d.placement=='inside' ):
          x = n.x + n.w + 4 + k * step
        else:
          x = n.x - 6 - DECO_W - k * step
      elif( n.kind in SNK_KINDS ):
        if( d.placement=='inside' ):
          x = n.x - 6 - DECO_W - k * step
        else:
          x = n.x + n.w + 4 + k * step
      elif( d.side=='out' ):
        if( d.placement=='inside' ):
          x = n.x + n.w - 4 - DECO_W - k * step
        else:
          x = n.x + n.w + 4 + k * step
      else:
        if( d.placement=='inside' ):
          x = n.x + 4 + k * step
        else:
          x = n.x - 4 - DECO_W - k * step
      geo.decos.append(DecoGeom(x, y - DECO_H / 2.0, DECO_W, DECO_H, d))

  def _normalise( self, geo ):
    xs = [MARGIN]
    for d in geo.decos:
      xs.append(d.x)
    for s in geo.stubs:
      xs.append(s.x1 - text_width(s.label, STUB_CHAR_W))
    for n in geo.nodes.values():
      if( n.kind=='scope_in' ):
        xs.append(scope_label_anchor(n)[0] - text_width(n.title, LABEL_CHAR_W))
    min_x = min(xs)
    shift = 0.0
    if( min_x<10 ):
      shift = 10 - min_x
    if( geo.frame is not None ):
      fx = geo.frame[0]
      if( fx - 30<10 ):
        shift = max(shift, 40 - fx)
    if( shift>0 ):
      for n in geo.nodes.values():
        n.x += shift
      for p in geo.pins.values():
        p.x += shift
      for w in geo.wires:
        w.segments = [((a[0] + shift, a[1]), (b[0] + shift, b[1])) for a, b in w.segments]
      geo.junctions = [(x + shift, y, nn) for x, y, nn in geo.junctions]
      for d in geo.decos:
        d.x += shift
      for s in geo.stubs:
        s.x1 += shift
        s.x2 += shift
      if( geo.frame is not None ):
        geo.frame = (geo.frame[0] + shift, geo.frame[1], geo.frame[2], geo.frame[3])
      geo.width += shift
    max_x = max([geo.width] + [d.x + d.w + 20 for d in geo.decos]
                + [s.x2 + text_width(s.label, STUB_CHAR_W) + 10 for s in geo.stubs]
                + [scope_label_anchor(n)[0] + text_width(n.title, LABEL_CHAR_W) + 10
                   for n in geo.nodes.values() if n.kind=='scope_out'])
    geo.width = max_x

  def _finish_nested( self, geo, lanes ):
    """Size of the inside of an open box; the edge ports touch the box edges (the pins one level up)."""
    xs = []
    xe = []
    ys = [NEST_TOP]
    for n in self.nodes.values():
      if( n.kind=='dummy' ):
        continue
      xs.append(n.x)
      xe.append(n.x + n.w)
      ys.append(n.y + n.h)
    for d in geo.decos:
      xs.append(d.x)
      xe.append(d.x + d.w)
      ys.append(d.y + d.h)
    for st in geo.stubs:
      if( st.side=='in' ):
        xs.append(st.x1 - 3 - text_width(st.label, STUB_CHAR_W))
      else:
        xe.append(st.x2 + 3 + text_width(st.label, STUB_CHAR_W))
    for w in geo.wires:
      for a, b in w.segments:
        xs.extend((a[0], b[0]))
        xe.extend((a[0], b[0]))
        ys.extend((a[1], b[1]))     # long wires pass layers below the boxes there (dummy nodes)
    ys.extend(lanes.values())
    has_left = any(n.kind=='port_in' for n in self.nodes.values())
    has_right = any(n.kind=='port_out' for n in self.nodes.values())
    min_x = min(xs) if xs else 0.0
    shift = (0.0 if has_left else NEST_PAD) - min_x
    if( abs(shift)>1e-9 ):
      _translate(geo, shift, 0.0)
      xe = [x + shift for x in xe]
    right = max(xe) if xe else 0.0
    width = max(right + (0.0 if has_right else NEST_PAD), self.min_width)
    moved = {}
    for n in geo.nodes.values():
      if( n.kind=='port_in' and n.x>1e-6 ):
        moved[n.id] = -n.x          # the cells and the name keep their place after the edge
        n.w += n.x                  # reach the left edge
        n.x = 0.0
      elif( n.kind=='port_out' and n.x + n.w<width - 1e-6 ):
        moved[n.id] = width - n.x - n.w
        n.w = width - n.x           # reach the right edge
    for d in geo.decos:
      if( d.deco.node in moved ):
        d.x += moved[d.deco.node]
    for p in geo.pins.values():
      n = geo.nodes.get(p.node)
      if( n is not None and n.kind=='port_in' ):
        p.x = n.x + n.w
    geo.width = width
    geo.height = max(ys) + NEST_PAD

  def run( self ):
    edges = self._edges()
    back = self._layering(edges)
    self._expand(edges, back)
    self._order()
    self._place_y()
    return self._route()


def _translate( geo, dx, dy ):
  for n in geo.nodes.values():
    n.x += dx
    n.y += dy
  for p in geo.pins.values():
    p.x += dx
    p.y += dy
  for w in geo.wires:
    w.segments = [((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)) for a, b in w.segments]
  geo.junctions = [(x + dx, y + dy, nn) for x, y, nn in geo.junctions]
  for d in geo.decos:
    d.x += dx
    d.y += dy
  for s in geo.stubs:
    s.x1 += dx
    s.x2 += dx
    s.y1 += dy
    s.y2 += dy


def embed( geo, inner, dx, dy ):
  """Move the inside of an open box (laid out with nested=True at 0, 0) into the box at (dx, dy) of geo."""
  _translate(inner, dx, dy)
  for nid, n in inner.nodes.items():
    geo.nodes[nid] = n
  geo.pins.update(inner.pins)
  geo.wires.extend(inner.wires)
  geo.junctions.extend(inner.junctions)
  geo.decos.extend(inner.decos)
  geo.stubs.extend(inner.stubs)


def open_boxes( geo ):
  """The boxes of geo that show their inside, outermost first (draw order)."""
  boxes = [n for n in geo.nodes.values() if n.inner is not None]
  boxes.sort(key=lambda n: n.meta.get('nest', 0))
  return boxes


def layout( nodes, nets, decorations=None, frame=True, title='', frame_meta=None, nested=False, min_width=0.0 ):
  return LayeredLayout(nodes, nets, decorations, frame, title, frame_meta, nested, min_width).run()
