"""Verification scenario entry points; never imported by gameplay runtime."""
from contextlib import contextmanager
from pathlib import Path
import os
import sys
import json
import sqlite3
from rpg_world.state import sha, row, val, verified_json, actor_location

SCENARIO_MODULES = {
    'benchmark_profiles': 'verification',
    'cartography': 'knowledge',
    'contract_board_replay': 'procurement',
    'contract_procurement': 'procurement',
    'cross_refresh': 'checkpoint',
    'daily_progression': 'checkpoint',
    'deception_journey': 'investigation',
    'discovery_profiles': 'discovery_profiles',
    'drama_profiles': 'social',
    'economic_feedback': 'economic_feedback',
    'exploration_worker': 'movement',
    'goal_replay': 'replay',
    'informant_search': 'investigation',
    'loom_checks': 'expedition',
    'meal_execution': 'meal_execution',
    'movement_profiles': 'movement',
    'objective_knowledge': 'knowledge',
    'outcome_learning': 'social',
    'party_value_sweep': 'expedition',
    'qualification_tools': 'verification',
    'quest_lifecycle': 'procurement',
    'recovered_replay': 'replay',
    'restore_checkpoint': 'checkpoint',
    'rumor_feedback': 'knowledge',
    'scale_npcs': 'social',
    'site_transition': 'movement',
    'social_interaction': 'social',
    'social_learning_loop': 'social',
    'spatial_registry': 'movement',
    'trade_preferences': 'procurement',
    'verify_recovery': 'replay',
    'witness_inference': 'investigation',
}
GROUPED_MODULES = {name for name in SCENARIO_MODULES.values()
                   if list(SCENARIO_MODULES.values()).count(name) > 1}


def scenario_path(profile):
    return Path(__file__).with_name(SCENARIO_MODULES[profile] + '.py')


def scenario_command(profile, *args):
    """Run the selected verification profile in an isolated Python process."""
    module = SCENARIO_MODULES[profile]
    prefix = [sys.executable, str(scenario_path(profile))]
    if module in GROUPED_MODULES:
        prefix.append(profile)
    return [*prefix, *args]


def exploration_command(worker, *args):
    """Support either the bundled isolated worker or an explicit external one."""
    if Path(worker).resolve() == scenario_path('exploration_worker').resolve():
        return scenario_command('exploration_worker', *args)
    return [sys.executable, str(Path(worker).resolve()), *args]


def dispatch(profiles):
    """Select an entry point without altering its original argument contract."""
    if len(sys.argv) > 1 and sys.argv[1] in profiles:
        name = sys.argv.pop(1)
        return profiles[name]()
    import argparse
    parser = argparse.ArgumentParser(description='Select a verification scenario')
    parser.add_argument('scenario', choices=tuple(profiles))
    parser.parse_args()


@contextmanager
def preserve_database_path(path=None):
    """Restore the caller's Caerness database path even when a scenario fails."""
    key = 'CAERNESS_DB_PATH'
    previous = os.environ.get(key)
    if path is not None:
        os.environ[key] = str(path)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous


# Exact readers/writers for trusted verification fixtures only. These formats
# are not scheduler persistence formats and must never be imported by gameplay.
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

def database_digest(path,*,trailing_newline=False):
    """Read the logical SQL digest of an existing database without opening it for writes."""
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
        return sha('\n'.join(c.iterdump())+('\n' if trailing_newline else ''))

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

def load_historical_board(c, expected_day):
    """Restore a trusted legacy Questless snapshot after hash/calendar validation."""
    import pickle
    rows=c.execute('select * from integration_questless').fetchall()
    if len(rows)!=1:raise ValueError('Expected one historical board snapshot')
    day,blob,checksum=rows[0]
    if day!=expected_day:raise ValueError('Historical board calendar differs')
    if sha(blob)!=checksum:raise ValueError('Historical board checksum differs')
    return pickle.loads(blob),len(blob)

def persist_historical_board(c,day,snapshot,*,mode):
    """Serialize the trusted legacy board tuple and checksum at the native day."""
    import pickle
    blob=pickle.dumps(snapshot,protocol=4)
    if mode=='insert':
        c.execute('insert into integration_questless values(?,?,?)',(day,blob,sha(blob)))
    elif mode=='replace':
        c.execute('update integration_questless set day=?,snapshot=?,sha256=?',(day,blob,sha(blob)))
    else:raise ValueError('Unknown board snapshot mode')
    return len(blob)

def persist_fixture_memory(c, actor, blob, *, mode='upsert'):
    """Persist historical verification memory using the fixture's storage policy."""
    h = sha(blob)
    if mode == 'upsert':
        sql = 'insert into integration_actor_memory values(?,?,?) on conflict(actor_id) do update set memory=excluded.memory,sha256=excluded.sha256'
    elif mode == 'insert':
        sql = 'insert into integration_actor_memory values(?,?,?)'
    elif mode == 'replace':
        sql = 'insert or replace into integration_actor_memory values(?,?,?)'
    elif mode == 'update':
        c.execute('update integration_actor_memory set memory=?,sha256=? where actor_id=?', (blob,h,actor))
        return h
    else:
        raise ValueError('Unsupported memory persistence mode')
    c.execute(sql, (actor,blob,h))
    return h


def scheduler_replay_digest(c):
    # The scheduler fixture compares interaction timestamps exactly.
    from rpg_world.state import gameplay_digest
    return gameplay_digest(c,audit_tables=('enterprise_accounts','events','world_state','process_execution_log'))


def historical_aeon_worker(path,snapshot,rng,tick):
    """Call an explicitly supplied trusted legacy worker in an isolated process."""
    import subprocess
    return json.loads(subprocess.check_output([sys.executable,str(Path(path).resolve(strict=True))],
        input=json.dumps(dict(snapshot=snapshot,rng=rng,tick=tick)),text=True))


def legacy_relationship_projection(c,*,all_actors=False,ordered=False):
    """Project the original stance thresholds, retaining optional actor/order policies."""
    class LegacyPerson:
        def __init__(self,id):
            self.id=id;self.relationships={};self.friends=[]
        def dislikes(self,other):
            return self.relationships.get(other,0)<-10
        def __str__(self):
            return str(self.id)
    people={i:LegacyPerson(i) for i, in c.execute('select id from actors')} if all_actors else {}
    rows=[tuple(r) for r in c.execute('select actor_a_id,actor_b_id,stance from relationships'+(' order by 1,2' if ordered else ''))]
    for a,b,v in rows:
        for i in (a,b):
            if i not in people:
                if all_actors:raise KeyError(i)
                people[i]=LegacyPerson(i)
        people[a].relationships[people[b]]=v
    for x in people.values():
        x.friends=[y for y,v in x.relationships.items() if v>20]
    return people,rows


def historical_drama_recognition(c, recognizer, methods=('_excavate_rivalries','_excavate_asymmetric_friendships')):
    """Historical stance-only projection; preserve recognizer ordering and duplicates."""
    from types import SimpleNamespace as N
    people,_=legacy_relationship_projection(c)
    r=recognizer(N(town=N(residents=list(people.values()))))
    return {k:[sorted(x.id for x in e.subjects) for e in getattr(r,k)()] for k in methods}


def historical_social_projection(c,recognizer):
    """Read the historical all-actor relationship view, with directed asymmetry."""
    from rpg_world.environment import colocated_pairs
    from types import SimpleNamespace as N
    people,rows=legacy_relationship_projection(c,all_actors=True,ordered=True)
    rec=recognizer(N(town=N(residents=list(people.values()))))
    pairs=sorted({tuple(sorted(x.id for x in e.subjects)) for e in rec._excavate_rivalries()})
    asym=sorted({tuple(x.id for x in e.subjects) for e in rec._excavate_asymmetric_friendships()})
    return dict(rivalries=pairs,asymmetric_friendships=asym,
                local_rivalries=colocated_pairs(c,pairs),
                relationship_hash=sha(json.dumps(rows)))
