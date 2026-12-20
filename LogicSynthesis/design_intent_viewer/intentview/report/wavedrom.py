"""WaveDrom (WaveJSON) export of the power sequence."""

import json

_STATE_WAVE = {
  'ON': '7', 'OFF': '2', 'RAMP_UP': '3', 'RAMP_DOWN': '3', 'PARTIAL': '3', 'UNKNOWN': 'x',
  'ACTIVE': '4', 'INACTIVE': '2', 'ILLEGAL': '9', 'ERROR': '9', 'NO_SIGNAL': 'z', None: 'x',
}

DEFAULT_GROUPS = ('Signals', 'Power domains', 'Isolation', 'Retention', 'Power states')


def _steps( tracks, t0, t1, max_steps ):
  times = {t0}
  for tk in tracks:
    for t in tk.times:
      if( t0<=t<t1 ):
        times.add(t)
  times = sorted(times)
  if( len(times)>max_steps ):
    times = times[:max_steps]
  return times


SKIP_KEYS = ('scenario:action',)


def build_wavejson( analysis, fmt_time, t0=0, t1=None, groups=DEFAULT_GROUPS, max_steps=32, title='' ):
  t1 = t1 if t1 is not None else analysis.end_time + 1
  by_group = analysis.track_groups()
  selected = []
  for g in groups:
    for tk in by_group.get(g, []):
      if( tk.key not in SKIP_KEYS ):
        selected.append((g, tk))
  steps = _steps([tk for _, tk in selected], t0, t1, max_steps)
  signal = [{'name': 'time', 'wave': '=' * len(steps), 'data': [fmt_time(t) for t in steps]}]
  current = None
  group_list = None
  for g, tk in selected:
    if( g!=current ):
      group_list = [g]
      signal.append(group_list)
      current = g
    wave = []
    data = []
    prev = object()
    for t in steps:
      v = tk.value_at(t)
      if( tk.kind=='signal' and tk.width==1 ):
        ch = 'x' if v is None else ('1' if v else '0')
        wave.append('.' if ch==prev else ch)
        prev = ch
        continue
      if( tk.kind=='signal' ):
        if( v==prev ):
          wave.append('.')
        elif( v is None ):
          wave.append('x')
        else:
          wave.append('=')
          data.append('%X' % v if isinstance(v, int) else str(v))
        prev = v
        continue
      if( v==prev ):
        wave.append('.')
        continue
      ch = _STATE_WAVE.get(v, '5')
      wave.append(ch)
      if( ch not in ('x', 'z') ):
        data.append(str(v))
      prev = v
    entry = {'name': tk.label, 'wave': ''.join(wave)}
    if( data ):
      entry['data'] = data
    group_list.append(entry)
  return {
    'signal': signal,
    'head': {'text': title or 'Power sequence'},
    'foot': {'text': 'one step per power event, %s .. %s' % (fmt_time(steps[0]), fmt_time(steps[-1]))},
    'config': {'hscale': 2},
  }


def write_wavedrom( wavejson, json_path, svg_path=None ):
  with open(json_path, 'w', encoding='utf-8') as fh:
    json.dump(wavejson, fh, indent=1)
  if( svg_path ):
    try:
      import wavedrom
    except ImportError:
      return False
    wavedrom.render(json.dumps(wavejson)).saveas(svg_path)
    return True
  return False
