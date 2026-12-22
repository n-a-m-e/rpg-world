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



def verify_checkpoint(c,current_day):
    """Validate the recovered legacy checkpoint without modifying the database."""
    day,payload,memory,checksum=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone()
    assert day==current_day
    assert sha(memory)==checksum
    return day,json.loads(payload),memory


def verify_projection_registry(c,payload):
    """Verify legacy projection checksums using their original JSON encoding."""
    for key,checksum in c.execute('select key,sha256 from integration_projection_registry'):
        assert sha(json.dumps(payload[key],sort_keys=True).encode())==checksum


def checkpoint_snapshot(c,actor):
    """Read the historical atomic recovery invariants without writing state."""
    day,raw,blob,checksum=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone()
    payload=json.loads(raw)
    assert sha(blob)==checksum and day==payload['day']
    assert val(c,'select current_location_id from actors where id=?',(actor,))==payload['location']
    return dict(day=day,receipt=val(c,'select count(*) from integration_receipts'),payload_hash=sha(raw),memory_hash=checksum,integrity=val(c,'pragma integrity_check'),fk=len(c.execute('pragma foreign_key_check').fetchall()))
