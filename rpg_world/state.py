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


# The state of equal physiological quantities is stored once when actors
# are aggregated. Native identity, locations, plans, knowledge and all
# actor-specific payload fields stay with their existing owners.
DETAIL_SCHEMA = """
create table if not exists sched_need_states(id text primary key);
create table if not exists sched_need_values(
    state text not null references sched_need_states(id),
    need text not null, number_text text not null,
    primary key(state,need));
create table if not exists sched_actor_detail(
    actor integer primary key references actors(id),
    policy text not null check(policy in ('auto','aggregate','detailed')),
    mode text not null check(mode in ('aggregate','detailed')),
    need_state text references sched_need_states(id),
    changed_tick integer not null,
    check(need_state is null or mode='aggregate'));
create index if not exists sched_detail_need_state on sched_actor_detail(need_state,actor);
create table if not exists sched_detail_events(
    actor integer not null references actors(id),
    tick integer not null, sequence integer not null,
    from_mode text not null, to_mode text not null, reason text not null,
    primary key(actor,tick,sequence));
"""


def detail_record(c,actor):
    if not schema_installed(c,'sched_actor_detail'):return None
    return row(c,'select policy,mode,need_state,changed_tick from sched_actor_detail where actor=?',(actor,))


def shared_needs(c,state):
    """Rehydrate only the exact physiological quantities, not a second mind."""
    if not row(c,'select 1 from sched_need_states where id=?',(state,)):
        raise ValueError('Missing aggregate physiological state')
    needs={k:json.loads(v) for k,v in c.execute(
        'select need,number_text from sched_need_values where state=? order by need',(state,))}
    if sha(dump(needs))!=state:raise ValueError('Aggregate physiological state hash mismatch')
    return needs


def intern_needs(c,needs):
    """Content-addressed relational numeric values; preserve int/float spelling exactly."""
    import math
    if not isinstance(needs,dict) or any(not isinstance(k,str) or not k or type(v) not in (int,float)
            or not math.isfinite(v) for k,v in needs.items()):
        raise ValueError('Aggregate physiology requires finite named numeric needs')
    key=sha(dump(needs))
    if not row(c,'select 1 from sched_need_states where id=?',(key,)):
        c.execute('insert into sched_need_states values(?)',(key,))
        c.executemany('insert into sched_need_values values(?,?,?)',[(key,k,dump(v)) for k,v in sorted(needs.items())])
    elif dump(shared_needs(c,key))!=dump(needs):raise ValueError('Aggregate physiological state collision')
    return key


def prune_need_states(c,keys):
    """An immutable state is retained precisely while an identified member uses it."""
    for key in sorted({k for k in keys if k is not None}):
        if not row(c,'select 1 from sched_actor_detail where need_state=? limit 1',(key,)):
            c.execute('delete from sched_need_values where state=?',(key,))
            c.execute('delete from sched_need_states where id=?',(key,))


def move_need_members(c,actors,needs,*,previous_state=None):
    """Copy-on-write; move a complete unchanged-membership batch in one SQL update."""
    actors=sorted(set(actors))
    if not actors:return
    if previous_state is not None:
        current=[a for a, in c.execute('select actor from sched_actor_detail where need_state=? order by actor',(previous_state,))]
        if not set(actors).issubset(current):raise ValueError('Aggregate member changed before its due event')
        previous=[previous_state]
    else:
        previous=[]
        for actor in actors:
            d=detail_record(c,actor)
            if d is None or d[1]!='aggregate':raise ValueError('Physiological member is not aggregate')
            previous.append(d[2])
    key=intern_needs(c,needs)
    if previous_state is not None and current==actors:
        if key!=previous_state:
            c.execute('update sched_actor_detail set need_state=? where need_state=?',(key,previous_state))
    elif not all(k==key for k in previous):
        c.executemany('update sched_actor_detail set need_state=? where actor=?',[(key,a) for a in actors])
    prune_need_states(c,previous)


def validate_detail_storage(c):
    """No orphaned or duplicated physiological facts in a committed frontier."""
    if not schema_installed(c,'sched_actor_detail'):return
    if row(c,"""select id from sched_need_states s where not exists(
            select 1 from sched_actor_detail d where d.need_state=s.id) limit 1"""):
        raise ValueError('Orphaned aggregate physiology')
    if row(c,"""select d.actor from sched_actor_detail d left join explore_minds m on m.actor=d.actor
        where (d.need_state is not null and (m.actor is null or json_extract(m.payload,'$.needs') is not null))
           or (d.mode='aggregate' and d.need_state is null and m.actor is not null) limit 1"""):
        raise ValueError('Inconsistent aggregate physiology ownership')
    for key, in c.execute('select id from sched_need_states order by id'):
        shared_needs(c,key)


def actor_mind_payload(c, actor):
    """Canonical full mind projection, irrespective of processing representation."""
    raw=val(c, 'select payload from explore_minds where actor=?', (actor,))
    d=detail_record(c,actor)
    if d is None or d[2] is None:return raw
    character=json.loads(raw)
    if d[1]!='aggregate' or 'needs' in character:
        raise ValueError('Duplicate authoritative physiological state')
    character['needs']=shared_needs(c,d[2])
    return dump(character)


def actor_mind(c, actor):
    return json.loads(actor_mind_payload(c, actor))


def persist_actor_mind(c, actor, character):
    """Update the existing mind; aggregate member changes split only that member."""
    d=detail_record(c,actor)
    if d is not None and d[1]=='aggregate':
        if 'needs' not in character:raise ValueError('Aggregate mind requires physiological quantities')
        move_need_members(c,[actor],character['needs'])
        character={k:v for k,v in character.items() if k!='needs'}
    c.execute('update explore_minds set payload=? where actor=?', (dump(character), actor))


def actor_detail(c,actor):
    """Administrative read-only execution representation, not character perception."""
    if not row(c,"select 1 from actors where id=? and actor_type='character'",(actor,)):
        raise ValueError('Unknown character')
    d=detail_record(c,actor)
    mind=row(c,'select 1 from explore_minds where actor=?',(actor,)) is not None
    native=row(c,'select tier from simulation_profiles where actor_id=?',(actor,)) if schema_installed(c,'simulation_profiles') else None
    mode=d[1] if d else ('detailed' if mind or (native and native[0]=='ACTIVE') else 'aggregate')
    state=d[2] if d else None
    return {'actor':actor,'policy':d[0] if d else 'auto','mode':mode,'need_state':state,
            'physiology_members':val(c,'select count(*) from sched_actor_detail where need_state=?',(state,)) if state else (1 if mind else 0),
            'provider':'specialist' if mind else ('native' if native else 'unconfigured'),
            'native_tier':native[0] if native else None}


def transition_detail(c,actor,mode,*,policy,reason):
    """Change only representation, not native tier, state, goals or time.

    Identified characters remain identified in both directions. An actor
    with no specialist physiology still participates in its existing native
    provider; no biological facts are fabricated by selecting a detail mode.
    """
    if not c.in_transaction:raise ValueError('Resolution transition requires a transaction')
    if mode not in ('aggregate','detailed') or policy not in ('auto','aggregate','detailed'):
        raise ValueError('Invalid resolution mode or policy')
    if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
        raise ValueError('Unknown or inactive character')
    before=actor_detail(c,actor)
    tick=val(c,'select tick from explore_clock')
    mind=row(c,'select 1 from explore_minds where actor=?',(actor,))
    current=detail_record(c,actor)
    if current and current[0]==policy and before['mode']==mode and (not mind or mode=='detailed' or before['need_state'] is not None):
        return before
    # Mutation is transactional. Read the complete projection before moving
    # ownership; there is never a committed duplicate or missing needs row.
    character=actor_mind(c,actor) if mind else None
    old=before['need_state']
    key=None
    if mode=='aggregate' and character is not None:
        if 'needs' not in character:raise ValueError('Cannot aggregate a mind without needs')
        key=intern_needs(c,character['needs'])
        raw=dump({k:v for k,v in character.items() if k!='needs'})
    elif character is not None:
        raw=dump(character)
    if mind:c.execute('update explore_minds set payload=? where actor=?',(raw,actor))
    d=detail_record(c,actor)
    if d is None:
        c.execute('insert into sched_actor_detail values(?,?,?,?,?)',(actor,policy,mode,key,tick))
    else:
        c.execute('update sched_actor_detail set policy=?,mode=?,need_state=?,changed_tick=? where actor=?',
            (policy,mode,key,tick if mode!=before['mode'] else d[3],actor))
    prune_need_states(c,[old])
    if mode!=before['mode']:
        seq=val(c,'select coalesce(max(sequence),0)+1 from sched_detail_events where actor=? and tick=?',(actor,tick))
        c.execute('insert into sched_detail_events values(?,?,?,?,?,?)',(actor,tick,seq,before['mode'],mode,reason))
    return actor_detail(c,actor)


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


def wake_subday_reviews(c,actors):
    """Invalidate only addressed idle deadlines inside the current transaction."""
    actors=sorted(set(actors))
    if actors and schema_installed(c,'sched_reconsider'):
        c.executemany('delete from sched_reconsider where actor=?',((actor,) for actor in actors))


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


def release_native_camera(c):
    """Caerness excludes a configured camera actor from autonomous reviews.
    Keep the native camera unset: focus belongs to the external interface.
    """
    if schema_installed(c,'player_state'):
        c.execute('update player_state set player_actor_id=null,current_location_id=null where id=1')


def advance_native_day(simulation, c, expected_day):
    """Advance Caerness once and verify its calendar; caller owns the transaction."""
    install_world_clock(c, expected_day * 48)
    release_native_camera(c)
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
        release_native_camera(c)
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
    # SQL functions are connection-local, not transactional. A rolled-back
    # speculative advance can leave CURRENT_TIMESTAMP bound to a later tick
    # even when all persisted rows have been restored.
    install_world_clock(c,tick)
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
