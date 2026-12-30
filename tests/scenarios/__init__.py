"""Verification scenario entry points; never imported by gameplay runtime."""
from contextlib import contextmanager
from pathlib import Path
import os
import sys
import json
import sqlite3
from rpg_world.state import sha, row, val, actor_location

SCENARIO_MODULES = {
    'benchmark_profiles': 'verification',
    'cartography': 'knowledge',
    'contract_board_replay': 'procurement',
    'contract_procurement': 'procurement',
    'cross_refresh': 'checkpoint',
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

def database_digest(path):
    """Read the logical SQL digest of an existing database without opening it for writes."""
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
        from rpg_world.state import digest
        return digest(c)


def register_historical_projections(c,payload,groups):
    """Protect immutable historical evidence separately from current projections."""
    c.execute('create table if not exists integration_projection_registry(chain text,key text primary key,classification text not null,source_day integer,sha256 text not null)')
    for chain,keys in groups.items():
        for key in keys:
            v=payload[key]
            source_day=v.get('day',v.get('end')) if isinstance(v,dict) else None
            c.execute('insert into integration_projection_registry values(?,?,?,?,?)',
                (chain,key,'historical',source_day,sha(json.dumps(v,sort_keys=True))))

def scheduler_replay_digest(c):
    # The scheduler fixture compares interaction timestamps exactly.
    from rpg_world.state import gameplay_digest
    return gameplay_digest(c,audit_tables=('enterprise_accounts','events','world_state','process_execution_log'))


