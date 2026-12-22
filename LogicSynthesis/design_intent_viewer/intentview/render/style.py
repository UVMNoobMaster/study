"""Shared colours and shapes (Qt, SVG and draw.io renderers)."""

WIRE_COLORS = {
  'clock': '#1E8E3E',     # clock: green
  'data': '#1F5FBF',      # data path (multi-bit): blue
  'bus': '#1F5FBF',       # bundled AXI/AHB/APB: blue, thick
  'reset': '#202020',     # reset: black
  'other': '#202020',     # others: black
  'supply': '#C0392B',
  'control': '#7A4EAB',
}

DOMAIN_PALETTE = ['#3D85C6', '#E69138', '#6AA84F', '#A64D79', '#CC4125', '#45818E', '#BF9000', '#674EA7',
                  '#C27BA0', '#76A5AF']

STATE_FILL = {
  'ON': '#FFFFFF',
  'OFF': '#D0D3D6',
  'RAMP_UP': '#FFE6A8',
  'RAMP_DOWN': '#FFE6A8',
  'PARTIAL': '#FFE6A8',
  'UNKNOWN': '#F4CCCC',
  None: '#FFFFFF',
}

STATE_TEXT = {'OFF': 'OFF', 'RAMP_UP': 'RAMP UP', 'RAMP_DOWN': 'RAMP DOWN', 'PARTIAL': 'PARTIAL', 'UNKNOWN': 'X'}

# background of a box that shows its inside, by nesting level (the title band keeps the state colour)
OPEN_FILL = ['#F5F8FC', '#ECF1F7', '#E3EAF2', '#DAE3ED']
OPEN_RULE = '#9AA4AE'

ISO_FILL = {'ACTIVE': '#FF8C1A', 'INACTIVE': '#FFFFFF', 'UNKNOWN': '#F4CCCC', None: '#FFFFFF'}
ISO_STROKE = '#B45F06'
LS_FILL = '#E4DDF7'
LS_STROKE = '#5B3FA0'

TIMELINE_COLORS = {
  'ON': '#6AA84F', 'OFF': '#B7B7B7', 'RAMP_UP': '#F1C232', 'RAMP_DOWN': '#F1C232', 'PARTIAL': '#F1C232',
  'UNKNOWN': '#E06666', 'ERROR': '#CC0000', 'ACTIVE': '#E69138', 'INACTIVE': '#EEEEEE',
  'NO_SIGNAL': '#F3F3F3', 'ILLEGAL': '#CC0000', 'UNDETERMINED': '#E06666', '-': '#F3F3F3',
}


def lighten( hex_color, amount ):
  hex_color = hex_color.lstrip('#')
  r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
  r = int(r + (255 - r) * amount)
  g = int(g + (255 - g) * amount)
  b = int(b + (255 - b) * amount)
  return '#%02X%02X%02X' % (r, g, b)


def domain_colors( domain_names ):
  """domain -> (stroke colour, halo fill colour)."""
  out = {}
  for i, name in enumerate(domain_names):
    base = DOMAIN_PALETTE[i % len(DOMAIN_PALETTE)]
    out[name] = (base, lighten(base, 0.78))
  return out


def wire_width( kind, bits ):
  if( kind=='bus' ):
    return 3.2
  if( kind=='supply' ):
    return 2.4
  if( bits is not None and bits>1 ):
    return 2.0
  return 1.2


def state_color( value ):
  if( value is None ):
    return '#FFFFFF'
  if( value in TIMELINE_COLORS ):
    return TIMELINE_COLORS[value]
  palette = ['#9FC5E8', '#B6D7A8', '#FFE599', '#D5A6BD', '#A2C4C9', '#F9CB9C', '#B4A7D6']
  return palette[sum(ord(c) for c in str(value)) % len(palette)]


def gate_path( kind, clamp, x, y, w, h ):
  """SVG path data for an isolation / level shifter symbol in box (x, y, w, h)."""
  if( kind=='LS' ):
    return 'M %.1f %.1f L %.1f %.1f L %.1f %.1f Z' % (x, y, x + w, y + h / 2.0, x, y + h)
  if( clamp=='1' ):
    return ('M %.1f %.1f Q %.1f %.1f %.1f %.1f Q %.1f %.1f %.1f %.1f Q %.1f %.1f %.1f %.1f Z'
            % (x, y, x + w * 0.3, y + h / 2.0, x, y + h, x + w * 0.72, y + h, x + w, y + h / 2.0,
               x + w * 0.72, y, x, y))
  if( clamp in ('latch', 'Z', 'z') ):
    return 'M %.1f %.1f H %.1f V %.1f H %.1f Z' % (x, y, x + w, y + h, x)
  r = h / 2.0
  return ('M %.1f %.1f H %.1f A %.1f %.1f 0 0 1 %.1f %.1f H %.1f Z'
          % (x, y, x + w - r, r, r, x + w - r, y + h, x))


def open_fill( nest ):
  return OPEN_FILL[min(max(int(nest or 0), 0), len(OPEN_FILL) - 1)]
