"""Qualification against the pinned Caerness opening world on DoltLite.

Run in a disposable runner with the pinned upstream on PYTHONPATH, passing a
standard-SQLite dump of its bundled opening DB and an unused destination path.
No test calibration is performed by the production scheduler installation.
"""
import doltlite
import sqlite3
import sys
from pathlib import Path
from rpg_world.runtime import SCHEMA,Scheduler,release_native_camera,advance_native_with_instructions
from rpg_world.state import digest,commit_world_tick,branch_world_tick,install_world_clock,assert_database_integrity,val
from engine import simulation


def qualify(source,destination):
    with sqlite3.connect(destination) as c:
        c.row_factory=sqlite3.Row
        c.executescript(Path(source).read_text())
        c.execute('pragma foreign_keys=on')
        day=simulation.current_day(c); tick=day*48
        c.executescript(SCHEMA+'create table explore_clock(id integer primary key,tick integer not null);')
        c.execute('insert into explore_clock values(1,?)',(tick,))
        # Two native characters, without any specialist roster entries. Prefer
        # the original camera identity if it has a live native review profile.
        actors=[r[0] for r in c.execute("""select a.id from actors a join simulation_profiles p on p.actor_id=a.id
                    where a.actor_type='character' and a.status='active'
                    order by (a.id=coalesce((select player_actor_id from player_state where id=1),-1)) desc,a.id limit 2""")]
        assert len(actors)==2
        # Test calibration only: both actors have a review on the next native day.
        for actor in actors:
            c.execute('update simulation_profiles set next_review_day=? where actor_id=?',(day+1,actor))
        # Opening data may have no external camera configured. Deliberately
        # designate one of the two reviewed actors for the regression test.
        c.execute("""insert into player_state(id,player_actor_id,current_location_id,updated_day)
                     select 1,id,current_location_id,? from actors where id=?
                     on conflict(id) do update set player_actor_id=excluded.player_actor_id,current_location_id=excluded.current_location_id""",(day,actors[0]))
        release_native_camera(c)
        assert val(c,'select player_actor_id from player_state where id=1') is None
        install_world_clock(c,tick)
        initial=commit_world_tick(c)
        before=digest(c)
        scheduler=Scheduler.__new__(Scheduler)
        for actor in actors:
            choices=scheduler.native_choices(c,actor)
            assert 'native:hold:current_commitments' in choices['actions']
        assert digest(c)==before,'Candidate discovery mutated the world'
        def run(variant=False):
            c.execute('begin immediate')
            for actor in actors:
                scheduler.instruct(c,f'review:{actor}',actor,'native:hold:current_commitments',96,
                                   priority=10)
            if variant:scheduler.cancel_instruction(c,f'review:{actors[1]}',actors[1])
            advance_native_with_instructions(simulation,c,day+1)
            c.execute('update explore_clock set tick=?',(tick+48,))
            for actor in actors[:1] if variant else actors:
                decision=val(c,'select consumed_decision from sched_instructions where id=?',(f'review:{actor}',))
                assert decision is not None,(actor,'native review did not execute instruction')
                assert val(c,'select actor_id from decisions where id=?',(decision,))==actor
                assert val(c,'select selected_candidate_key from decision_evaluations where decision_id=?',(decision,))=='hold:current_commitments'
            assert val(c,'select count(*) from sched_roster')==0
            assert_database_integrity(c)
            checkpoint=commit_world_tick(c)
            return digest(c),checkpoint
        first,original=run()
        assert branch_world_tick(c,initial,'instruction_replay')==tick
        assert digest(c)==before
        replay,_=run()
        assert replay==first,(first,replay)
        assert branch_world_tick(c,initial,'instruction_alternative')==tick
        alternative,_=run(True)
        assert alternative!=first
        assert branch_world_tick(c,original,'instruction_verify_original')==tick+48
        assert digest(c)==first
        print('PASS native character instructions, exact logical replay, alternative timeline and original restoration',first)


if __name__=='__main__':
    qualify(*sys.argv[1:])
