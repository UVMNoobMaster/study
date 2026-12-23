"""Cadence waveform databases: SHM (SST2: Xcelium / SimVision) and VWDB (Verisium Waveform Database).

Both formats are proprietary (their layout is not published), so they are read through the converter that comes
with the Cadence installation, once per database:

  waves.shm  (waves.trn + waves.dsn)  --simvisdbutil-->  VCD  -->  VCD reader (pywellen / pure Python)
  waves.vwdb                          --vwdb2vcd------>  VCD  -->  VCD reader

The VCD is kept in a cache folder and used again while the files of the database do not change.

Where the converter is looked for (the first one found is used):
  1. the setting  "wave_convert": {"simvisdbutil": PATH, "vwdb2vcd": PATH}  (session file / --wave-convert)
  2. the environment variables INTENTVIEW_SIMVISDBUTIL / INTENTVIEW_VWDB2VCD
  3. PATH
  4. <root>/tools/bin (tools.lnx86/bin, bin) of XCELIUM_HOME, XLM_ROOT, CDS_INST_DIR, VERISIUM_DEBUG_ROOT,
     VERISIUM_DEBUG_HOME
  5. the folder of xrun found on PATH (and its ../tools/bin)

simvisdbutil is called as  simvisdbutil DB -vcd -output OUT.vcd -overwrite [-signal NAME ...].
The arguments of vwdb2vcd are not published; they can be given as a pattern ("vwdb2vcd_args", {db} = the VWDB,
{vcd} = the VCD to write).  Without a pattern the usual forms are tried in turn and the one that writes the VCD
is remembered in the cache folder.
"""

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time

SHM = 'SHM'
VWDB = 'VWDB'

TOOL = {SHM: 'simvisdbutil', VWDB: 'vwdb2vcd'}
ENV_TOOL = {SHM: 'INTENTVIEW_SIMVISDBUTIL', VWDB: 'INTENTVIEW_VWDB2VCD'}
ENV_VWDB_ARGS = 'INTENTVIEW_VWDB2VCD_ARGS'
ENV_CACHE = 'INTENTVIEW_CACHE'
ROOT_VARS = ('XCELIUM_HOME', 'XLM_ROOT', 'CDS_INST_DIR', 'VERISIUM_DEBUG_ROOT', 'VERISIUM_DEBUG_HOME')
ROOT_SUBDIRS = ('tools/bin', 'tools.lnx86/bin', 'bin')
# vwdb2vcd: forms tried in this order when no pattern is given (the first that writes a VCD wins and is remembered)
VWDB_ARG_CANDIDATES = (
  '{db} -output {vcd}',
  '{db} -o {vcd}',
  '-vwdb {db} -vcd {vcd}',
  '-i {db} -o {vcd}',
  '{db} {vcd}',
  '{db}',
)
SETTING_KEYS = ('simvisdbutil', 'vwdb2vcd', 'vwdb2vcd_args', 'simvisdbutil_args', 'signals', 'cache_dir',
                'timeout', 'max_cache')
MAX_CACHE = 8                      # converted databases kept in the cache folder
DIAG_RE = re.compile(r'\*([EF]),')  # Cadence messages: *E,CODE: ... (error)  *F,CODE: ... (fatal)
KIND_JA = {SHM: 'SHM', VWDB: 'VWDB'}


class CadenceWaveError( RuntimeError ):
  """The Cadence database could not be converted (the message says why and what to do, in Japanese)."""


class Conversion:
  """Result of converting one database: the VCD and how it was made."""

  def __init__( self, kind, db, vcd, tool, command, cached, warnings, log ):
    self.kind = kind
    self.db = db
    self.vcd = vcd
    self.tool = tool
    self.command = command
    self.cached = cached
    self.warnings = warnings
    self.log = log


# ----- settings -----------------------------------------------------------------------------------------------------
def settings( opts ):
  """The wave_convert settings as a dict (keys of SETTING_KEYS); accepts None and 'KEY=VALUE' lists."""
  if( not opts ):
    return {}
  if( isinstance(opts, (list, tuple)) ):
    out = {}
    for item in opts:
      k, _, v = str(item).partition('=')
      out[k.strip()] = v.strip()
    opts = out
  out = dict(opts)
  sig = out.get('signals')
  if( isinstance(sig, str) ):
    out['signals'] = [s for s in re.split(r'[\s,]+', sig) if s]
  return out


def check_settings( opts ):
  """Names of unknown keys (typos) in the wave_convert settings."""
  return sorted(k for k in settings(opts) if k not in SETTING_KEYS)


# ----- what is it -----------------------------------------------------------------------------------------------------
def _has( folder, exts ):
  try:
    names = os.listdir(folder)
  except OSError:
    return []
  return sorted(n for n in names if os.path.splitext(n)[1].lower() in exts)


def detect( path ):
  """(kind, database) for a Cadence waveform database, (None, path) for anything else.

  SHM : a folder *.shm (holding *.trn / *.dsn), one of its .trn / .dsn files, or the .trn / .dsn of an SST2 pair
  VWDB: a folder *.vwdb or any path inside it, or a folder *.shm that holds only a *.vwdb (waves.shm/waves_ida.vwdb)
  """
  if( not path ):
    return None, path
  p = os.path.abspath(os.path.expanduser(str(path)))
  parts = p.split(os.sep)
  for i in range(1, len(parts) + 1):
    head = os.sep.join(parts[:i]) or os.sep
    if( head.lower().endswith('.vwdb') ):
      return VWDB, head
  ext = os.path.splitext(p)[1].lower()
  if( os.path.isdir(p) ):
    if( _has(p, ('.trn', '.dsn')) ):
      return SHM, p
    if( ext=='.shm' ):
      inner = _has(p, ('.vwdb',))
      return (VWDB, os.path.join(p, inner[0])) if inner else (SHM, p)
    return None, path
  if( ext in ('.trn', '.dsn') ):
    folder = os.path.dirname(p)
    if( folder.lower().endswith('.shm') ):
      return SHM, folder
    if( ext=='.dsn' ):
      trn = os.path.splitext(p)[0] + '.trn'
      if( os.path.exists(trn) ):
        return SHM, trn
    return SHM, p
  if( ext=='.shm' ):
    return SHM, p
  return None, path


def is_cadence( path ):
  return detect(path)[0] is not None


# ----- where is the converter -----------------------------------------------------------------------------------------
def _executable( path ):
  return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def find_tool( kind, opts=None ):
  """(path or None, places looked at) of the converter for kind (SHM: simvisdbutil, VWDB: vwdb2vcd)."""
  name = TOOL[kind]
  opts = settings(opts)
  tried = []
  for label, given in (('設定 wave_convert.%s' % name, opts.get(name)),
                       ('環境変数 %s' % ENV_TOOL[kind], os.environ.get(ENV_TOOL[kind]))):
    if( given ):
      given = os.path.expanduser(os.path.expandvars(str(given)))
      if( os.path.isdir(given) ):
        given = os.path.join(given, name)
      tried.append('%s = %s' % (label, given))
      if( _executable(given) ):
        return given, tried
      return None, tried + ['(指定された %s は実行できるファイルではありません)' % given]
  found = shutil.which(name)
  tried.append('PATH')
  if( found ):
    return found, tried
  if( not any(os.environ.get(v) for v in ROOT_VARS) ):
    tried.append('$%s (どれも設定されていません)' % ' / $'.join(ROOT_VARS))
  for var in ROOT_VARS:
    root = os.environ.get(var)
    if( not root ):
      continue
    for sub in ROOT_SUBDIRS:
      cand = os.path.join(root, *sub.split('/'))
      tried.append('$%s/%s' % (var, sub))
      if( _executable(os.path.join(cand, name)) ):
        return os.path.join(cand, name), tried
  xrun = shutil.which('xrun')
  if( xrun ):
    here = os.path.dirname(os.path.realpath(xrun))
    for cand in (here, os.path.join(here, '..', 'tools', 'bin'), os.path.join(here, '..', '..', 'tools', 'bin')):
      cand = os.path.normpath(cand)
      tried.append('xrun の場所 %s' % cand)
      if( _executable(os.path.join(cand, name)) ):
        return os.path.join(cand, name), tried
  else:
    tried.append('xrun の場所 (PATH に xrun がありません)')
  return None, tried


def not_found_message( kind, tried ):
  name = TOOL[kind]
  key = name
  return ('Cadence の %s を読むには %s (%s に付属) が要りますが、見つかりませんでした。\n'
          '  探した場所:\n    %s\n'
          '  次のどれかで %s の場所を指定してください (Xcelium のインストール先の tools/bin にあります):\n'
          '    - 環境変数 %s=/<Xcelium>/tools/bin/%s   (または XCELIUM_HOME=/<Xcelium>)\n'
          '    - セッションファイル: "wave_convert": {"%s": "/<Xcelium>/tools/bin/%s"}\n'
          '    - コマンド: --wave-convert %s=/<Xcelium>/tools/bin/%s\n'
          '  Cadence のツールが無い環境では、シミュレーションで VCD も書き出してください '
          '(README.md の「Cadence (Xcelium) の波形を使う」)。'
          % (KIND_JA[kind], name, 'Xcelium' if kind==SHM else 'Xcelium / Verisium Debug', '\n    '.join(tried), name,
             ENV_TOOL[kind], name, key, name, key, name))


# ----- cache ----------------------------------------------------------------------------------------------------------
def cache_dir( opts=None ):
  opts = settings(opts)
  base = opts.get('cache_dir') or os.environ.get(ENV_CACHE)
  if( not base ):
    xdg = os.environ.get('XDG_CACHE_HOME') or os.path.join(os.path.expanduser('~'), '.cache')
    base = os.path.join(xdg, 'intentview')
  return os.path.join(os.path.expanduser(os.path.expandvars(str(base))), 'waves')


def fingerprint( kind, db ):
  """Names, sizes and modification times of the files of the database (changes when the simulation runs again)."""
  items = []

  def add( fp, rel ):
    try:
      st = os.stat(fp)
    except OSError:
      return
    items.append([rel, st.st_size, int(st.st_mtime)])

  if( os.path.isdir(db) ):
    for root, dirs, files in os.walk(db):
      dirs.sort()
      for f in sorted(files):
        fp = os.path.join(root, f)
        add(fp, os.path.relpath(fp, db))
  else:
    add(db, os.path.basename(db))
    if( kind==SHM ):
      stem = os.path.splitext(db)[0]
      add(stem + '.dsn', os.path.basename(stem) + '.dsn')
  return items


def _key( kind, db, tool, args, signals ):
  data = json.dumps([kind, os.path.abspath(db), os.path.realpath(tool) if tool else '', args, signals,
                     fingerprint(kind, db)], sort_keys=True)
  return hashlib.sha1(data.encode('utf-8')).hexdigest()[:16]


def _stem( db ):
  base = os.path.basename(db.rstrip(os.sep)) or 'waves'
  stem = os.path.splitext(base)[0] or 'waves'
  return re.sub(r'[^A-Za-z0-9_.-]', '_', stem)


def _trim_cache( folder, keep ):
  """Delete the oldest conversions beyond keep (a conversion = .vcd + .json + .log of one key), and parts left by a
  conversion that was stopped more than a day ago."""
  try:
    names = os.listdir(folder)
  except OSError:
    return
  metas = [os.path.join(folder, n) for n in names if n.endswith('.json') and n!='vwdb2vcd_args.json']
  for n in names:
    if( re.search(r'\.part\d+\.vcd$', n) ):
      try:
        if( time.time() - os.path.getmtime(os.path.join(folder, n))>86400 ):
          os.remove(os.path.join(folder, n))
      except OSError:
        pass
  metas.sort(key=lambda p: os.path.getmtime(p), reverse=True)
  for meta in metas[keep:]:
    stem = meta[:-len('.json')]
    for ext in ('.vcd', '.json', '.log'):
      try:
        os.remove(stem + ext)
      except OSError:
        pass


def _vcd_has_vars( path, limit=64 << 20 ):
  """True when the VCD declares at least one variable (the converter wrote something usable)."""
  try:
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
      read = 0
      tail = ''
      while( read<limit ):
        chunk = fh.read(1 << 20)
        if( not chunk ):
          return False
        read += len(chunk)
        text = tail + chunk
        if( '$var' in text ):
          return True
        if( '$enddefinitions' in text ):
          return False
        tail = text[-16:]
  except OSError:
    return False
  return False


def _diagnostics( log_path, start=0 ):
  """*E / *F messages of the converter from byte start of its log (the tools can exit with 0 even when a signal or
  scope is missing)."""
  out = []
  try:
    with open(log_path, 'r', encoding='utf-8', errors='replace') as fh:
      fh.seek(start)
      for line in fh:
        if( DIAG_RE.search(line) ):
          out.append(line.strip())
  except OSError:
    pass
  return out


def _tail( log_path, lines=20 ):
  try:
    with open(log_path, 'r', encoding='utf-8', errors='replace') as fh:
      text = fh.read().splitlines()
  except OSError:
    return ''
  return '\n'.join('    ' + x for x in text[-lines:])


def _quote( cmd ):
  return ' '.join(shlex.quote(c) for c in cmd)


# ----- running the converter ------------------------------------------------------------------------------------------
def _run( cmd, cwd, log_path, timeout ):
  """Run cmd with its output in log_path; returns (exit code or None for a time-out, error text or '')."""
  with open(log_path, 'a', encoding='utf-8', errors='replace') as log:
    log.write('$ %s\n' % _quote(cmd))
    log.flush()
    try:
      proc = subprocess.run(cmd, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            timeout=timeout)
    except subprocess.TimeoutExpired:
      return None, '%d 秒で終わらなかったので止めました' % timeout
    except OSError as exc:
      return -1, str(exc)
  return proc.returncode, ''


def _usage( tool ):
  """The help text of the converter (shown when no form of its arguments worked)."""
  for flag in ('-help', '-h', '--help'):
    try:
      proc = subprocess.run([tool, flag], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            timeout=60)
    except (OSError, subprocess.TimeoutExpired):
      continue
    text = (proc.stdout or b'').decode('utf-8', 'replace').strip()
    if( text ):
      return '\n'.join('    ' + x for x in text.splitlines()[:40])
  return '    (ヘルプを出せませんでした)'


def _signals( opts ):
  return [s.replace('/', '.') for s in settings(opts).get('signals') or []]


def _arg_list( value ):
  if( not value ):
    return []
  if( isinstance(value, (list, tuple)) ):
    return [str(x) for x in value]
  return shlex.split(str(value))


def _fill( pattern, db, vcd ):
  return [x.replace('{db}', db).replace('{vcd}', vcd) for x in _arg_list(pattern)]


def _remembered( folder ):
  try:
    with open(os.path.join(folder, 'vwdb2vcd_args.json'), 'r', encoding='utf-8') as fh:
      return json.load(fh)
  except (OSError, ValueError):
    return {}


def _remember( folder, tool, pattern ):
  data = _remembered(folder)
  data[os.path.realpath(tool)] = pattern
  try:
    with open(os.path.join(folder, 'vwdb2vcd_args.json'), 'w', encoding='utf-8') as fh:
      json.dump(data, fh, indent=2)
  except OSError:
    pass


def _log_size( log_path ):
  try:
    return os.path.getsize(log_path)
  except OSError:
    return 0


def _try( cmd, out, log_path, timeout, pick_any=False ):
  """Run one form in an empty working folder; (ok, exit code, error) - ok when it wrote a VCD with variables to
  out."""
  work = tempfile.mkdtemp(prefix='intentview_conv_')
  try:
    code, err = _run(cmd, work, log_path, timeout)
    if( err ):
      with open(log_path, 'a', encoding='utf-8') as log:
        log.write('[intentview] %s\n' % err)
    if( pick_any and not os.path.exists(out) ):
      made = sorted(n for n in os.listdir(work) if n.lower().endswith('.vcd'))
      if( len(made)==1 ):
        shutil.move(os.path.join(work, made[0]), out)
    ok = code is not None and code>=0 and not err and _vcd_has_vars(out)   # killed / timed out: maybe cut short
    if( not ok and os.path.exists(out) ):
      os.remove(out)
    return ok, code, err
  finally:
    shutil.rmtree(work, ignore_errors=True)


def to_vcd( kind, db, opts=None, progress=None, use_cache=True ):
  """Convert the database to VCD (or use the conversion made before); returns a Conversion."""
  say = progress or (lambda msg: None)
  opts = settings(opts)
  if( opts.pop('_no_cache', False) ):
    use_cache = False
  if( not os.path.exists(db) ):
    raise CadenceWaveError('%s の波形が見つかりません: %s' % (KIND_JA[kind], db))
  tool, tried = find_tool(kind, opts)
  if( tool is None ):
    raise CadenceWaveError(not_found_message(kind, tried))
  folder = cache_dir(opts)
  try:
    os.makedirs(folder, exist_ok=True)
  except OSError as exc:
    raise CadenceWaveError('変換した VCD を置くフォルダを作れません: %s (%s)\n'
                           '  "wave_convert": {"cache_dir": "..."} または環境変数 %s で書き込めるフォルダを指定してください。'
                           % (folder, exc, ENV_CACHE))
  signals = _signals(opts)
  timeout = float(opts['timeout']) if opts.get('timeout') else None
  if( kind==SHM ):
    pattern = _arg_list(opts.get('simvisdbutil_args'))
  else:
    pattern = opts.get('vwdb2vcd_args') or os.environ.get(ENV_VWDB_ARGS) or ''
  key = _key(kind, db, tool, pattern, signals)
  stem = os.path.join(folder, '%s-%s' % (_stem(db), key))
  vcd, meta_path, log_path = stem + '.vcd', stem + '.json', stem + '.log'
  if( use_cache and os.path.exists(meta_path) and _vcd_has_vars(vcd) ):
    try:
      with open(meta_path, 'r', encoding='utf-8') as fh:
        meta = json.load(fh)
      os.utime(meta_path, None)
      say('using the VCD converted before from the Cadence %s' % kind)
      return Conversion(kind, db, vcd, tool, meta.get('command', ''), True, meta.get('warnings', []), log_path)
    except (OSError, ValueError):
      pass
  for p in (vcd, meta_path, log_path):
    if( os.path.exists(p) ):
      os.remove(p)
  part = '%s.part%d.vcd' % (stem, os.getpid())     # renamed to vcd only when complete
  start = time.time()
  if( kind==SHM ):
    say('converting the Cadence SHM to VCD with simvisdbutil')
    cmd = [tool, db, '-vcd', '-output', part, '-overwrite']
    for s in signals:
      cmd += ['-signal', s]
    cmd += pattern
    run_start = _log_size(log_path)
    ok, code, err = _try(cmd, part, log_path, timeout)
    if( not ok ):
      diag = _diagnostics(log_path, run_start)
      raise CadenceWaveError('simvisdbutil で SHM を VCD に変換できませんでした (%s)。\n'
                             '  コマンド: %s\n  出力 (最後の 20 行):\n%s%s'
                             % (err or ('終了コード %s' % code if code else 'VCD に信号がありません'), _quote(cmd),
                                _tail(log_path),
                                '\n  -signal の名前は波形の階層を "." でつないだフルパスです (例: tb_top.u_dut.iso_en)。'
                                if signals and diag else ''))
    used = cmd
  else:
    say('converting the Cadence VWDB to VCD with vwdb2vcd')
    if( pattern ):
      forms = [pattern]
    else:
      known = _remembered(folder).get(os.path.realpath(tool))
      forms = ([known] if known else []) + [f for f in VWDB_ARG_CANDIDATES if f!=known]
    used = None
    tried_cmds = []
    for form in forms:
      cmd = [tool] + _fill(form, db, part)
      tried_cmds.append(_quote(cmd))
      run_start = _log_size(log_path)
      ok, code, err = _try(cmd, part, log_path, timeout, pick_any=('{vcd}' not in str(form)))
      if( ok ):
        used = cmd
        if( not pattern ):
          _remember(folder, tool, form)
        break
      if( err and 'で終わらなかった' in err ):
        break
    if( used is None ):
      raise CadenceWaveError('vwdb2vcd で VWDB を VCD に変換できませんでした。\n'
                             '  試したコマンド:\n%s\n  出力 (最後の 20 行):\n%s\n  %s のヘルプ:\n%s\n'
                             '  vwdb2vcd の引数をひな形で指定してください ({db} が VWDB、{vcd} が書き出す VCD に置き換わります):\n'
                             '    - セッションファイル: "wave_convert": {"vwdb2vcd_args": "{db} -o {vcd}"}\n'
                             '    - 環境変数 %s="{db} -o {vcd}"\n'
                             '    - コマンド: --wave-convert "vwdb2vcd_args={db} -o {vcd}"'
                             % ('\n'.join('    ' + c for c in tried_cmds), _tail(log_path), os.path.basename(tool),
                                _usage(tool), ENV_VWDB_ARGS))
  os.replace(part, vcd)
  name = os.path.basename(tool)
  warnings = [d if d.startswith(name) else '%s: %s' % (name, d) for d in _diagnostics(log_path, run_start)]
  if( code ):
    warnings.append('%s: 終了コード %d (VCD は書き出されたので読み込みました。ログ: %s)' % (name, code, log_path))
  shown = [vcd if c==part else c for c in used]
  meta = {'kind': kind, 'db': os.path.abspath(db), 'tool': tool, 'command': _quote(shown),
          'seconds': round(time.time() - start, 1), 'warnings': warnings}
  with open(meta_path, 'w', encoding='utf-8') as fh:
    json.dump(meta, fh, indent=2)
  _trim_cache(folder, int(opts.get('max_cache') or MAX_CACHE))
  return Conversion(kind, db, vcd, tool, meta['command'], False, warnings, log_path)
