"""Shared SQLite and serialization helpers extracted from migration/recovered/loop.py."""
import hashlib, json, sqlite3, re
from pathlib import Path

def dump(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def sha(x): return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def digest(c): return sha('\n'.join(c.iterdump()))
def row(c,sql,args=()): return c.execute(sql,args).fetchone()
def val(c,sql,args=()): return row(c,sql,args)[0]
def data(c,sql,args=()): return json.loads(val(c,sql,args))
def connect(path):
    c=sqlite3.connect(path); c.row_factory=sqlite3.Row; c.execute('pragma foreign_keys=on'); return c
def backup(a,b):
    if Path(b).exists(): raise FileExistsError(b)
    with sqlite3.connect(a) as x,sqlite3.connect(b) as y: x.backup(y)
def integrity(c):
    assert val(c,'pragma integrity_check')=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    assert not c.execute('select 1 from explore_position').fetchall()

def gameplay_digest(c):
    # Preserve the native audit timestamps in SQL; exclude them only for replay comparison.
    prefixes=('INSERT INTO "enterprise_accounts" VALUES(', 'INSERT INTO "events" VALUES(', 'INSERT INTO "world_state" VALUES(', 'INSERT INTO "process_execution_log" VALUES(', 'INSERT INTO "interactions" VALUES(', 'INSERT INTO "interaction_actions" VALUES(')
    lines=[]
    for st in c.iterdump():
        if st.startswith(prefixes):
            st=re.sub(r",'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'\);$"," ,'AUDIT_TIME');",st)
        lines.append(st)
    return sha('\n'.join(lines))

