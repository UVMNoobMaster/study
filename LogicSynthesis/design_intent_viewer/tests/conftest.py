import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DEMO = os.path.join(ROOT, 'examples', 'lp_demo')
TOP_UPF = os.path.join(DEMO, 'design', 'ip', 'LP_DEMO', 'upf', 'design_rtl.upf')
FILELIST = os.path.join(DEMO, 'sim', 'design_rtl.f')
WAVE_OK = os.path.join(DEMO, 'wave', 'lp_demo.vcd')
WAVE_BUG = os.path.join(DEMO, 'wave', 'lp_demo_bug.vcd')
WAVE_FST = os.path.join(DEMO, 'wave', 'lp_demo.fst')
WAVE_VL = os.path.join(DEMO, 'wave', 'lp_demo_verilator.fst')


@pytest.fixture(scope='session')
def pi():
  from intentview.upf.builder import load_upf
  return load_upf(TOP_UPF, backend='mini')


@pytest.fixture(scope='session')
def network( pi ):
  from intentview.power.supply import SupplyNetwork
  return SupplyNetwork(pi)


@pytest.fixture(scope='session')
def design():
  from intentview.design import load_design
  return load_design(filelists=[FILELIST], backend='builtin')
