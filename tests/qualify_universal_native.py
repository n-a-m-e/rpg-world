"""Qualification against the pinned Caerness opening world on DoltLite.

Run in a disposable runner with the pinned upstream on PYTHONPATH, passing a
standard-SQLite dump of its bundled opening DB and an unused destination path.
No test calibration is performed by the production scheduler installation.
"""
import doltlite
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch
from rpg_world.runtime import SCHEMA,Scheduler,release_native_camera,advance_native_with_instructions,within_location,enforce_stay_constraints,synchronize_native_role_reviews,native_instruction_decision
from rpg_world.state import digest,commit_world_tick,branch_world_tick,install_world_clock,assert_database_integrity,val
from engine import simulation,ecology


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
            view=scheduler.native_view(c,actor)
            assert view['actions']==choices['actions'] and view['self_state']['id']==actor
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
                assert tuple(c.execute('select status,effect_kind from sched_native_execution where decision=?',(decision,)).fetchone())==('verified','hold')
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
        assert branch_world_tick(c,initial,'native_effect_qualification')==tick
        from engine import decisions,decision_runtime,interactions
        actor,peer=actors
        hold=decision_runtime.DecisionCandidate('hold:current_commitments','baseline','hold_position',2.6,
            'Keep existing commitments','hold')
        blocked=decision_runtime.DecisionCandidate('qualification:stale_training','ordinary_domain','adjust_training_effort',9,
            'Qualification: enrollment disappeared after candidate discovery','domain_action',
            payload={'mode':'direct','payload':{'enrollment_id':-1}})
        contact=decision_runtime.DecisionCandidate('qualification:contact','qualification','request',9,
            'Qualification: request a conversation','interaction',target_actor_id=peer,interaction_type='request',
            payload={'purpose':'Native receipt qualification'})
        refusal=decision_runtime.DecisionCandidate('qualification:refusal','qualification','request',9,
            'Qualification: repeated refusal','interaction',target_actor_id=peer,interaction_type='request',
            payload={'purpose':'Native receipt refusal qualification'})
        unknown=decision_runtime.DecisionCandidate('qualification:unknown','qualification','unknown_effect',9,
            'Qualification: unrecognized executable consequence','qualification_unknown')
        def native_effect_run():
            c.execute('begin immediate')
            # Calibrate three previous refusals; the actual pinned native
            # re-approach guard returns an old interaction instead of creating one.
            refused=[]
            for _ in range(3):
                iid=interactions.create_interaction(c,actor,peer,'request',day,terms=refusal.payload)
                c.execute("update interactions set status='rejected',resolved_day=? where id=?",(day,iid))
                refused.append(iid)
            assert len(set(refused))==3
            for identifier,candidate in (('blocked',blocked),('contact',contact),('refusal',refusal),('unknown',unknown)):
                scheduler.instruct(c,identifier,actor,'native:'+candidate.key,96,priority=10 if identifier=='blocked' else 20)
                with patch('rpg_world.runtime.native_decision_candidates',return_value=({},[hold,candidate])):
                    decision=native_instruction_decision(c,actor,'ACTIVE',day,decisions.decide_actor)
                receipt=c.execute('select instruction,status,effect_kind,effect_id from sched_native_execution where decision=?',(decision,)).fetchone()
                assert receipt[0]==identifier
                assert val(c,'select status from decisions where id=?',(decision,))=='applied'
                consumed=val(c,'select consumed_decision from sched_instructions where id=?',(identifier,))
                if identifier=='blocked':
                    assert receipt[1:3]==('blocked','autonomous_action_attempts'),tuple(receipt)
                    assert val(c,'select status from autonomous_action_attempts where id=?',(receipt[3],))=='blocked'
                    assert consumed is None
                    assert val(c,'select interrupted_tick from sched_instructions where id=?',(identifier,)) is None
                elif identifier=='contact':
                    assert receipt[1:3]==('verified','interactions'),tuple(receipt)
                    assert val(c,'select status from interactions where id=?',(receipt[3],))=='pending'
                    assert consumed==decision
                elif identifier=='refusal':
                    assert receipt[1:3]==('blocked','interactions') and receipt[3] in refused
                    assert consumed is None
                else:
                    assert receipt[1]=='unverified' and consumed is None
                    assert val(c,'select interrupted_tick from sched_instructions where id=?',(identifier,))==tick
            assert_database_integrity(c)
            commit_world_tick(c)
            return digest(c)
        effects=native_effect_run()
        assert branch_world_tick(c,initial,'native_effect_replay')==tick
        assert native_effect_run()==effects
        print('PASS actual Caerness blocked domain action and refused re-approach remain pending, real interaction earns receipt, unverified effect interrupts and all replay exactly',effects)
        assert branch_world_tick(c,initial,'stay_qualification')==tick
        # Find a real actor with a usable outbound native route. Start a native
        # plan as test calibration, then exercise the same stay instruction API.
        pair=None
        for actor,location,target in c.execute("""select a.id,a.current_location_id,
                    case when r.from_location_id=a.current_location_id then r.to_location_id else r.from_location_id end
                    from actors a join travel_routes r on r.from_location_id=a.current_location_id
                    or (r.bidirectional=1 and r.to_location_id=a.current_location_id)
                    join simulation_profiles p on p.actor_id=a.id
                    where a.actor_type='character' and a.status='active' and r.status in ('open','restricted')
                    and not exists(select 1 from travel_plans x where x.subject_kind='actor' and x.subject_id=a.id and x.status in ('active','stalled'))
                    order by a.id,r.id"""):
            if not within_location(c,target,location) and ecology.find_route_path(c,location,target,day=day):
                pair=(actor,location,target);break
        assert pair is not None,'opening world lacks an eligible native route fixture'
        actor,location,target=pair
        plan=ecology.start_travel(c,'actor',actor,target)
        scheduler.instruct(c,'stay-seven-days',actor,ticks=336,kind='stay',location=location)
        # Cancellation uses native ecology, not a forced location rewrite.
        enforce_stay_constraints(c,tick)
        assert val(c,'select status from travel_plans where id=?',(plan,))=='cancelled'
        assert val(c,'select count(*) from sched_constraint_events where instruction=?',('stay-seven-days',))==1
        commit_world_tick(c)
        for offset in range(1,8):
            c.execute('begin immediate')
            advance_native_with_instructions(simulation,c,day+offset)
            c.execute('update explore_clock set tick=?',(tick+offset*48,))
            assert within_location(c,val(c,'select current_location_id from actors where id=?',(actor,)),location)
            assert val(c,'select interrupted_tick from sched_instructions where id=?',('stay-seven-days',)) is None
            commit_world_tick(c)
        assert val(c,'select expires_tick from sched_instructions where id=?',('stay-seven-days',))==tick+336
        print('PASS seven native world days with outbound travel cancelled and location retained',actor,location)

        # Native background resolution has its own deadline, rather than the
        # owning actor's next review or the presence of an external instruction.
        assert branch_world_tick(c,initial,'background_qualification')==tick
        waiting,reviewed=actors
        c.execute('update simulation_profiles set cadence_days=10,last_review_day=?,next_review_day=? where actor_id=?',(day,day+30,waiting))
        c.execute('update simulation_profiles set cadence_days=10,last_review_day=?,next_review_day=? where actor_id=?',(day,day+1,reviewed))
        def add_process(actor,last):
            return c.execute("""insert into background_processes(actor_id,name,process_type,rate_per_30_days,volatility,event_threshold,last_resolved_day)
                values(?,'qualification','qualification',30,0,1000,?)""",(actor,last)).lastrowid
        due=add_process(waiting,day-9)
        early=add_process(reviewed,day)
        # A role-experience deadline is stored separately from both the next
        # actor review and background process row. Observe the actual pinned
        # resolver calls, delegating all role eligibility and effects upstream.
        synchronize_native_role_reviews(c,day)
        c.execute('update sched_native_role_reviews set last_resolved_day=? where actor=?',(day-9,waiting))
        # A real native clock event targets an idle character. The event should
        # preserve native daily scheduling, but invalidate a later subday review.
        c.execute('update simulation_profiles set wake_threshold=3 where actor_id=?',(waiting,))
        c.execute('insert into sched_reconsider values(?,?)',(waiting,tick+96))
        c.execute("""insert into clocks(title,due_day,owner_actor_id,severity,resolution_type,created_day)
            values('Idle wake qualification',?,?,5,'qualification_wake',?)""",(day+1,waiting,day))
        background_initial=commit_world_tick(c)
        def background_step():
            c.execute('begin immediate')
            role_calls=[]
            native_role_review=simulation.process_role_experience_review
            def observe_role(db,actor,elapsed,*,event_logger):
                if actor in (waiting,reviewed):role_calls.append((actor,elapsed))
                return native_role_review(db,actor,elapsed,event_logger=event_logger)
            with patch.object(simulation,'process_role_experience_review',new=observe_role):
                advance_native_with_instructions(simulation,c,day+1)
            assert role_calls==[(waiting,10)],role_calls
            assert val(c,'select count(*) from sched_reconsider where actor=?',(waiting,))==0
            assert val(c,'select next_review_day from simulation_profiles where actor_id=?',(waiting,))<=day+2
            assert val(c,"""select count(*) from events e join event_targets t on t.event_id=e.id
                where e.event_type='clock:qualification_wake' and e.day=? and t.actor_id=?""",(day+1,waiting))==1
            assert val(c,'select last_resolved_day from sched_native_role_reviews where actor=?',(waiting,))==day+1
            assert val(c,'select last_resolved_day from sched_native_role_reviews where actor=?',(reviewed,))==day
            c.execute('update explore_clock set tick=?',(tick+48,))
            assert val(c,'select last_review_day from simulation_profiles where actor_id=?',(waiting,))==day
            assert val(c,'select last_review_day from simulation_profiles where actor_id=?',(reviewed,))==day+1
            assert tuple(c.execute('select last_resolved_day,accumulator from background_processes where id=?',(due,)).fetchone())==(day+1,10)
            assert tuple(c.execute('select last_resolved_day,accumulator from background_processes where id=?',(early,)).fetchone())==(day,0)
            assert_database_integrity(c)
            commit_world_tick(c)
            return digest(c)
        background_result=background_step()
        assert branch_world_tick(c,background_initial,'background_replay')==tick
        assert background_step()==background_result
        print('PASS independent native background/role deadlines, targeted subday wake, and exact replay',background_result)




if __name__=='__main__':
    qualify(*sys.argv[1:])
