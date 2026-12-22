import sqlite3,hashlib,subprocess,sys,json
from pathlib import Path
p=Path(__file__).parent
f=p/'recovered.db';f.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'unified_settlement/continuous.db') as a,sqlite3.connect(f) as b:a.backup(b)
def snap(f):
 with sqlite3.connect(f) as c:
  h=hashlib.sha256()
  for l in c.iterdump():h.update(l.encode());h.update(b'\n')
  return h.hexdigest()
b=snap(f);x=subprocess.run([sys.executable,str(p/'run.py'),str(f),'crash']);assert x.returncode==76;assert snap(f)==b
subprocess.run([sys.executable,str(p/'run.py'),str(f)],check=True);h=snap(f);same=h==snap(p/'continuous.db');subprocess.run([sys.executable,str(p/'run.py'),str(f)],check=True);assert snap(f)==h
print('rollback true, duplicate noop true, full SQL equal',same)
(p/'verification.json').write_text(json.dumps(dict(rollback=True,duplicate_noop=True,full_sql_equal=same)))
