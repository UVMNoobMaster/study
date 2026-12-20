"""Pseudo scenario files (.pseq): parser, runner and automatic tour.

Syntax (one command per line, '#' starts a comment, times default to ns)::

  option step 10ns | ack_delay 50ns | pulse 10ns | hold 200ns | auto_ack on/off
  init   <state>                 initial state at t = 0 (PST state, OBJ.STATE or all_on)
  goto   <state>                 go to a PST / add_power_state state through legal states
  domain <domain> on|off         switch one domain's supply (power switch or supply port)
  supply <port> on|off|<state>|<volt>   top-level supply port
  set    <signal> <value>        drive a control signal directly (bug injection)
  pulse  <signal> [width]        toggle a signal and back
  wait   <time>  / hold [time]   let time pass
  label  <text>                  annotation on the timeline
  at <time> <command ...>        absolute time; a file made only of 'at' lines is sorted by time
"""

import shlex
from dataclasses import dataclass, field

from .planner import PseudoPlanner, parse_ticks, parse_value

COMMANDS = ('option', 'init', 'goto', 'domain', 'supply', 'set', 'pulse', 'wait', 'hold', 'label')


@dataclass
class ScenarioCmd:
  line: int
  name: str
  args: list = field(default_factory=list)
  at: object = None
  text: str = ''


def parse_scenario( text ):
  """Return (commands, [(line, message)])."""
  cmds = []
  errors = []
  for i, raw in enumerate((text or '').splitlines(), 1):
    stripped = raw.strip()
    if( not stripped or stripped.startswith('#') ):
      continue
    try:
      toks = shlex.split(raw, comments=True)
    except ValueError as exc:
      errors.append((i, 'cannot parse "%s": %s' % (stripped, exc)))
      continue
    if( not toks ):
      continue
    at = None
    if( toks[0].lower()=='at' ):
      if( len(toks)<3 ):
        errors.append((i, '"at" needs a time and a command'))
        continue
      try:
        at = parse_ticks(toks[1])
      except ValueError as exc:
        errors.append((i, str(exc)))
        continue
      toks = toks[2:]
    name = toks[0].lower()
    if( name not in COMMANDS ):
      errors.append((i, 'unknown command "%s" (%s)' % (toks[0], ', '.join(COMMANDS))))
      continue
    cmds.append(ScenarioCmd(i, name, toks[1:], at, stripped))
  return cmds, errors


def scenario_supplies( cmds ):
  """Supply ports a scenario switches (they become controllable even without an off state)."""
  out = set()
  for c in cmds:
    if( c.name=='supply' and c.args ):
      out.add(c.args[0])
    if( c.name=='set' and c.args and c.args[0].startswith('upf_supply/') ):
      out.add(c.args[0].split('/', 1)[1])
  return out


def _need( c, lo, hi=None ):
  hi = lo if hi is None else hi
  if( not (lo<=len(c.args)<=hi) ):
    if( lo==hi ):
      raise ValueError('%s needs %d argument(s)' % (c.name, lo))
    raise ValueError('%s needs %d to %d arguments' % (c.name, lo, hi))


def _exec( planner, c ):
  a = c.args
  if( c.name=='option' ):
    _need(c, 2)
    planner.opts.set(a[0], a[1])
  elif( c.name=='goto' ):
    _need(c, 1)
    planner.cmd_goto(a[0])
  elif( c.name=='domain' ):
    _need(c, 2)
    if( a[1].lower() not in ('on', 'off', '1', '0') ):
      raise ValueError('domain %s: expected on or off, got "%s"' % (a[0], a[1]))
    planner.cmd_domain(a[0], a[1].lower() in ('on', '1'))
  elif( c.name=='supply' ):
    _need(c, 2)
    planner.cmd_supply(a[0], a[1])
  elif( c.name=='set' ):
    _need(c, 2)
    planner.cmd_set(a[0], parse_value(a[1]))
  elif( c.name=='pulse' ):
    _need(c, 1, 2)
    planner.cmd_pulse(a[0], parse_ticks(a[1]) if len(a)>1 else planner.opts.pulse)
  elif( c.name in ('wait', 'hold') ):
    _need(c, 0, 1)
    planner.cmd_wait(parse_ticks(a[0]) if a else planner.opts.hold, c.name)
  elif( c.name=='label' ):
    planner.cmd_label(' '.join(a))
  elif( c.name=='init' ):
    raise ValueError('init must be the first command (ignored here)')


def run_scenario( planner, cmds, errors=() ):
  """Execute parsed commands on a fresh planner."""
  for line, msg in errors:
    planner.line = line
    planner.issue('PSEUDO_SCENARIO_ERROR', 'error', 'line %d: %s' % (line, msg), time=0)
  inits = [c for c in cmds if c.name=='init']
  actions = [c for c in cmds if c.name not in ('init', 'option')]
  absolute = bool(actions) and all(c.at is not None for c in actions)
  first_action = min([c.line for c in actions] + [1 << 30])
  pre = [c for c in cmds if c.name=='option' and (absolute or c.line<first_action)]
  for c in pre:
    planner.line = c.line
    try:
      _exec(planner, c)
    except ValueError as exc:
      planner.issue('PSEUDO_SCENARIO_ERROR', 'error', 'line %d: %s' % (c.line, exc), time=0)
  init = inits[0] if inits else None
  planner.line = init.line if init else 0
  planner.initialize(init.args[0] if (init is not None and init.args) else 'auto')
  for extra in inits[1:]:
    planner.issue('PSEUDO_SCENARIO_ERROR', 'warning', 'line %d: only the first init is used' % extra.line, time=0)
  if( init is not None and init.at not in (None, 0) ):
    planner.issue('PSEUDO_SCENARIO_ERROR', 'warning', 'line %d: init is always at t = 0' % init.line, time=0)
  planner.check_reachability()
  planner.low_level = absolute
  if( absolute ):
    seq = sorted(actions, key=lambda c: c.at)
  else:
    seq = [c for c in cmds if c.name!='init' and c not in pre]
    if( seq and seq[0].at is None ):
      planner.advance(planner.opts.hold, idle=True)
  for c in seq:
    planner.line = c.line
    if( c.at is not None ):
      if( c.at<planner.t ):
        planner.issue('PSEUDO_TIME_SHIFTED', 'info', 'line %d: "at %s" is earlier than the end of the previous command; run at %s'
                      % (c.line, _fmt(c.at), _fmt(planner.t)))
      else:
        planner.advance_to(c.at)
    try:
      _exec(planner, c)
    except ValueError as exc:
      planner.issue('PSEUDO_SCENARIO_ERROR', 'error', 'line %d: %s' % (c.line, exc))
  return planner


def _fmt( t ):
  from .planner import fmt_time
  return fmt_time(t)


def auto_scenario( planner ):
  """Scenario text that visits every PST state and power-cycles every other switchable supply."""
  pi = planner.pi
  init = planner.default_init()
  lines = ['# upfview automatic pseudo scenario / 自動生成した疑似シナリオ',
           '#   UPF の PST 状態を定義順に巡回し、PST に無い電源スイッチ / 電源ポートは 1 回ずつ ON/OFF します。',
           '#   各 goto の順序 (isolation -> save -> switch off -> ack / switch on -> ack -> restore -> isolation 解除)',
           '#   と、複数ドメインを切り替えるときの経路 (正当な PST 状態だけを通る) は upfview が UPF から決めます。',
           '#   このファイルを編集して --scenario に渡すと、任意の遷移やバグ注入 (set / at) を試せます。', '']
  lines += planner.opts.as_lines()
  lines.append('')
  lines.append('init %s' % init)
  covered = set()
  for pst in pi.psts.values():
    for sup in pst.supplies:
      grp = planner.net.group_of_net(sup)
      if( grp is not None ):
        covered.add(grp.gid)
    names = list(pst.states.keys())
    for sname in names:
      if( sname!=init ):
        lines.append('goto %s' % sname)
    if( len(names)>1 and init in names ):
      lines.append('goto %s' % init)
  done = set()
  for dom in pi.domains.values():
    grp = planner.net.domain_power_group(dom)
    if( grp is None ):
      continue
    c = planner.controls.get(grp.gid)
    if( c is None or not c.toggleable or grp.gid in covered or grp.gid in done ):
      continue
    done.add(grp.gid)
    lines.append('domain %s off' % dom.name)
    lines.append('domain %s on' % dom.name)
  for gid, c in planner.controls.items():
    if( c.kind=='supply' and gid not in covered and gid not in done ):
      done.add(gid)
      lines.append('supply %s off' % c.name)
      lines.append('supply %s on' % c.name)
  return '\n'.join(lines) + '\n'


def execute( pi, network, text, name='', plan=None, design=None, options=None, top=None ):
  cmds, errors = parse_scenario(text)
  planner = PseudoPlanner(pi, network, plan, design, options, top, extra_supplies=scenario_supplies(cmds))
  run_scenario(planner, cmds, errors)
  return planner.build(text, name)
