"""WaveDrom (WaveJSON + SVG) of the representative signals of every SDC_DEMO block, sampled from the simulation.

  python3 doc/make_wavedrom.py            (from examples/sdc_demo, after make -C sim waves)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..'))

from intentview.wave import open_wave  # noqa: E402

TOP = 'tb_sdc_demo.u_sdc_demo.'
BLOCKS = [
  ('clkdiv', 'CLKDIV (u_clkdiv): clk_out = clk_in / 2 -> create_generated_clock CLK_DIV2 -divide_by 2', 40.0, 2.5, 26, [
    ('clk_in (CLK_SYS)', 'u_clkdiv.clk_in', 'clk'), ('rst_n', 'u_clkdiv.rst_n', 'bit'),
    ('clk_out (CLK_DIV2)', 'u_clkdiv.clk_out', 'clk')]),
  ('core_mac', 'CORE / MAC (u_core): mac_en every 2nd cycle -> acc is a 2-cycle path (set_multicycle_path 2 / 1)', 50.0,
   2.5, 26, [
     ('clk (CLK_SYS)', 'u_core.clk', 'clk'), ('din_vld', 'u_core.din_vld', 'bit'), ('din', 'u_core.din', 'hex'),
     ('mac_en', 'u_core.mac_en', 'bit'), ('u_mac.acc', 'u_core.u_mac.acc', 'hex'), ('dout', 'u_core.dout', 'hex'),
     ('dout_vld', 'u_core.dout_vld', 'bit'), ('test_mode (case 0)', 'u_core.test_mode', 'bit')]),
  ('slow_ctrl', 'SLOW_CTRL (u_slow_ctrl): coef_in from CLK_SYS captured on CLK_DIV2 (multicycle 2 -start)', 50.0, 2.5, 26, [
    ('clk_sys', 'clk_sys', 'clk'), ('clk (CLK_DIV2)', 'u_slow_ctrl.clk', 'clk'), ('coef_in', 'u_slow_ctrl.coef_in', 'hex'),
    ('coef_q', 'u_slow_ctrl.coef_q', 'hex'), ('slow_out', 'u_slow_ctrl.slow_out', 'hex')]),
  ('rx_if', 'RX_IF (u_rx_if): ext_din / ext_vld arrive 4 ns after clk_ext (set_input_delay -max 6 -min 1 -clock CLK_EXT)',
   80.0, 5.0, 28, [
     ('clk (CLK_EXT)', 'u_rx_if.clk', 'clk'), ('ext_vld', 'u_rx_if.ext_vld', 'bit'), ('ext_din', 'u_rx_if.ext_din', 'hex'),
     ('rx_data', 'u_rx_if.rx_data', 'hex'), ('rx_tgl', 'u_rx_if.rx_tgl', 'bit'), ('ext_ack', 'u_rx_if.ext_ack', 'bit')]),
  ('sync2', 'SYNC2 (u_sync2): rx_tgl (CLK_EXT) -> 2 flip-flops on CLK_SYS (cut by set_clock_groups -asynchronous)', 170.0,
   2.5, 30, [
     ('clk_ext', 'clk_ext', 'clk'), ('d = rx_tgl (CLK_EXT)', 'u_sync2.d', 'bit'), ('clk (CLK_SYS)', 'u_sync2.clk', 'clk'),
     ('ff[1:0]', 'u_sync2.ff', 'hex'), ('q', 'u_sync2.q', 'bit')]),
]


def sample( tr, t ):
  v = tr.value_at(t)
  return v


def wave_of( tr, times, kind ):
  wave = ''
  data = []
  prev = object()
  for t in times:
    v = sample(tr, t)
    if( v==prev ):
      wave += '.'
      continue
    prev = v
    if( v is None ):
      wave += 'x'
    elif( kind=='clk' ):
      wave += 'h' if v else 'l'
    elif( kind=='bit' ):
      wave += '1' if v else '0'
    else:
      wave += '='
      data.append('%X' % v if isinstance(v, int) else str(v))
  out = {'wave': wave}
  if( data ):
    out['data'] = data
  return out


def main():
  vcd = os.path.join(HERE, '..', 'wave', 'sdc_demo.vcd')
  w = open_wave(vcd)
  names = [TOP + n for b in BLOCKS for _, n, _ in b[5]]
  traces = w.load(sorted(set(names)))
  scale = 1e6 / w.fs_per_tick
  for name, head, t0, step, n, sigs in BLOCKS:
    times = [int(round((t0 + k * step) * scale)) for k in range(n)]
    signal = []
    for label, path, kind in sigs:
      item = {'name': label}
      item.update(wave_of(traces[TOP + path], times, kind))
      signal.append(item)
    wj = {'signal': signal, 'head': {'text': head},
          'foot': {'text': '%g ns .. %g ns, step %g ns (sampled from wave/sdc_demo.vcd)' % (t0, t0 + (n - 1) * step, step)},
          'config': {'hscale': 1}}
    path = os.path.join(HERE, 'wavedrom', name + '.json')
    with open(path, 'w', encoding='utf-8') as fh:
      json.dump(wj, fh, indent=1)
    try:
      import wavedrom
      wavedrom.render(json.dumps(wj)).saveas(os.path.join(HERE, 'wavedrom', name + '.svg'))
    except ImportError:
      print('wavedrom (pip install wavedrom) not installed: JSON only')
    print('written', path)


if __name__=='__main__':
  main()
