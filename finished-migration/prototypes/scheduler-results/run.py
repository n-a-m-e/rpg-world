import sqlite3,subprocess,sys,json
from pathlib import Path
p=Path(__file__).parent; f=p/'world.db'
f.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'unified_loop/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
for i in range(5):
 subprocess.run([sys.executable,str(p/'day.py'),str(f)],check=True)
 subprocess.run([sys.executable,str(p/'meal.py'),str(f)],check=True)
 with sqlite3.connect(f) as c:
  print('CHECKPOINT',c.execute('select * from integration_clock').fetchone(),flush=True)
