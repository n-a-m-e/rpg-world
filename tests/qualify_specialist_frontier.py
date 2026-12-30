"""Actual Caerness/Aevum/PopSim/Questless/Maxim frontier qualification.

Uses native opening SQL in a disposable DoltLite database. Only the initial
mind/account calibration is test data: decisions, sleep, transaction handlers,
learning, time advancement and instruction enforcement use production methods.
"""
import doltlite
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace as N

from rpg_world.runtime import Scheduler,within_location
from rpg_world.environment import SCHEMA
from rpg_world.state import digest,commit_world_tick,branch_world_tick,install_world_clock,assert_database_integrity,val,dump
from rpg_world.upstream import source


def qualify(sources,opening,destination):
    sources=Path(sources).resolve()
    sys.path[:0]=[str(source(sources,'Caerness-*')),str(source(sources,'Aevum-*')/'src'),
        str(source(sources,'Maxim-*')/'src'),str(source(sources,'popsim-*')/'src'),
        str(source(sources,'one-sim-*')/'sim')]
    from engine import ecology,simulation
    from aevum.axiom.resolution import apply_awake_need_drift
    from aevum.character.decision import score_self_directed_action
    from maxim.decisions.nac import NAc,Valence
    scheduler=Scheduler.__new__(Scheduler)
    scheduler.sources=sources
    scheduler.api=N(ecology=ecology,simulation=simulation,apply_awake_need_drift=apply_awake_need_drift,
                    score_self_directed_action=score_self_directed_action,NAc=NAc,Valence=Valence)
    scheduler.configure_activity_kernels()
    with sqlite3.connect(destination) as c:
        c.row_factory=sqlite3.Row
        c.executescript(Path(opening).read_text())
        c.execute('pragma foreign_keys=on')
        c.executescript(SCHEMA)
        day=simulation.current_day(c);tick=day*48+16
        c.execute('insert into explore_clock values(1,?)',(tick,))
        # Choose native characters already occupying the same actual location.
        pair=c.execute("""select a.id,b.id,a.current_location_id from actors a
            join actors b on b.current_location_id=a.current_location_id and b.id>a.id
            join simulation_profiles p on p.actor_id=a.id
            join simulation_profiles q on q.actor_id=b.id
            where a.actor_type='character' and b.actor_type='character' and a.status='active' and b.status='active'
            and a.current_location_id is not null order by a.id,b.id limit 1""").fetchone()
        actors=tuple(pair[:2]); location=pair[2]
        for actor in actors:
            mind={'needs':{'training_drive':0,'hunger':40,'fatigue':80,'social':0,'family_responsibility':0},
                'traits':{'rule_obedience':0},'activity_preferences':{'sleep':30,'prepare':20},'recent_actions':[]}
            c.execute('insert into explore_minds values(?,?)',(actor,dump(mind)))
        install_world_clock(c,tick);c.commit()
        scheduler.install(c)
        assert val(c,'select count(*) from sched_roster')==2
        assert val(c,'select count(*) from sched_accounts')==0
        # Test-only provisioning of native stock: the runtime never grants it.
        for actor in actors:
            enterprise=c.execute("""insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,cash,capital,
                metadata_json,created_day,updated_day) values(?,?,?,?,?,?,?,?,?)""",
                (f'qualification stock {actor}','other',actor,location,0,0,dump({'authority':'TEST_CALIBRATION'}),day,day)).lastrowid
            scheduler.agriculture._stock_upsert(c,enterprise,location,2,64,day)
            scheduler.bind_account(c,actor,enterprise,2)
        opening_commit=commit_world_tick(c)
        initial=digest(c)
        def run():
            c.execute('begin immediate')
            for actor in actors:scheduler.instruct(c,f'stay:{actor}',actor,ticks=336,kind='stay',location=location)
            # Eight hours sleeping concurrently with ordinary autonomous
            # choices of the other actor (who has no activity instruction).
            scheduler.instruct(c,'sleep-once',actors[0],'sleep',16,priority=99)
            c.commit()
            for offset in range(336):
                c.execute('begin immediate')
                scheduler.simulate_tick(c)
                assert scheduler.clock(c)==tick+offset+1
                for actor in actors:
                    assert within_location(c,val(c,'select current_location_id from actors where id=?',(actor,)),location)
                if (offset+1)%48==0:commit_world_tick(c)
                else:c.commit()
            for actor in actors:
                counts=dict(c.execute("select kind,count(*) from sched_activities where actor=? and status='completed' group by kind",(actor,)))
                assert counts.get('sleep',0)>0 and counts.get('meal',0)>0,(actor,counts)
                assert val(c,'select count(*) from sched_learning where actor=?',(actor,))>0
                assert scheduler.accounts(c)[actor]['food']<64
                print('Actual completed activities',actor,counts)
            assert_database_integrity(c)
            return digest(c)
        first=run()
        assert branch_world_tick(c,opening_commit,'specialist_replay')==tick
        assert digest(c)==initial
        second=run()
        assert first==second,(first,second)
        print('PASS seven-day actual native/specialist frontier meals, sleep and exact replay',first)


if __name__=='__main__':
    qualify(*sys.argv[1:])
