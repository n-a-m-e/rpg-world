"""Shared SQLite and serialization helpers."""
import hashlib, json, sqlite3, re
from pathlib import Path

def dump(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def sha(x): return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def digest(c): return sha('\n'.join(c.iterdump()))
def row(c,sql,args=()): return c.execute(sql,args).fetchone()
def val(c,sql,args=()): return row(c,sql,args)[0]
def data(c,sql,args=()): return json.loads(val(c,sql,args))
def actor_location(c, actor, *, required=True):
    """Read native location; required lookups retain the missing-row failure."""
    result = row(c, 'select current_location_id from actors where id=?', (actor,))
    return result[0] if required or result is not None else None


def actor_mind_payload(c, actor):
    """Read the exact stored snapshot, including its original JSON encoding."""
    return val(c, 'select payload from explore_minds where actor=?', (actor,))


def actor_mind(c, actor):
    return json.loads(actor_mind_payload(c, actor))


def persist_actor_mind(c, actor, character):
    """Update only the existing actor projection in the caller's transaction."""
    c.execute('update explore_minds set payload=? where actor=?', (dump(character), actor))


def schema_installed(c, name):
    return row(c, 'select 1 from sqlite_master where name=?', (name,)) is not None


def begin_layer_install(c, expected_parent, schema, *, message='Unexpected parent'):
    """Validate the exact parent, then start the layer's transactional schema install."""
    parent = digest(c)
    assert parent == expected_parent, message
    c.executescript('begin immediate;' + schema)
    return parent


def connect(path):
    c=sqlite3.connect(path); c.row_factory=sqlite3.Row; c.execute('pragma foreign_keys=on'); return c
def backup(a,b):
    from contextlib import closing
    source = Path(a).resolve(strict=True)
    target = Path(b)
    # Reserve the destination exclusively, including against concurrent callers.
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as x:
        with target.open('xb'):
            pass
        try:
            with closing(sqlite3.connect(target)) as y:
                x.backup(y)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
def assert_database_integrity(c):
    """Assert SQLite integrity and foreign keys without requiring a campaign schema."""
    assert val(c,'pragma integrity_check')=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()


def integrity(c):
    assert_database_integrity(c)
    assert not c.execute('select 1 from explore_position').fetchall()

def gameplay_digest(c, *, historical_scheduler=False):
    # Preserve the native audit timestamps in SQL; exclude them only for replay comparison.
    prefixes=('INSERT INTO "enterprise_accounts" VALUES(', 'INSERT INTO "events" VALUES(', 'INSERT INTO "world_state" VALUES(', 'INSERT INTO "process_execution_log" VALUES(', 'INSERT INTO "interactions" VALUES(', 'INSERT INTO "interaction_actions" VALUES(')
    if historical_scheduler:prefixes=prefixes[:4]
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
    assert actor_location(c,actor)==payload['location']
    return dict(day=day,receipt=val(c,'select count(*) from integration_receipts'),payload_hash=sha(raw),memory_hash=checksum,integrity=val(c,'pragma integrity_check'),fk=len(c.execute('pragma foreign_key_check').fetchall()))


def persist_checkpoint_payload(c, payload, *, day=None, memory=None, checkpoint_id=None, **json_options):
    """Write legacy checkpoint projections without committing or changing encoding defaults."""
    fields = ['payload=?']
    values = [json.dumps(payload, **json_options)]
    if day is not None:
        fields.append('day=?')
        values.append(day)
    if memory is not None:
        fields.extend(('memory=?', 'sha256=?'))
        values.extend((memory, sha(memory)))
    sql = 'update integration_checkpoint set ' + ','.join(fields)
    if checkpoint_id is not None:
        sql += ' where id=?'
        values.append(checkpoint_id)
    return c.execute(sql, values)


def has_integration_receipt(c, event_key):
    """Check a legacy receipt within the caller's transaction."""
    return row(c, 'select 1 from integration_receipts where event_key=?', (event_key,)) is not None


def record_integration_receipt(c, event_key, day, result):
    """Record a legacy receipt; duplicate keys fail and caller owns commit."""
    return c.execute('insert into integration_receipts values(?,?,?)', (event_key, day, result))


def advance_native_day(simulation, c, expected_day):
    """Advance Caerness once and verify its calendar; caller owns the transaction."""
    events = simulation.advance_connection(c, 1)
    assert simulation.current_day(c) == expected_day
    return events


def database_digest(path,*,trailing_newline=False):
    """Read the logical SQL digest of an existing database without opening it for writes."""
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
        return sha('\n'.join(c.iterdump())+('\n' if trailing_newline else ''))


def verified_json(raw,checksum):
    """Decode only the exact stored snapshot bytes whose checksum was verified."""
    assert sha(raw)==checksum
    return json.loads(raw)


def historical_popsim_snapshot(c,expected_day,economy_type):
    """Restore the legacy specialist projection at a verified native day."""
    day,raw,checksum=c.execute('select * from integration_popsim').fetchone()
    assert day==expected_day
    return economy_type(**verified_json(raw,checksum))


def historical_aevum_snapshot(c,expected_day,*,expected_tick=None):
    """Read the actor's legacy Aevum snapshot with calendar and checksum checks."""
    actor,day,tick,raw,checksum=c.execute('select * from integration_aevum').fetchone()
    assert day==expected_day
    if expected_tick is not None:assert tick==expected_tick
    return actor,day,tick,verified_json(raw,checksum),checksum


def historical_aeon_snapshot(c,*,expected_tick=None):
    """Restore mission state and its paired deterministic RNG state together."""
    tick,snapshot=historical_mission_snapshot(c,expected_tick=expected_tick)
    rng,rng_checksum=c.execute('select state,sha256 from integration_aeon_rng').fetchone()
    return tick,snapshot,verified_json(rng,rng_checksum)


def persist_historical_aeon(c,tick,result):
    """Persist both specialist projections in the caller's world transaction."""
    if not c.in_transaction:raise ValueError('Aeon persistence requires an active transaction')
    snapshot=json.dumps(result['snapshot'],sort_keys=True)
    rng=json.dumps(result['rng'],sort_keys=True)
    c.execute('update integration_aeon set tick=?,snapshot=?,sha256=?',(tick,snapshot,sha(snapshot)))
    c.execute('update integration_aeon_rng set state=?,sha256=?',(rng,sha(rng)))


def persist_historical_popsim(c,day,economy,*,mode):
    """Store a legacy PopSim projection with the original sorted JSON encoding."""
    from dataclasses import asdict
    raw=json.dumps(asdict(economy),sort_keys=True)
    if mode=='insert':
        c.execute('insert into integration_popsim values(?,?,?)',(day,raw,sha(raw)))
    elif mode=='replace':
        c.execute('update integration_popsim set day=?,snapshot=?,sha256=?',(day,raw,sha(raw)))
    else:raise ValueError('Unknown PopSim snapshot mode')
    return len(raw)


def persist_historical_aevum(c,tick,character,*,day=None):
    """Persist an observed actor projection using legacy snapshot serialization."""
    raw=json.dumps(character,sort_keys=True)
    if day is None:
        c.execute('update integration_aevum set tick=?,snapshot=?,sha256=?',(tick,raw,sha(raw)))
    else:
        c.execute('update integration_aevum set day=?,tick=?,snapshot=?,sha256=?',(day,tick,raw,sha(raw)))
    return sha(raw)

def register_historical_projections(c,payload,groups):
    """Protect immutable historical evidence separately from current projections."""
    c.execute('create table if not exists integration_projection_registry(chain text,key text primary key,classification text not null,source_day integer,sha256 text not null)')
    for chain,keys in groups.items():
        for key in keys:
            v=payload[key]
            source_day=v.get('day',v.get('end')) if isinstance(v,dict) else None
            c.execute('insert into integration_projection_registry values(?,?,?,?,?)',
                (chain,key,'historical',source_day,sha(json.dumps(v,sort_keys=True))))


def install_historical_clock(c,day,tick):
    """Install legacy clock policy while the caller owns the transaction."""
    if day!=tick//48 or tick<0:raise ValueError('Clock/day mismatch')
    c.execute('create table if not exists integration_clock(id integer primary key check(id=1), tick integer not null, day integer not null check(day=tick/48))')
    c.execute('insert into integration_clock values(1,?,?)',(tick,day))
    c.execute("create trigger clock_no_reverse before update on integration_clock when new.tick<old.tick begin select raise(abort,'clock reversal'); end")
    c.execute("create trigger aevum_clock_guard before update of tick on integration_aevum when new.tick != (select tick from integration_clock where id=1) begin select raise(abort,'clock mismatch'); end")


def historical_mission_snapshot(c,*,expected_tick=None):
    """Restore mission-only state; the legacy pending stage may lack RNG."""
    tick,raw,checksum=c.execute('select tick,snapshot,sha256 from integration_aeon').fetchone()
    if expected_tick is not None:assert tick==expected_tick
    return tick,verified_json(raw,checksum)


def persist_pending_mission(c,tick,snapshot):
    c.execute('create table if not exists integration_aeon(id integer primary key, tick integer, snapshot text, sha256 text)')
    raw=json.dumps(snapshot,sort_keys=True);checksum=sha(raw)
    c.execute('insert into integration_aeon values(1,?,?,?)',(tick,raw,checksum))
    return checksum


def initialize_historical_mission_rng(c,tick,rng):
    c.execute('create table integration_aeon_rng(id integer primary key references integration_aeon(id), state text not null, sha256 text not null)')
    raw=json.dumps(rng)
    c.execute('insert into integration_aeon_rng values(1,?,?)',(raw,sha(raw)))
    c.execute('update integration_aeon set tick=?',(tick,))


def synchronize_historical_mission_clock(c,tick):
    c.execute("create trigger if not exists aeon_tick_guard before update on integration_aeon when NEW.tick != (select tick from integration_clock) begin select raise(abort,'Aeon clock mismatch'); end")
    c.execute('update integration_aeon set tick=?',(tick,))

def advance_to_native_day(simulation,c,target):
    """Advance the native calendar to a bounded explicit date; never reverse it."""
    delta=target-simulation.current_day(c)
    assert delta>=0
    if delta:simulation.advance_connection(c,delta)
    assert simulation.current_day(c)==target
    return target


def database_integrity_report(c,*,fk_key='fk'):
    """Read SQL integrity without assuming a specific campaign schema."""
    status=val(c,'pragma integrity_check')
    fk=len(c.execute('pragma foreign_key_check').fetchall())
    if status!='ok' or fk:raise ValueError('database integrity failure')
    return {'integrity':status,fk_key:fk}

def advance_historical_subday(c,day,tick,elapsed):
    """Advance the shared legacy clock and actor checkpoint without crossing midnight."""
    assert isinstance(elapsed,int) and not isinstance(elapsed,bool) and elapsed>0
    end=tick+elapsed
    assert tick//48==day==end//48, 'Split subday activity at the native calendar boundary'
    assert tuple(c.execute('select day,tick from integration_clock').fetchone())==(day,tick)
    assert val(c,'select tick from integration_aevum')==tick
    c.execute('update integration_clock set tick=?',(end,))
    c.execute('update integration_aevum set tick=?',(end,))
    return end
