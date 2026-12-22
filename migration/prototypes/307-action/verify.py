import sqlite3,hashlib,subprocess,sys,json
from pathlib import Path
p=Path(__file__).parent
f=p/'recovered.db'
def digest(f):
 with sqlite3.connect(f) as c:return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
f.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'unified_mission_progress/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
before=digest(f)
q=subprocess.run([sys.executable,str(p/'run.py'),str(f),'crash']);assert q.returncode==77
assert digest(f)==before
subprocess.run([sys.executable,str(p/'run.py'),str(f)],check=True)
after=digest(f);assert after==digest(p.parent/'unified_307_action/world.db')
subprocess.run([sys.executable,str(p/'run.py'),str(f)],check=True);assert digest(f)==after
subprocess.run([sys.executable,str(p/'restore.py'),str(f)],check=True)
result=dict(rollback=True,replay=True,duplicate=True,hash=after,restoration=json.loads((p/'restore.json').read_text()))
(p/'verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
