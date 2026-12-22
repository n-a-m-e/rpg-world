import sqlite3,hashlib,subprocess,json,sys
from pathlib import Path
p=Path(__file__).parent
def digest(f):
 with sqlite3.connect(f) as c:return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
def run(*args):
 x=subprocess.run([sys.executable,'run.py',*args],capture_output=True,text=True);print(args,x.returncode,x.stdout,x.stderr,flush=True);return x.returncode
base=p.parent/'unified_nextday/meal.db'; b=p/'b.db'; a=p/'a.db'
assert run('a.db','init')==0
assert run('b.db','init','crash')==77
rollback=digest(b)==digest(base);assert rollback
assert run('b.db')==0
same=digest(a)==digest(b)
old=digest(b);assert run('b.db')==0;duplicate=old==digest(b)
result=dict(rollback=rollback,full_sql_equal=same,duplicate=duplicate,hash_a=digest(a),hash_b=digest(b));print(result);Path('verification.json').write_text(json.dumps(result,indent=2))
