import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import score_named_actions,historical_drama_recognition,observe_result
from rpg_world.environment import actors_colocated
from rpg_world.story import apply_mediation_relationship_effects
from rpg_world.upstream import load_story_recognizer
from rpg_world.characters import persist_memory
from rpg_world.state import record_integration_receipt, persist_checkpoint_payload, backup, sha, verify_projection_registry, verify_checkpoint
import sys, os, json, sqlite3, subprocess, hashlib
from pathlib import Path
from types import SimpleNamespace as N
import argparse
parser = argparse.ArgumentParser(description='Historical migration regression candidate; use trusted pinned sources and fixtures')
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--fixture', type=Path, required=True)
parser.add_argument('--restore', type=Path)
parser.add_argument('--profile', choices=['cross', 'social'], default='cross')
a = parser.parse_args()
r = a.source_root.resolve(strict=True)
p = a.output.resolve()
p.mkdir(parents=True, exist_ok=False)
sys.path[:0] = [str(r / 'retest/src' / x) for x in ['Caerness-master', 'Maxim-main/src', 'Aevum-main/src']]
from engine import db, simulation, relationships
from maxim.decisions.nac import NAc, Valence
from aevum.character.decision import score_self_directed_action
recognizer=load_story_recognizer(r/'retest/src/talktown-master/drama.py',legacy=True)

def recognize(c):
    result=historical_drama_recognition(c,recognizer,methods=('_excavate_rivalries',))
    return {tuple(pair) for pair in result['_excavate_rivalries']}

fixture = a.fixture.resolve(strict=True)
profile = a.profile
restore = a.restore.resolve(strict=True) if a.restore else None
if profile == 'cross' and restore is None:
    parser.error('cross requires --restore')
results = []
for skill in [1, 4]:
    dest = p / f'{skill}.db'
    dest.unlink(missing_ok=True)
    backup(fixture, dest)
    os.environ['CAERNESS_DB_PATH'] = str(dest)
    with db.connect() as c:
        c.execute('begin immediate')
        d, s, blob = verify_checkpoint(c, simulation.current_day(c))
        h = sha(blob)
        loc = lambda a: c.execute('select current_location_id from actors where id=?', (a,)).fetchone()[0]
        before = recognize(c)
        pairs = [x for x in sorted(before) if actors_colocated(c,x[0],x[1])]
        assert pairs
        pair = pairs[0]
        a, b = pair
        char = {'needs': {'connection': 65, 'family_responsibility': 50}, 'traits': {'rule_obedience': 0}, 'activity_preferences': {'socialize': 50, 'family_duty': 50}, 'recent_actions': []}
        acts = [{'name': 'resolve', 'action_type': 'socialize', 'satisfies': {'connection': 40}}, {'name': 'family', 'action_type': 'family_duty', 'satisfies': {'family_responsibility': 40}}]
        scores = score_named_actions(score_self_directed_action, char, lambda: {'day': d, 'hour': 10}, acts)
        assert max(scores, key=scores.get) == 'resolve'
        social = json.loads(subprocess.check_output([sys.executable, str(r / 'retest/worker.py'), 'social', str(skill)]))
        success = social['resolution'][0] == 'full_success'
        eid = simulation.log_event(c, simulation.SimEvent(d, 'rivalry_resolution', 'rivalry_resolution', json.dumps(social), source_actor_id=a, visibility='private'))
        record_integration_receipt(c,f'rivalry:{a}:{b}:{d}',d,'rivalry_resolution')
        apply_mediation_relationship_effects(c,relationships,pair,d,eid,social['resolution'])
        after = recognize(c)
        n = NAc()
        if profile == 'cross':
            old = c.execute('select memory from integration_actor_memory where actor_id=?', (a,)).fetchone()
            mp = p / f'{skill}.json'
            mp.write_bytes(old[0]) if old else None
            n.load(str(mp), apply_decay=False) if old else None
            v = observe_result(n,f'rivalry:{b}','resolution',Valence.POSITIVE if success else Valence.NEGATIVE).predicted_value
            n.save(str(p / f'{skill}.json'), overwrite=True)
            mem = (p / f'{skill}.json').read_bytes()
            c.execute('create table if not exists integration_actor_memory(actor_id integer primary key references actors(id), memory blob, sha256 text)')
            assert a != 142
            persist_memory(c,a,mem,historical=True,mode='replace')
            result = dict(skill=skill, day=d, pair=pair, location=loc(a), scores=scores, social=social, before=len(before), after=len(after), resolved=sorted(before - after), expectation=v)
            s['current_projection']['political'] = {'rivalries': sorted(after), 'last_encounter': result}
        else:
            v = observe_result(n,f'rivalry:{b}','resolution',Valence.POSITIVE if success else Valence.NEGATIVE).predicted_value
            n.save(str(p / f'{skill}.json'), overwrite=True)
            mem = (p / f'{skill}.json').read_bytes()
            c.execute('create table if not exists integration_actor_memory(actor_id integer primary key references actors(id), memory blob, sha256 text)')
            assert a != 142
            persist_memory(c,a,mem,historical=True,mode='insert')
            result = dict(skill=skill, day=d, pair=pair, location=loc(a), scores=scores, social=social, before=len(before), after=len(after), resolved=sorted(before - after), expectation=v)
            s['social'] = result
        persist_checkpoint_payload(c,s,checkpoint_id=1)
        c.commit()
    with db.connect() as c:
        assert c.execute('pragma integrity_check').fetchone()[0] == 'ok'
        assert not c.execute('pragma foreign_key_check').fetchall()
        m, h2 = c.execute('select memory,sha256 from integration_actor_memory where actor_id=?', (a,)).fetchone()
        assert sha(m) == h2
        assert c.execute('select sha256 from integration_checkpoint').fetchone()[0] == h
        assert recognize(c) == after
        result['reload'] = True
        if profile == 'cross':
            result['economic_restore'] = json.loads(subprocess.check_output([sys.executable, str(restore), str(dest)]))
            verify_projection_registry(c,s)
    results.append(result)
    print(json.dumps(result), flush=True)
(p / 'results.json').write_text(json.dumps(results, indent=2))
