"""Schematic zoom: only the block diagram is scaled (GUI pane and HTML report)."""

import os
import re
import shutil
import subprocess

import pytest

from conftest import DEMO

SESSION = os.path.join(DEMO, 'upfview_lp_demo.json')


@pytest.fixture(scope='module')
def window():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  from intentview.gui.app import MainWindow
  from intentview.session import SessionConfig
  app = QApplication.instance() or QApplication([])
  w = MainWindow()
  w.resize(1500, 980)
  w.show()
  app.processEvents()
  w.load_config(SessionConfig.load(SESSION), sync=True)
  app.processEvents()
  yield w, app
  w.close()


def test_zoom_out_gives_space_to_timeline( window ):
  w, app = window
  pane = w.schematic_pane
  pane.act_fit.trigger()
  app.processEvents()
  h0, t0 = w.split.sizes()
  z0 = w.schematic.zoom_level()
  assert pane.spin.value()==round(z0 * 100)
  pane.act_zoom_out.trigger()
  app.processEvents()
  h1, t1 = w.split.sizes()
  assert w.schematic.zoom_level()==pytest.approx(z0 / 1.25, rel=1e-3)
  assert h1<h0 and t1>t0 and h0 + t0==h1 + t1
  assert abs(h1 - pane.preferred_height())<=1


def test_zoom_in_is_capped_by_the_pane_maximum( window ):
  w, app = window
  pane = w.schematic_pane
  for _ in range(6):
    pane.act_zoom_in.trigger()
  app.processEvents()
  assert w.split.sizes()[0]==w._sch_limit()[0]
  pane.view.set_zoom(100.0)
  assert pane.view.zoom_level()==pytest.approx(pane.view.MAX_ZOOM)
  pane.view.set_zoom(0.0001)
  assert pane.view.zoom_level()==pytest.approx(pane.view.MIN_ZOOM)


def test_user_drag_sets_the_maximum_and_fit_respects_it( window ):
  w, app = window
  pane = w.schematic_pane
  w.split.moveSplitter(260, 1)
  app.processEvents()
  assert w.sch_max==w.split.sizes()[0]
  pane.act_fit.trigger()
  app.processEvents()
  assert w.split.sizes()[0]<=w.sch_max
  w_c, h_c = pane.view.content_size()
  assert h_c<=w.sch_max - pane.chrome_height()


def test_auto_height_off_keeps_the_pane( window ):
  w, app = window
  pane = w.schematic_pane
  pane.act_auto.trigger()
  assert not pane.auto_height
  app.processEvents()
  before = w.split.sizes()[0]
  pane.act_zoom_out.trigger()
  pane.act_zoom_out.trigger()
  app.processEvents()
  assert w.split.sizes()[0]==before
  pane.act_auto.trigger()
  app.processEvents()
  assert pane.auto_height and w.split.sizes()[0]<before


def test_spin_box_and_unique_shortcuts( window ):
  w, app = window
  pane = w.schematic_pane
  pane.spin.setValue(150)
  app.processEvents()
  assert pane.view.zoom_level()==pytest.approx(1.5)
  pane.act_100.trigger()
  assert pane.view.zoom_level()==pytest.approx(1.0)
  from PySide6.QtGui import QAction
  seen = {}
  acts = w.findChildren(QAction)
  for a in acts:
    for seq in a.shortcuts():
      key = seq.toString()
      assert key not in seen or seen[key] is a, 'shortcut %s used twice' % key
      seen[key] = a


def test_report_has_schematic_zoom( tmp_path ):
  from intentview.session import Session, SessionConfig
  from intentview.report.html import build_report
  s = Session(SessionConfig.load(SESSION)).load()
  html = build_report(s)
  assert 'id="schzp"' in html and 'id="schauto"' in html and 'function schFit' in html
  boxes = re.findall(r'<div class="schvp" data-w="([0-9.]+)" data-h="([0-9.]+)"><svg[^>]*viewBox=\'0 0 ([0-9.]+) ([0-9.]+)\'', html)
  assert len(boxes)==len(s.scope_paths()) + 1
  assert all(a==c and b==d for a, b, c, d in boxes)
  node = shutil.which('node')
  if( node is None ):
    pytest.skip('node not installed: JavaScript syntax not checked')
  js = tmp_path / 'r.js'
  js.write_text(re.findall(r'<script>(.*?)</script>', html, re.S)[-1], encoding='utf-8')
  r = subprocess.run([node, '--check', str(js)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace')
  assert r.returncode==0, r.stderr
