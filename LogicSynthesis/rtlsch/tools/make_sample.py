#!/usr/bin/env python3
"""Make sample/soc_top_schematic.html from the sample RTL, UPF and SDC, and
save its figure in every format through the page, as a user does it: with the
stored view, arranged for 16:9. The files are written to sample/export/.
Make sample/testbench_schematic.html from the sample project, and
sample/isp_top_stages.html, sample/cell_examples.html and
sample/isp_top_dft.html from the samples with stages, with cells and with test
circuits, too.

usage: pip install playwright && python3 tools/make_sample.py
"""
import os
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "sample")
PAGE = os.path.join(SAMPLE, "soc_top_schematic.html")
SIM = "sample/project/verif/project/sim/"
# format and options: number of the choice in the window
FILES = (("svg", {}), ("png", {"scale": 1}), ("jpg", {"scale": 1}), ("pdf", {"paper": 0}), ("drawio", {"wrap": 0}), ("pptx", {"kind": 0, "slide": 0}), ("xlsx", {"kind": 0}), ("docx", {"kind": 0, "sheet": 0}))


def rtlsch(*args):
  """Paths in the page shall not depend on the place of this folder."""
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), *args], cwd=ROOT, check=True, env={k: v for k, v in os.environ.items() if k!="UVM_HOME"})


def main():
  out = os.path.join(SAMPLE, "export")
  os.makedirs(out, exist_ok=True)
  rtlsch("--top", "soc_top", "sample/rtl", "--upf", "sample/upf/soc_top.upf", "--sdc", "sample/sdc/soc_top.sdc", "-o", PAGE)
  rtlsch("-F", SIM+"bulid/design_rtl.f", "-F", SIM+"bulid/testbench.f", "+UVM_TESTNAME=img_ss__crop", "--upf", SIM+"upf/testbench.upf", "--title", "img_ss testbench", "-o", os.path.join(SAMPLE, "testbench_schematic.html"))
  rtlsch("sample/flow/rtl", "--flow", "sample/flow/isp_top_flow.tcl", "-o", os.path.join(SAMPLE, "isp_top_stages.html"))
  rtlsch("sample/cells/rtl", "--flow", "sample/cells/cell_examples_flow.tcl", "-o", os.path.join(SAMPLE, "cell_examples.html"))
  rtlsch("-F", "sample/dft/sim/dft.f", "--top", "isp_top", "--flow", "sample/dft/isp_dft_flow.tcl", "--view", "sample/dft/isp_dft_view.json", "--title", "isp_top with test circuits", "-o", os.path.join(SAMPLE, "isp_top_dft.html"))
  with sync_playwright() as play:
    browser = play.chromium.launch()
    page = browser.new_page(viewport={"width": 1500, "height": 900})
    page.goto("file://"+PAGE)

    def settle():
      page.wait_for_timeout(200)
      page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
      page.wait_for_timeout(500)

    settle()
    page.locator("#file").set_input_files(os.path.join(SAMPLE, "soc_top_view.json"))
    settle()
    page.locator("#bTidy").click()
    page.locator('#pop [data-fr="16:9"]').click()
    settle()
    for kind, options in FILES:
      page.locator("#bOut").click()
      page.locator("#out [data-ox="+kind+"]").click()
      for key, i in options.items():
        page.locator('#out [data-oo=%s][data-i="%d"]' % (key, i)).click()
      with page.expect_download(timeout=60000) as info:
        page.locator("#out [data-os]").click()
      info.value.save_as(os.path.join(out, info.value.suggested_filename))
      page.wait_for_timeout(200)
      print("wrote sample/export/"+info.value.suggested_filename)
    browser.close()


main()
