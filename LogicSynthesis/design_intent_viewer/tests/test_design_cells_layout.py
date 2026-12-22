import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from conftest import DEMO, FILELIST, TOP_UPF, WAVE_BUG
from intentview.design import load_design, slang_loader
from intentview.power.cells import plan_cells
from intentview.schematic.build import PowerNetworkView, ScopeView

TRICKY_SV = r'''
`define W 4
`ifdef NOT_DEFINED
module should_not_exist(input a); endmodule
`endif
module leaf #(parameter int N = 2, parameter M = N*2) (
  input  logic [N-1:0] a,   // input a
  output logic [M-1:0] y    // output y
);
  assign y = {a, a};
endmodule
module nonansi(clk, d, q);
  input clk;
  input [`W-1:0] d;
  output reg [`W-1:0] q;
  always @(posedge clk) if (d) q <= d; else q <= 0;
endmodule
module top(input logic clk, input logic [3:0] din, output logic [7:0] dout, output logic [3:0] q2);
  logic [3:0] mid;
  wire [3:0] alias_w;
  assign alias_w = mid;
  leaf #(.N(4)) u_leaf (.a(din), .y(dout));
  nonansi u_nonansi (clk, din, mid);
  nonansi u_star (.clk, .d(alias_w), .q(q2));
  generate
    for (genvar i = 0; i < 2; i++) begin : g_blk
      leaf u_g (.a(din[1:0]), .y());
    end
  endgenerate
  function automatic int f(int x); return x + 1; endfunction
  always_comb begin
    case (din) 4'h0: ; default: ; endcase
  end
endmodule
'''


def test_builtin_parser_tricky( tmp_path ):
  f = tmp_path / 't.sv'
  f.write_text(TRICKY_SV)
  db = load_design([str(f)], backend='builtin')
  top = db.top
  assert top.module=='top' and 'should_not_exist' not in [c.module for c in top.walk()]
  leaf = db.find('u_leaf')
  assert [(p.name, p.direction, p.width) for p in leaf.ports]==[('a', 'in', 4), ('y', 'out', 8)]
  assert leaf.ports[0].comment=='input a'
  na = db.find('u_nonansi')
  assert [(p.name, p.direction, p.width) for p in na.ports]==[('clk', 'in', 1), ('d', 'in', 4), ('q', 'out', 4)]
  assert na.conns['q'].nets==['mid']
  assert db.find('u_star').conns['clk'].nets==['clk']
  assert ('alias_w', 'mid') in top.aliases
  assert db.find('g_blk[*]/u_g') is not None


@pytest.mark.skipif(not slang_loader.available(), reason='pyslang not installed')
def test_builtin_matches_slang_on_demo():
  a = load_design(filelists=[FILELIST], backend='builtin')
  b = load_design(filelists=[FILELIST], backend='slang')

  def sig( db ):
    return [(n.path, n.module, [(p.name, p.direction, p.width, p.comment) for p in n.ports],
             {k: sorted(c.nets) for k, c in n.conns.items()}) for n in db.top.walk()]

  assert sig(a)==sig(b)


def test_cell_plan( pi, network, design ):
  plan = plan_cells(pi, network, design)
  assert plan.domain_of['u_pmu/u_pwr_fsm_0']=='PD_AON'
  cells = {(k, c.kind, c.name, c.placement, c.clamp) for k, v in plan.port_cells.items() for c in v}
  assert (('u_cpu_core', 'cpu_data'), 'ISO', 'ISO_CPU', 'outside', '0') in cells
  assert (('u_cpu_core', 'cpu_irq_n'), 'ISO', 'ISO_CPU_IRQ', 'outside', '1') in cells
  assert (('u_dsp_core', 'dsp_vld'), 'ISO', 'ISO_DSP_OUT', 'inside', '0') in cells
  assert (('u_dsp_core', 'dsp_vld'), 'LS', 'LS_DSP_OUT', 'outside', '') in cells
  assert (('u_dsp_core', 'i_data'), 'LS', 'LS_DSP_IN', 'inside', '') in cells
  assert not any(c.name=='ISO_CPU' for c in plan.port_cells[('u_cpu_core', 'cpu_irq_n')])
  assert plan.issues==[]
  assert [b.kind for b in plan.badges['u_cpu_core']]==['RET', 'PSW']


def test_missing_isolation_detected( tmp_path, design ):
  from intentview.power.supply import SupplyNetwork
  from intentview.upf.builder import load_upf
  text = open(TOP_UPF).read()
  start = text.index('set_isolation ISO_CPU ')
  end = text.index('# retention', start) if '# retention' in text[start:] else text.index('set_retention', start)
  stripped = text[:start] + text[end:]
  stripped = stripped.replace('map_isolation_cell     ISO_CPU     -domain PD_CPU            -lib_cells {ISO_AND_X1}', '')
  stripped = stripped.replace('map_isolation_cell     ISO_CPU_IRQ -domain PD_CPU            -lib_cells {ISO_OR_X1}', '')
  stripped = stripped.replace('[file join $UPF_DIR ../../DSP_CORE', '[file join %s ../../DSP_CORE' % os.path.dirname(TOP_UPF))
  f = tmp_path / 'no_iso.upf'
  f.write_text(stripped)
  pi2 = load_upf(str(f), backend='mini')
  plan = plan_cells(pi2, SupplyNetwork(pi2), design)
  missing = [i for i in plan.issues if i.code=='MISSING_ISOLATION']
  assert any('u_cpu_core/cpu_data' in i.message for i in missing)


def _check_geometry( geo ):
  for w in geo.wires:
    for (x1, y1), (x2, y2) in w.segments:
      assert abs(x1 - x2)<1e-6 or abs(y1 - y2)<1e-6, 'non orthogonal segment in %s' % w.net
  horiz = []
  for w in geo.wires:
    for (x1, y1), (x2, y2) in w.segments:
      if( abs(y1 - y2)<1e-6 and abs(x1 - x2)>1e-6 ):
        horiz.append((round(y1, 1), min(x1, x2), max(x1, x2), w.net))
  horiz.sort()
  for i in range(len(horiz)):
    for j in range(i + 1, len(horiz)):
      a = horiz[i]
      b = horiz[j]
      if( b[0]!=a[0] ):
        break
      if( a[3]!=b[3] ):
        assert min(a[2], b[2]) - max(a[1], b[1])<=0.5, 'overlap of %s and %s at y=%s' % (a[3], b[3], a[0])


def test_layout_invariants( pi, network, design ):
  plan = plan_cells(pi, network, design)
  for path in ('', 'u_pmu', 'u_dsp_core'):
    geo = ScopeView(design, plan, path, pi, network).geometry()
    _check_geometry(geo)
    assert geo.frame is not None
  geo = ScopeView(design, plan, '', pi, network).geometry()
  assert len(geo.junctions)>=3 and len(geo.decos)==14
  _check_geometry(PowerNetworkView(pi, network).geometry())


def test_cli_end_to_end( tmp_path ):
  cfg = os.path.join(DEMO, 'upfview_lp_demo.json')
  env = dict(os.environ, PYTHONPATH=os.path.dirname(DEMO.rstrip('/').rsplit('/examples', 1)[0] + '/x'))
  env['PYTHONPATH'] = DEMO.rsplit('/examples', 1)[0]
  bug = subprocess.run([sys.executable, '-m', 'intentview.upf', 'check', '-c', cfg, '--upf-backend', 'mini'],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', env=env)
  assert bug.returncode==1 and 'ISO_NOT_ENABLED' in bug.stdout
  ok = subprocess.run([sys.executable, '-m', 'intentview.upf', 'check', '-c', cfg, '--wave',
                       os.path.join(DEMO, 'wave', 'lp_demo.vcd')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', env=env)
  assert ok.returncode==0
  out = tmp_path / 'r.html'
  dio = tmp_path / 'r.drawio'
  r = subprocess.run([sys.executable, '-m', 'intentview.upf', 'report', '-c', cfg, '-o', str(out), '--drawio', str(dio),
                      '--svg-dir', str(tmp_path / 'svg'), '--wavedrom', str(tmp_path / 'w.json')],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', env=env)
  assert r.returncode==0, r.stderr
  root = ET.parse(str(dio)).getroot()
  assert root.tag=='mxfile' and len(root.findall('diagram'))==3
  html = out.read_text()
  assert 'ISO_NOT_ENABLED' in html and 'data-iso=' in html and 'upfdata' in html
  for f in os.listdir(tmp_path / 'svg'):
    ET.parse(str(tmp_path / 'svg' / f))
  assert os.path.isfile(str(tmp_path / 'w.json'))
  _ = WAVE_BUG
