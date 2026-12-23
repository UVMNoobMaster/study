"""Stand-ins for the Cadence converters (simvisdbutil, vwdb2vcd) for the tests: Cadence tools are not available here.

A fake database is a folder (waves.shm with waves.trn / waves.dsn, or waves.vwdb) that holds the VCD to export
as fake.vcd.  The stand-ins take the same command line as the real tools (simvisdbutil: DB -vcd -output OUT
-overwrite -signal NAME, as in the Cadence forum examples) and print Cadence style messages (*E,CODE: ...),
exiting with 0 also on a missing signal like the real tools can.  Every call is appended to $FAKE_CADENCE_LOG.

vwdb2vcd takes the form chosen by $FAKE_VWDB_FORM (default '-vwdb DB -vcd OUT'), so that the tests can check the
search for the form of its arguments."""

import os
import shutil
import stat
import sys

SIMVISDBUTIL = r'''
import os, sys
sys.path.insert(0, %(here)r)
from cadence_fakes import log_call, export
log_call('simvisdbutil')
args = sys.argv[1:]
if( not args or args[0] in ('-help', '-h') ):
  print('simvisdbutil: usage: simvisdbutil database [-vcd|-csv] -output file [-overwrite] [-signal name ...]')
  sys.exit(0)
db, out, overwrite, signals, fmt = None, None, False, [], None
i = 0
while( i<len(args) ):
  a = args[i]
  low = a.lower()
  if( low=='-output' ):
    out = args[i + 1]
    i += 1
  elif( low=='-signal' ):
    signals.append(args[i + 1])
    i += 1
  elif( low=='-overwrite' ):
    overwrite = True
  elif( low in ('-vcd', '-csv') ):
    fmt = low
  elif( a.startswith('-') ):
    print('simvisdbutil: *E,BADOPT: unknown option %%s' %% a)
    sys.exit(1)
  else:
    db = a
  i += 1
if( fmt!='-vcd' or out is None or db is None ):
  print('simvisdbutil: *E,ARGS: give the database, -vcd and -output')
  sys.exit(1)
if( os.path.exists(out) and not overwrite ):
  print('simvisdbutil: *E,FILEEX: %%s exists (use -overwrite)' %% out)
  sys.exit(1)
src = os.path.join(db if os.path.isdir(db) else os.path.dirname(db), 'fake.vcd')
if( not os.path.exists(src) ):
  print('simvisdbutil: *F,DBOPEN: cannot open the SST2 database %%s' %% db)
  sys.exit(0)
missing = export(src, out, signals)
for name in missing:
  print('simvisdbutil: *E,SIGNF: signal %%s not found in the database' %% name)
print('simvisdbutil: exported %%s' %% out)
sys.exit(int(os.environ.get('FAKE_EXIT', '0')))
'''

VWDB2VCD = r'''
import os, sys
sys.path.insert(0, %(here)r)
from cadence_fakes import log_call, export
log_call('vwdb2vcd')
args = sys.argv[1:]
form = os.environ.get('FAKE_VWDB_FORM', '-vwdb DB -vcd OUT').split()
if( not args or args[0] in ('-help', '-h') ):
  print('vwdb2vcd (fake): usage: vwdb2vcd ' + ' '.join(form))
  sys.exit(0)
if( len(args)!=len(form) or any(f.startswith('-') and f!=a for f, a in zip(form, args)) ):
  print('vwdb2vcd: *E,USAGE: usage: vwdb2vcd ' + ' '.join(form))
  sys.exit(2)
got = dict(zip(form, args))
db, out = got['DB'], got.get('OUT', os.path.join(os.getcwd(), 'waves.vcd'))
src = os.path.join(db, 'fake.vcd')
if( not os.path.exists(src) ):
  print('vwdb2vcd: *F,NODB: %%s is not a VWDB' %% db)
  sys.exit(3)
export(src, out, [])
sys.exit(0)
'''


def log_call( tool ):
  path = os.environ.get('FAKE_CADENCE_LOG')
  if( path ):
    with open(path, 'a') as fh:
      fh.write('%s %s\n' % (tool, ' '.join(sys.argv[1:])))


def export( src, out, signals ):
  """Copy the VCD src to out; with signals keep only those variables (full names with '.'). Returns the missing."""
  with open(src) as fh:
    lines = fh.read().split('\n')
  if( not signals ):
    with open(out, 'w') as fh:
      fh.write('\n'.join(lines))
    return []
  scope, keep_ids, found, head, body, in_body = [], set(), set(), [], [], False
  for line in lines:
    words = line.split()
    if( not in_body ):
      if( words[:1]==['$scope'] ):
        scope.append(words[2])
      elif( words[:1]==['$upscope'] ):
        scope.pop()
      elif( words[:1]==['$var'] ):
        name = '.'.join(scope + [words[4]])
        if( name not in signals ):
          continue
        keep_ids.add(words[3])
        found.add(name)
      elif( words[:1]==['$enddefinitions'] ):
        in_body = True
      head.append(line)
      continue
    if( not words or line.startswith('#') or line.startswith('$') ):
      body.append(line)
    elif( line[0] in 'bBrR' and len(words)==2 ):
      if( words[1] in keep_ids ):
        body.append(line)
    elif( line[1:] in keep_ids ):
      body.append(line)
  with open(out, 'w') as fh:
    fh.write('\n'.join(head + body))
  return [s for s in signals if s not in found]


def install( folder ):
  """Write the stand-ins into folder (executable, run by the Python running the tests); returns folder."""
  here = os.path.dirname(os.path.abspath(__file__))
  os.makedirs(folder, exist_ok=True)
  for name, body in (('simvisdbutil', SIMVISDBUTIL), ('vwdb2vcd', VWDB2VCD)):
    path = os.path.join(folder, name)
    with open(path, 'w') as fh:
      fh.write('#!%s\n' % sys.executable + body % {'here': here})
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
  return folder


def make_shm( folder, vcd, name='waves' ):
  """A fake SHM database folder name.shm (name.trn + name.dsn) holding vcd; returns its path."""
  db = os.path.join(folder, name + '.shm')
  os.makedirs(db, exist_ok=True)
  for ext in ('.trn', '.dsn'):
    with open(os.path.join(db, name + ext), 'wb') as fh:
      fh.write(b'SST2 fake ' + ext.encode())
  shutil.copy(vcd, os.path.join(db, 'fake.vcd'))
  return db


def make_vwdb( folder, vcd, name='waves.vwdb' ):
  """A fake VWDB folder holding vcd; returns its path."""
  db = os.path.join(folder, name)
  os.makedirs(db, exist_ok=True)
  with open(os.path.join(db, 'header.vwdb'), 'wb') as fh:
    fh.write(b'VWDB fake')
  shutil.copy(vcd, os.path.join(db, 'fake.vcd'))
  return db
