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


def exploration_time(c):
    """Read the authoritative half-hour tick and derive its calendar day."""
    tick = val(c, 'select tick from explore_clock')
    return tick // 48, tick


def advance_subday_clock(c, elapsed, *, expected_tick=None):
    """Move the shared clock within one day; the caller owns the transaction."""
    day, tick = exploration_time(c)
    if expected_tick is not None and tick != expected_tick:
        raise ValueError('Shared clock changed')
    if type(elapsed) is not int or elapsed <= 0:
        raise ValueError('Elapsed ticks must be a positive integer')
    end = tick + elapsed
    if end // 48 != day:
        raise ValueError('Day boundary requires full campaign scheduler; no silent clock divergence.')
    install_world_clock(c, end)
    c.execute('update explore_clock set tick=?', (end,))
    return end


def schema_installed(c, name):
    return row(c, 'select 1 from sqlite_master where name=?', (name,)) is not None


def begin_layer_install(c, schema, verify):
    """Lock and validate the actual parent, then install schema in the same transaction."""
    if c.in_transaction:
        raise ValueError('Layer installation requires its own transaction')
    c.execute('begin immediate')
    try:
        assert_database_integrity(c)
        parent = digest(c)
        verify(c)
        if digest(c) != parent:
            raise ValueError('Parent validation changed native state')
        # executescript implicitly commits an open transaction; execute complete
        # statements individually to retain the writer lock and atomicity.
        statement = ''
        for character in schema:
            statement += character
            if character == ';' and sqlite3.complete_statement(statement):
                c.execute(statement)
                statement = ''
        if statement.strip():
            raise ValueError('Incomplete layer schema')
        return parent
    except BaseException:
        c.rollback()
        raise


def connect(path):
    c=sqlite3.connect(path)
    try:
        c.row_factory=sqlite3.Row
        c.execute('pragma foreign_keys=on')
        if schema_installed(c,'explore_clock'):
            install_world_clock(c,exploration_time(c)[1])
        elif schema_installed(c,'world_state'):
            day=row(c,'select current_day from world_state where id=1')
            if day is not None: install_world_clock(c,day[0]*48)
        return c
    except BaseException:
        c.close()
        raise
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

AUDIT_TABLES=('enterprise_accounts','events','world_state','process_execution_log','interactions','interaction_actions')


def gameplay_digest(c, *, audit_tables=AUDIT_TABLES):
    # Preserve native timestamps in SQL; mask only the selected audit tables when comparing replay.
    prefixes=tuple(f'INSERT INTO "{table}" VALUES(' for table in audit_tables)
    lines=[]
    for st in c.iterdump():
        if st.startswith(prefixes):
            st=re.sub(r",'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'\);$"," ,'AUDIT_TIME');",st)
        lines.append(st)
    return sha('\n'.join(lines))



def install_world_clock(c, tick):
    """Bind SQL CURRENT_TIMESTAMP to an explicit half-hour simulation tick."""
    from datetime import datetime, timedelta
    if type(tick) is not int or tick < 0:
        raise ValueError("World tick must be a nonnegative integer")
    stamp = (datetime(2000, 1, 1) + timedelta(minutes=30*tick)).strftime("%Y-%m-%d %H:%M:%S")
    c.create_function("current_timestamp", 0, lambda: stamp, deterministic=True)
    if val(c, "SELECT CURRENT_TIMESTAMP") != stamp:
        raise RuntimeError("SQLite world clock override failed")
    return stamp


def advance_native_day(simulation, c, expected_day):
    """Advance Caerness once and verify its calendar; caller owns the transaction."""
    install_world_clock(c, expected_day * 48)
    events = simulation.advance_connection(c, 1)
    assert simulation.current_day(c) == expected_day
    return events


def verified_json(raw,checksum):
    """Decode only the exact stored snapshot bytes whose checksum was verified."""
    assert sha(raw)==checksum
    return json.loads(raw)


def advance_to_native_day(simulation,c,target):
    """Advance the native calendar to a bounded explicit date; never reverse it."""
    delta=target-simulation.current_day(c)
    assert delta>=0
    if delta:
        install_world_clock(c,target*48)
        simulation.advance_connection(c,delta)
    assert simulation.current_day(c)==target
    return target


def database_integrity_report(c,*,fk_key='fk'):
    """Read SQL integrity without assuming a specific campaign schema."""
    status=val(c,'pragma integrity_check')
    fk=len(c.execute('pragma foreign_key_check').fetchall())
    if status!='ok' or fk:raise ValueError('database integrity failure')
    return {'integrity':status,fk_key:fk}


def commit_world_tick(c):
    """Publish the consistent world and its DoltLite checkpoint together."""
    day,tick=exploration_time(c)
    if val(c,"SELECT current_day FROM world_state WHERE id=1") != day:
        raise ValueError("Native and campaign clocks disagree")
    assert_database_integrity(c)
    if row(c,"SELECT table_name FROM dolt_status LIMIT 1") is None:
        head=row(c,"SELECT commit_hash,message FROM dolt_log LIMIT 1")
        if head is not None and head[1]==f"world tick {tick}":
            c.commit()
            return head[0]
    commit=val(c,"SELECT dolt_commit('-A','--allow-empty','-m',?)",(f"world tick {tick}",))
    c.commit()
    return commit


def restore_sequence_allocators(c):
    """Rebind DoltLite allocators to the checked-out SQLite sequence state."""
    if not schema_installed(c,'sqlite_sequence'):
        return
    tables=c.execute("SELECT name FROM sqlite_master WHERE type='table' AND upper(sql) LIKE '%AUTOINCREMENT%' ORDER BY name").fetchall()
    for (name,) in tables:
        saved=row(c,"SELECT seq FROM sqlite_sequence WHERE name=?",(name,))
        if saved is None:
            c.execute("INSERT INTO sqlite_sequence(name,seq) VALUES(?,0)",(name,))
            c.execute("DELETE FROM sqlite_sequence WHERE name=?",(name,))
        else:
            c.execute("UPDATE sqlite_sequence SET seq=? WHERE name=?",(saved[0],name))
    c.commit()


def branch_world_tick(c, commit, branch):
    """Restore a committed tick on a new branch, preserving the original timeline."""
    if c.in_transaction:
        raise ValueError("Finish the simulation transaction before branching")
    if not isinstance(commit,str) or not commit or not isinstance(branch,str) or not branch:
        raise ValueError("Commit and branch are required")
    if row(c,"SELECT table_name FROM dolt_status LIMIT 1") is not None:
        raise ValueError("Checkpoint pending world changes before branching")
    val(c,"SELECT dolt_branch(?,?)",(branch,commit))
    val(c,"SELECT dolt_checkout(?)",(branch,))
    restore_sequence_allocators(c)
    day,tick=exploration_time(c)
    if val(c,"SELECT current_day FROM world_state WHERE id=1") != day:
        raise ValueError("Restored clocks disagree")
    install_world_clock(c,tick)
    assert_database_integrity(c)
    return tick


def world_tick_commit(c,tick):
    """Find the latest checkpoint for a tick in the current branch history."""
    if type(tick) is not int or tick<0:
        raise ValueError("World tick must be a nonnegative integer")
    result=row(c,"SELECT commit_hash FROM dolt_log WHERE message=? LIMIT 1",(f"world tick {tick}",))
    if result is None:
        raise ValueError(f"No committed checkpoint for tick {tick}")
    return result[0]


def rollback_world_tick(c,tick,branch):
    """Fork the current timeline at a previously checkpointed tick."""
    commit=world_tick_commit(c,tick)
    restored=branch_world_tick(c,commit,branch)
    if restored!=tick:
        raise RuntimeError("Checkpoint label and restored tick disagree")
    return restored


def checkpointed_tick(c, advance):
    """Execute exactly one campaign tick and checkpoint its completed state."""
    if c.in_transaction:
        raise ValueError("Tick execution requires its own transaction")
    _,before=exploration_time(c)
    install_world_clock(c,before)
    c.execute("BEGIN IMMEDIATE")
    try:
        result=advance(c)
        _,after=exploration_time(c)
        if after!=before+1:
            raise ValueError("Expected exactly one simulation tick")
        if val(c,"SELECT current_day FROM world_state WHERE id=1")!=after//48:
            raise ValueError("Native and campaign clocks disagree")
        install_world_clock(c,after)
        commit=commit_world_tick(c)
    except BaseException:
        c.rollback()
        install_world_clock(c,exploration_time(c)[1])
        raise
    return result,commit
