"""Pseudo waveform mode: check UPF (+ RTL) power sequencing without a simulation."""

from .planner import (FS_PER_TICK, PseudoIssue, PseudoOptions, PseudoPlanner, PseudoResult, PseudoStep,
                      fmt_ns, fmt_time, parse_ticks)
from .scenario import auto_scenario, execute, parse_scenario, run_scenario
from .wavedb import PseudoWaveDB, write_vcd

__all__ = ['FS_PER_TICK', 'PseudoIssue', 'PseudoOptions', 'PseudoPlanner', 'PseudoResult', 'PseudoStep',
           'PseudoWaveDB', 'auto_scenario', 'execute', 'fmt_ns', 'fmt_time', 'parse_scenario', 'parse_ticks',
           'run_pseudo', 'run_scenario', 'write_vcd']


def run_pseudo( pi, network, plan=None, design=None, scenario_text='', scenario_name='', options=None, top=None,
                analyze=None ):
  """Generate the pseudo waveform.

  With no scenario the automatic tour is used; if ``analyze`` (result ->
  analysis) is given, add_power_state states that the tour did not pass
  through are appended as explicit ``goto`` targets and the tour is rerun.
  """
  from ..power.coverage import power_state_coverage
  auto = not (scenario_text or '').strip()
  if( auto ):
    base = PseudoPlanner(pi, network, plan, design, options, top)
    text = auto_scenario(base)
    name = 'auto'
  else:
    text = scenario_text
    name = scenario_name or 'scenario'
  res = execute(pi, network, text, name, plan, design, options, top)
  if( auto and analyze is not None and pi.power_states ):
    analysis = analyze(res)
    states, _ = power_state_coverage(pi, analysis)
    missing = [(s.obj, s.state) for s in states if s.kind=='power state' and s.defined and not s.hits]
    if( missing ):
      extra = ['', '# add_power_state の状態のうち、上の巡回で通過しなかったもの']
      for obj, st in missing:
        extra.append('goto %s.%s' % (obj, st))
        extra.append('goto %s' % (res.init_target or 'all_on'))
      text = text + '\n'.join(extra) + '\n'
      res = execute(pi, network, text, name, plan, design, options, top)
  return res
