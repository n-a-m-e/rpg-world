"""Actual Caerness/Aevum/PopSim/Questless/Maxim frontier qualification.

Uses native opening SQL in a disposable DoltLite database. Only the initial
mind/account calibration is test data: decisions, sleep, transaction handlers,
learning, time advancement and instruction enforcement use production methods.
"""
import doltlite
import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

from rpg_world.runtime import Scheduler,within_location
from rpg_world import runtime
from rpg_world.state import digest,commit_world_tick,branch_world_tick,install_world_clock,assert_database_integrity,val,row,dump,actor_mind,persist_actor_mind


def qualify_opening_census(c):
    from rpg_world.population import background_census_report,reserve_opening_background_identities
    initial=digest(c)
    report=background_census_report(c)
    from engine.background_population import current_world_population
    assert report['world_population']==current_world_population(c)
    assert sum(s['identity_population'] for s in report['sources'])==report['world_population']
    native=val(c,"""select count(*) from sched_native_identities i join actors a on a.id=i.actor
        where i.origin='native' and a.status not in ('dead','deceased','historical')""")
    assert len(report['attributed'])+len(report['unattributed'])==native
    assert not report['unregistered']
    assert digest(c)==initial
    print('Opening census',report['world_population'],'sources',len(report['sources']),
        'named attributed',len(report['attributed']),'unattributed',report['unattributed'],flush=True)
    # Only exercise real complete allocation when upstream supplies sufficient
    # source evidence. Otherwise qualify the fail-closed path without inventing
    # source assignments to manufacture a successful native census.
    c.execute('begin immediate')
    blocked=report['unattributed'] or any(s['partition_id'] is None or s['provisional_residual']<0 or s['reserved_slots']
        for s in report['sources'])
    if blocked:
        try:reserve_opening_background_identities(c)
        except ValueError:pass
        else:raise AssertionError('Ambiguous native census unexpectedly allocated')
        assert digest(c)==initial
    else:
        result=reserve_opening_background_identities(c)
        assert all(s['provisional_residual']==0 for s in result['sources'])
        assert current_world_population(c)==report['world_population']
        assert_database_integrity(c)
    c.rollback()
    assert digest(c)==initial
    print('PASS opening census native denominator and unique named attribution; allocation',
        'blocked by native evidence' if blocked else 'verified',flush=True)


def qualify_native_singleton_latent(c,scheduler,day):
    from engine.resolution_controller import _materialize_latent_person
    from rpg_world.population import (native_singleton_latent_participants,
        reconcile_native_identities,verify_native_identity_links,latent_population_attribution,
        _source_geography,_source_at_location)
    opening=digest(c)
    def run():
        c.execute('savepoint native_singleton_qualification')
        try:
            location=val(c,'select id from locations order by id limit 1')
            latent=c.execute("""insert into latent_entities
                (latent_kind,archetype,location_id,count_estimate,constraints_json,created_day,updated_day)
                values ('person','ordinary person',?,1,?,?,?)""",
                (location,'{"name":"Singleton qualification","age":30}',day,day)).lastrowid
            identity=('latent',0,((latent,latent),),latent)
            assert identity in native_singleton_latent_participants(c)
            before_attribution=digest(c)
            attribution=next(r for r in latent_population_attribution(c) if r['latent']==latent)
            sources,parents=_source_geography(c)
            source=_source_at_location(location,sources,parents)
            assert attribution['source_candidate']==source
            assert attribution['classification']==('geographic_candidate' if source is not None else 'geography_unresolved')
            assert attribution['count']==1 and attribution['location']==location
            assert attribution['cohort'] is None and not attribution['background_links']
            assert digest(c)==before_attribution
            assert scheduler.set_background_detail(c,0,latent,'aggregate')==dict(partition=0,uid=latent,mode='aggregate',actor=None)
            assert digest(c)==before_attribution
            # Causal control uses the same permanent address and native
            # materialiser as background resolution; inspection never resolves.
            request='latent-qualification'
            try:scheduler.instruct_background(c,request,0,latent,kind='stay')
            except ValueError:pass
            else:raise AssertionError('Invalid stay unexpectedly resolved latent identity')
            assert digest(c)==before_attribution,'Failed instruction left a materialized latent actor'
            result=scheduler.instruct_background(c,request,0,latent,'native:hold:current_commitments',ticks=96,kind='prefer')
            actor=result['actor']
            assert actor is not None
            scheduler.refresh_roster(c)
            assert tuple(c.execute('select origin,partition_id,uid from sched_native_identities where actor=?',
                (actor,)).fetchone())==('latent',0,latent)
            assert identity not in native_singleton_latent_participants(c)
            after_attribution=digest(c)
            assert all(r['latent']!=latent for r in latent_population_attribution(c))
            assert digest(c)==after_attribution
            assert val(c,'select count(*) from sched_roster where actor=?',(actor,))==1
            verify_native_identity_links(c)
            settled=digest(c)
            c.execute('savepoint latent_origin_corruption')
            try:
                c.execute("update sched_native_identities set origin='native',uid=actor where actor=?",(actor,))
                try:verify_native_identity_links(c)
                except ValueError as exc:assert 'latent identity link changed' in str(exc)
                else:raise AssertionError('Standalone native latent lost its permanent identity undetected')
            finally:
                c.execute('rollback to latent_origin_corruption')
                c.execute('release latent_origin_corruption')
            assert digest(c)==settled
            outcomes=scheduler.outcomes(c,{'partition':0,'uid':latent})
            assert outcomes['actor']==actor and outcomes['representation']=='actor'
            assert [i['id'] for i in outcomes['instructions']]==[request]
            assert digest(c)==settled
            actor_count=val(c,'select count(*) from actors')
            for _ in range(3):
                # Reload native state: a stale pre-crystallization row is not a
                # valid resolution request after the first materialization.
                record=c.execute('select * from latent_entities where id=?',(latent,)).fetchone()
                assert _materialize_latent_person(c,record,day,100.0,{})==actor
                reconcile_native_identities(c)
                assert scheduler.instruct_background(c,request,0,latent,'native:hold:current_commitments',ticks=96,kind='prefer')==result
                assert val(c,'select count(*) from actors')==actor_count
                assert val(c,'select count(*) from sched_roster where actor=?',(actor,))==1
                assert identity not in native_singleton_latent_participants(c)
                assert digest(c)==settled,'Repeated native singleton resolution changed state'
            cancelled=scheduler.cancel_instruction(c,request,actor)
            assert cancelled['cancelled_tick']==scheduler.clock(c)
            assert scheduler.outcomes(c,{'partition':0,'uid':latent})['instructions'][0]['cancelled_tick']==scheduler.clock(c)
            result=(latent,actor,settled,digest(c))
        finally:
            c.execute('rollback to native_singleton_qualification')
            c.execute('release native_singleton_qualification')
        assert digest(c)==opening
        return result
    first=run()
    assert run()==first,'Native singleton materialisation replay diverged'
    print('PASS native singleton latent causal instruction, identity continuity, outcomes, cancellation and replay',flush=True)


def qualify_implicit_identities(c,scheduler,day):
    """Real native materialisation, not a simulated identity-provider fixture."""
    from rpg_world.population import (reserve_background_uids,apply_background_identity_demography,
        resolve_background,reconcile_partition,background_uid_alive,_implicit_birth_facts)
    from engine.household_life import mark_actor_deceased
    source=row(c,"""select p.id,p.seed,p.sample_size from background_population_partitions p
        join background_population_sources s on s.id=p.source_id
        where s.location_id is not null and s.population_estimate>p.sample_size+1000
        order by p.id limit 1""")
    assert source is not None,'Opening has no sufficiently large local reservoir'
    partition,seed,sample=source
    initial=digest(c)
    def run():
        c.execute('begin immediate')
        source_total=val(c,'select sum(population_estimate) from background_population_sources')
        sample_state=val(c,'select state_sha256 from background_population_partitions where id=?',(partition,))
        # Exercise the real native monthly lifecycle in an isolated savepoint.
        from engine import background_population as native
        from rpg_world.population import unresolved_sampled_identity_intervals
        import numpy as np
        c.execute('savepoint sampled_mortality')
        try:
            record,state=native.load_partition(c,partition)
            opening=unresolved_sampled_identity_intervals(c,partition)
            assert opening,'No unresolved sampled identities for mortality qualification'
            victim=opening[0][0]
            # Calibrate the native random draw, not its mortality or persistence logic.
            def draws(uids,*args):
                return np.where(uids==victim,0.0,1.0)
            with patch.object(native,'_draw',side_effect=draws):
                result=native.step_partition_month(c,partition,day=record['next_step_day'])
            assert result['deaths']==1
            closing=unresolved_sampled_identity_intervals(c,partition)
            assert not any(lo<=victim<=hi for lo,hi in closing)
            assert sum(hi-lo+1 for lo,hi in closing)==sum(hi-lo+1 for lo,hi in opening)-1
            assert val(c,'select status from background_population_identity_links where partition_id=? and local_uid=?',(partition,victim))=='dead'
            assert val(c,'select sum(population_estimate) from background_population_sources')==source_total
        finally:
            c.execute('rollback to sampled_mortality')
            c.execute('release sampled_mortality')
        assert unresolved_sampled_identity_intervals(c,partition)==opening
        from rpg_world.population import latent_population_attribution
        opening_attribution=latent_population_attribution(c)
        opening_promotion_digest=digest(c)
        source_id=val(c,'select source_id from background_population_partitions where id=?',(partition,))
        source_population=val(c,'select population_estimate from background_population_sources where id=?',(source_id,))
        c.execute('savepoint sampled_promotion')
        try:
            uid=opening[0][0]
            latent=native.promote_identity_to_latent(c,partition,uid,reason='membership qualification')
            link=row(c,"""select local_uid,latent_entity_id,actor_id
                from background_population_identity_links where partition_id=? and local_uid=?""",(partition,uid))
            assert tuple(link)==(uid,latent,None)
            before_attribution=digest(c)
            attribution=next(r for r in latent_population_attribution(c) if r['latent']==latent)
            assert attribution['classification']=='background_linked'
            assert attribution['count']==1
            assert attribution['background_links']==((partition,uid,'latent',None),)
            assert digest(c)==before_attribution
            assert val(c,'select population_estimate from background_population_sources where id=?',(source_id,))==source_population
            remaining=unresolved_sampled_identity_intervals(c,partition)
            assert not any(lo<=uid<=hi for lo,hi in remaining)
            assert sum(hi-lo+1 for lo,hi in remaining)==sum(hi-lo+1 for lo,hi in opening)-1
            before_repeat=digest(c)
            assert native.promote_identity_to_latent(c,partition,uid,reason='membership qualification')==latent
            assert digest(c)==before_repeat
            enrolled_sample=scheduler.enrol_background_batch(c,[(partition,uid)])
            resolved_actor=enrolled_sample[(partition,uid)]
            assert tuple(row(c,"""select local_uid,latent_entity_id,actor_id
                from background_population_identity_links where partition_id=? and local_uid=?""",
                (partition,uid)))==(uid,latent,resolved_actor)
            assert tuple(row(c,'select origin,partition_id,uid from sched_native_identities where actor=?',
                (resolved_actor,)))==('background',partition,uid)
            assert val(c,'select count(*) from sched_roster where actor=?',(resolved_actor,))==1
            assert unresolved_sampled_identity_intervals(c,partition)==remaining
            assert all(r['latent']!=latent for r in latent_population_attribution(c))
            assert val(c,'select population_estimate from background_population_sources where id=?',(source_id,))==source_population
            assert val(c,'select sum(population_estimate) from background_population_sources')==source_total
        finally:
            c.execute('rollback to sampled_promotion')
            c.execute('release sampled_promotion')
        assert latent_population_attribution(c)==opening_attribution
        assert digest(c)==opening_promotion_digest
        assert unresolved_sampled_identity_intervals(c,partition)==opening
        first,last=reserve_background_uids(c,partition,128)
        assert first==sample+1
        # Calibration: the native denominator already includes the anonymous
        # residents (including one newly born identity). Reservation adds none.
        apply_background_identity_demography(c,partition,1,1)
        newborn_uid=last+1
        assert not background_uid_alive(c,partition,first)
        from rpg_world.population import unresolved_implicit_identity_intervals
        implicit=unresolved_implicit_identity_intervals(c,partition)
        assert implicit==[(first+1,newborn_uid)],implicit
        assert sum(hi-lo+1 for lo,hi in implicit)==128
        assert val(c,'select sum(population_estimate) from background_population_sources')==source_total
        assert val(c,'select state_sha256 from background_population_partitions where id=?',(partition,))==sample_state
        ages={u:(day-_implicit_birth_facts(seed,u,day,'opening')[0])//365 for u in range(first+1,last+1)}
        adult=next(u for u,a in ages.items() if 18<=a<60)
        youth=next(u for u,a in ages.items() if 13<=a<18)
        # Resolve through the real native provider before any external instruction.
        enrolled=scheduler.enrol_background_batch(c,[(partition,youth),(partition,adult),(partition,adult)])
        assert list(enrolled)==sorted([(partition,adult),(partition,youth)])
        for identity,a in enrolled.items():
            assert row(c,'select 1 from sched_roster where actor=?',(a,))
            assert tuple(row(c,'select origin,partition_id,uid from sched_native_identities where actor=?',(a,)))==('background',*identity)
        remaining=unresolved_implicit_identity_intervals(c,partition)
        assert sum(hi-lo+1 for lo,hi in remaining)==126
        assert not any(lo<=uid<=hi for lo,hi in remaining for uid in (adult,youth,first))
        assert any(lo<=newborn_uid<=hi for lo,hi in remaining)
        before_repeat=digest(c)
        assert scheduler.enrol_background_batch(c,list(reversed(list(enrolled))))==enrolled
        assert digest(c)==before_repeat
        instruction=scheduler.instruct_background(c,'implicit-identity-sleep',partition,adult,'sleep',48,priority=99)
        actor=instruction['actor'];mind=actor_mind(c,actor)
        assert actor==enrolled[(partition,adult)]
        assert scheduler.instruct_background(c,'implicit-identity-sleep',partition,adult,'sleep',48,priority=99)['actor']==actor
        assert resolve_background(c,partition,adult,reason='repeat qualification')==actor
        assert scheduler.set_background_detail(c,partition,adult,'aggregate')['need_state'] is not None
        assert scheduler.set_background_detail(c,partition,adult,'detailed')['provider']=='specialist'
        assert actor_mind(c,actor)==mind
        teenager=scheduler.set_background_detail(c,partition,youth,'detailed')['actor']
        newborn=scheduler.set_background_detail(c,partition,newborn_uid,'detailed')['actor']
        for uid,a,stage in ((adult,actor,'adult'),(youth,teenager,'youth'),(newborn_uid,newborn,'infant')):
            life=row(c,'select birth_day,demographic_sex,life_stage from actor_life_profiles where actor_id=?',(a,))
            facts=_implicit_birth_facts(seed,uid,day,'birth' if uid==newborn_uid else 'opening')
            assert tuple(life)==(*facts,stage),tuple(life)
            assert tuple(row(c,'select origin,partition_id,uid from sched_native_identities where actor=?',(a,)))==('background',partition,uid)
            assert val(c,'select actor_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))==a
            assert row(c,'select 1 from sched_roster where actor=?',(a,))
        assert val(c,'select model from sched_actor_biology where actor=?',(newborn,))=='native/infant'
        assert val(c,'select current_stage from cultivation_profiles where actor_id=?',(newborn,)) is None
        # A failed native mutation must leave neither profile nor actor behind.
        from engine import person_ecology
        another=next(u for u,a in ages.items() if 18<=a<60 and u!=adult)
        before=digest(c)
        with patch.object(person_ecology,'resolve_background_person',side_effect=RuntimeError('injected provider failure')):
            try:resolve_background(c,partition,another,reason='qualification failure')
            except RuntimeError:pass
            else:raise AssertionError('Native failure unexpectedly resolved')
        assert digest(c)==before
        assert not row(c,'select 1 from background_person_profiles where partition_id=? and local_uid=?',(partition,another))
        for uid in (first,newborn_uid+1):
            before=digest(c)
            try:resolve_background(c,partition,uid,reason='invalid qualification')
            except ValueError:pass
            else:raise AssertionError('Retired or unallocated identity resolved')
            assert digest(c)==before
        assert val(c,'select state_sha256 from background_population_partitions where id=?',(partition,))==sample_state
        assert val(c,'select sum(population_estimate) from background_population_sources')==source_total
        mark_actor_deceased(c,teenager,reason='qualification native death')
        reconcile_partition(c,partition,day)
        from rpg_world.population import reconcile_native_identities
        reconcile_native_identities(c)
        death=row(c,"""select r.source,r.actor from sched_native_life_receipts r join life_events e on e.id=r.event
            where r.actor=? and r.kind='death' and e.event_kind='death'""",(teenager,))
        assert tuple(death)==(val(c,'select source_id from background_population_partitions where id=?',(partition,)),teenager)
        assert not background_uid_alive(c,partition,youth)
        before=digest(c)
        try:resolve_background(c,partition,youth,reason='reject resurrection')
        except ValueError:pass
        else:raise AssertionError('Deceased identity resurrected')
        assert digest(c)==before
        assert_database_integrity(c)
        result=digest(c)
        c.rollback()
        assert digest(c)==initial
        return result
    first=run()
    assert run()==first
    print('PASS implicit permanent identities, infant/youth/adult, instruction, native death, atomicity and replay',first,flush=True)


def describe_replay_difference(expected,actual):
    """Explain exact-dump divergence without weakening the equality criterion."""
    from collections import Counter
    def tables(raw):
        result={}
        table='<schema>'
        for line in raw.decode().splitlines():
            if line.startswith('INSERT INTO "'):
                table=line.split('"',2)[1]
            elif line.startswith(('CREATE ','DELETE FROM ','COMMIT;')):
                table='<schema>'
            result.setdefault(table,[]).append(line)
        return result
    before,after=tables(expected),tables(actual)
    changed=[]
    for table in sorted(before.keys()|after.keys()):
        left,right=before.get(table,[]),after.get(table,[])
        if left==right:continue
        removed=Counter(left)-Counter(right);added=Counter(right)-Counter(left)
        changed.append((table,len(left),len(right),sum(removed.values()),sum(added.values()),
            [x[:500] for x in sorted(removed)[:2]],[x[:500] for x in sorted(added)[:2]]))
    return changed


def qualify_counted_food_receipt(c,scheduler):
    """Qualify the settlement/handoff kernel, not production feeding admission."""
    from rpg_world.population import (create_group,group_view,load_identified_group_execution,
        resolve_group_member,store_identified_group_execution)
    from rpg_world.state import advance_subday_clock
    opening=digest(c);tick=scheduler.clock(c);closing=tick+2
    assert tick//48==closing//48
    location=val(c,"select current_location_id from actors where actor_type='character' and status='active' and current_location_id is not null order by id limit 1")
    owner=val(c,"select id from actors where current_location_id=? and actor_type='character' and status='active' order by id limit 1",(location,))
    c.execute('begin immediate')
    try:
        scheduler.define_biology(c,'qualification-counted-meal',capabilities=('sleep','eat'),
            needs=('hunger','fatigue'),initial_needs={'hunger':80,'fatigue':20})
        group=create_group(c,'Counted meal receipt qualification',location,'qualification-counted-meal',
            4,cadence_ticks=48,birth_ppm=0,death_ppm=0)
        identities=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? order by uid',(group,)))
        item=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,status,acquired_day)
            values(?,?,?,'food',2,'held',?)""",(owner,owner,'Counted meal qualification ration',tick//48)).lastrowid
        scheduler.authorize_collective_food(c,group,item,owner)
        # Both adapters receive the same grant and fixed closing physiology.
        # This fixture isolates settlement from the physiology and admission
        # checks exercised separately by the continuous campaign.
        activity=runtime.frontier_activity(f'eat:{item}',tick,2,start_location=location)
        baseline=digest(c)
        def run(mode):
            c.execute('savepoint counted_food_receipt')
            try:
                if mode=='singleton':scheduler.expand_population_execution(c,group)
                elif mode=='mixed':assert resolve_group_member(scheduler,c,group,2)==identities[2]
                native=c.execute('select actor from sched_group_identities where cohort=? and actor is not null order by uid',(group,)).fetchall()
                for actor, in native:scheduler.persist_subset_activity(c,group,actor,activity)
                states,frontier=load_identified_group_execution(c,group)
                assert not states or frontier==tick
                assert advance_subday_clock(c,2,expected_tick=tick)==closing
                if states:
                    store_identified_group_execution(c,group,[(intervals,dict(state,activity=activity)) for intervals,state in states],closing)
                scheduler.settle_activity_frontier(c,closing)
                assert group_view(c,group)['anonymous']==4-len(native)
                assert val(c,'select quantity from possessions where id=?',(item,))==0
                # Extraction copies committed memory and receipts; it must not
                # observe the result a second time or debit any more food.
                scheduler.expand_population_execution(c,group)
                result=[]
                for uid,actor in identities.items():
                    history=tuple(row(c,'select decision,result from sched_actions where id=?',(f'frontier:{tick}:{actor}',)))
                    learning=row(c,'select signature,prediction,memory_hash from sched_learning where actor=?',(actor,))
                    memory=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
                    assert (learning is not None)==(uid<=2)
                    assert (memory is not None)==(uid<=2)
                    result.append((actor,actor_mind(c,actor),history,tuple(learning) if learning else None,
                        tuple(memory) if memory else None))
                assert val(c,'select quantity from possessions where id=?',(item,))==0
                return result,digest(c)
            finally:
                c.execute('rollback to counted_food_receipt')
                c.execute('release counted_food_receipt')
                assert digest(c)==baseline
        reference,_=run('singleton')
        for mode in ('counted','mixed'):
            actual,checksum=run(mode)
            assert actual==reference,(mode,'Counted meal settlement changed subjective state or receipts')
            assert run(mode)==(actual,checksum),(mode,'Counted meal settlement replay diverged')
    finally:
        c.rollback()
        assert digest(c)==opening
    print('PASS actual counted food debit, Aevum reward, Maxim snapshot and receipt handoff with scarce portions',flush=True)


def logical_frontier_digest(c):
    """Compare complete logical state after extraction, excluding physical storage only."""
    import hashlib
    physical=('explore_minds','sched_actor_detail','sched_detail_events','sched_need_states','sched_need_values')
    prefixes=tuple(f'INSERT INTO "{name}"' for name in physical)
    h=hashlib.sha256()
    for line in sorted(line for line in c.iterdump() if not line.startswith(prefixes)):
        h.update((line+'\n').encode())
    h.update(dump([(actor,actor_mind(c,actor)) for actor, in c.execute(
        'select actor from explore_minds order by actor')]).encode())
    return h.hexdigest()


def qualify_compressed_feeding(c,scheduler,*,instructed=False,shared=False,selective=False):
    """Continuous native scheduler qualification with real grants and scarce food."""
    from rpg_world.population import (create_group,group_view,load_identified_group_execution,resolve_group_member)
    from rpg_world.characters import new_activity_mind
    opening=digest(c);tick=scheduler.clock(c)
    needs={'hunger':80 if instructed else 100,'fatigue':0}
    duration=scheduler.activity_duration(c,new_activity_mind(needs),'eat')
    length=duration+3
    assert tick%48+length<48
    location=val(c,"""select l.id from locations l where not exists(
        select 1 from actors a where a.current_location_id=l.id and a.actor_type='character'
        and a.status not in ('dead','deceased','historical')) order by l.id limit 1""")
    assert location is not None
    c.execute('begin immediate')
    try:
        scheduler.define_biology(c,'qualification-compressed-diner',capabilities=('eat',),needs=tuple(needs),initial_needs=needs)
        scheduler.define_biology(c,'qualification-compressed-food-owner',capabilities=(),needs=tuple(needs),
            initial_needs={'hunger':0,'fatigue':0})
        owner=c.execute("""insert into actors(name,actor_type,subtype,home_location_id,current_location_id,status)
            values('Compressed food owner','character','qualification-compressed-food-owner',?,?,'active')""",(location,location)).lastrowid
        scheduler.bind_biology(c,owner,'qualification-compressed-food-owner',initial_needs={'hunger':0,'fatigue':0})
        size=2 if shared else 4
        groups=[create_group(c,f'Compressed feeding qualification {i}',location,'qualification-compressed-diner',size,
            cadence_ticks=48,birth_ppm=0,death_ppm=0) for i in range(2 if shared else 1)]
        portions=6 if instructed else 2 if selective else 3 if shared else 2
        if selective:
            # The first group's lowest UID dies at meal settlement; the
            # second group has an uncaptured running basic activity.
            assert shared and not instructed
            c.execute('update sched_population_groups set next_tick=?,death_ppm=500000 where cohort=?',(tick+duration,groups[0]))
        item=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,status,acquired_day)
            values(?,?,?,'food',?,'held',?)""",(owner,owner,'Compressed feeding ration',portions,tick//48)).lastrowid
        kind=f'eat:{item}'
        requests={}
        identities={}
        for group in groups:
            scheduler.authorize_collective_food(c,group,item,owner)
            if instructed:
                requests[group]=f'compressed-eat-request:{group}'
                scheduler.instruct(c,requests[group],{'cohort':group},kind,24,priority=99)
            for uid,actor in c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? order by uid',(group,)):
                identities[group,uid]=actor
        ordered=sorted(identities)
        victim=ordered[0] if selective else None
        successful=set([address for address in ordered if address!=victim][:portions])
        if selective:
            scheduler.schedule_subset_activities(c,groups[1],tick,'qualification-compressed-diner',1,10,interval=(1,1))
        baseline=digest(c)
        if shared:
            # An unqualified colocated peer must invalidate joint admission,
            # not leave one cohort running against an unproven population.
            c.execute('savepoint unqualified_colocated_peer')
            try:
                scheduler.instruct(c,'unqualified-peer',{'cohort':groups[1]},'family',kind='once')
                scheduler.schedule_activity_frontier(c,tick)
                assert all(group_view(c,g)['anonymous']==0 for g in groups)
            finally:
                c.execute('rollback to unqualified_colocated_peer')
                c.execute('release unqualified_colocated_peer')
            assert digest(c)==baseline
        def run(mode):
            c.execute('savepoint compressed_feed_reference')
            try:
                if mode=='singleton':
                    for group in groups:scheduler.expand_population_execution(c,group)
                extracted={ordered[2]} if selective else set()
                snapshots=[]
                for offset in range(length):
                    if mode=='mixed':
                        # Compare mid-meal transfer if the native duration
                        # permits it, and transfer learned memory after closing.
                        address=ordered[1] if offset==min(1,duration-1) else ordered[3] if offset==duration+1 else None
                        if address is not None:
                            assert resolve_group_member(scheduler,c,*address)==identities[address]
                            extracted.add(address)
                    scheduler.simulate_tick(c)
                    if selective and offset==duration-1:extracted.add(victim)
                    for group in groups:
                        expected=0 if mode=='singleton' else size-sum(g==group for g,_ in extracted)
                        view=group_view(c,group)
                        assert view['anonymous']==expected,(mode,offset,view)
                        assert view['population_estimate']==size-int(selective and victim in extracted and group==groups[0])
                        if selective and mode!='singleton':
                            linked={uid for uid, in c.execute('select uid from sched_group_identities where cohort=? and actor is not null',(group,))}
                            assert linked=={uid for g,uid in extracted if g==group}
                        assert val(c,"""select count(*) from sched_group_identities i join actors a on a.id=i.reserved_actor_id
                            where i.cohort=?""",(group,))==size-expected
                        if expected and offset==duration-1:
                            subsets,frontier=load_identified_group_execution(c,group)
                            assert frontier==tick+duration
                            for intervals,state in subsets:
                                receipt=state['activity_receipts'][-1]
                                assert receipt['activity']['kind']==kind
                                for first,last in intervals:
                                    for uid in range(first,last+1):
                                        assert (group,uid)!=victim
                                        assert receipt['outcome']['status']==('completed' if (group,uid) in successful else 'invalidated')
                                if receipt['outcome']['status']=='completed':
                                    assert state['memory']['sha256']==receipt['learning']['sha256']
                    snapshots.append(digest(c))
                observed=digest(c)
                reports={(g,uid):scheduler.outcomes(c,{'cohort':g,'uid':uid},tick) for g,uid in identities}
                assert digest(c)==observed,'Outcome projection expanded or mutated the population'
                for group in groups:scheduler.expand_population_execution(c,group)
                for (group,uid),actor in identities.items():
                    actual=scheduler.outcomes(c,{'cohort':group,'uid':uid},tick)
                    report=reports[group,uid]
                    assert actual['activities']==report['activities'],(mode,group,uid,actual,report)
                    if instructed:
                        prior=next(i for i in report['instructions'] if i['origin_instruction']==requests[group])
                        closing=next(i for i in actual['instructions'] if i['origin_instruction']==requests[group])
                        assert prior['consumed_action']==closing['consumed_action'],(mode,uid,prior,closing)
                    receipt=tuple(row(c,"""select kind,started_tick,due_tick,finished_tick,status from sched_activities
                        where actor=? order by started_tick limit 1""",(actor,)))
                    status='interrupted' if (group,uid)==victim else 'completed' if (group,uid) in successful else 'invalidated'
                    assert receipt==(kind,tick,tick+duration,tick+duration,status),(mode,group,uid,receipt)
                    if (group,uid)==victim:
                        assert val(c,'select status from actors where id=?',(actor,))=='deceased'
                        assert val(c,"select count(*) from life_events where actor_id=? and event_kind='death'",(actor,))==1
                        assert val(c,'select membership_status from cohort_memberships where cohort_id=? and actor_id=?',(group,actor))=='former'
                    if instructed:
                        assert val(c,"""select i.consumed_action from sched_instructions i join sched_collective_members m
                            on m.execution=i.id where i.actor=? and m.instruction=?""",(actor,requests[group]))==f'frontier:{tick}:{actor}'
                assert val(c,'select quantity from possessions where id=?',(item,))==(0 if not instructed else
                    portions-val(c,"select count(*) from sched_activities where kind=? and status='completed'",(kind,)))
                assert_database_integrity(c)
                return logical_frontier_digest(c),snapshots
            finally:
                c.execute('rollback to compressed_feed_reference')
                c.execute('release compressed_feed_reference')
                assert digest(c)==baseline
        reference,_=run('singleton')
        counted,history=run('counted')
        assert counted==reference,'Compressed feeding changed authoritative logical outcomes'
        assert run('counted')==(counted,history),'Compressed feeding replay diverged'
        mixed,_=run('mixed')
        assert mixed==reference,'Meal extraction changed authoritative logical outcomes'
    finally:
        c.rollback()
        assert digest(c)==opening
    print('PASS qualified actual compressed feeding '+('shared scarcity with selective native fallback and mortality' if selective else 'shared cross-cohort scarcity' if shared else 'collective instruction' if instructed else 'scarce autonomous portions')+
        ', singleton and mixed extraction parity, exact replay',flush=True)


def qualify_compressed_basic(c,scheduler,*,idle=False,partial=False,interruption=None,windowed=False,legacy=False,births=False,mortality=False):
    """Compare real native campaign frontiers with and without actor expansion."""
    from rpg_world.population import (create_group,group_view,load_identified_group_execution,
        resolve_group_member,store_identified_group_execution)
    from rpg_world.characters import sleep_need_gate,project_need_quantities,MIN_SLEEP_NEED_GATE
    opening=digest(c);tick=scheduler.clock(c)
    length=6 if idle else 4
    assert tick%48+length<48
    location=val(c,"""select l.id from locations l where not exists(
        select 1 from actors a where a.current_location_id=l.id and a.actor_type='character'
        and a.status not in ('dead','deceased','historical')) order by l.id limit 1""")
    assert location is not None,'No isolated native location for compressed sleep qualification'
    c.execute('begin immediate')
    try:
        scheduler.define_biology(c,'qualification-compressed-sleep',sleep_duration_scale=.25,
            awake_scale=.25 if partial or windowed else 1,sleep_threshold=45,capabilities=('sleep','eat'),needs=('hunger','fatigue'),
            initial_needs={'hunger':100 if interruption=='urgent' else 20,'fatigue':0 if windowed else 80})
        group=create_group(c,'Compressed sleep qualification',location,'qualification-compressed-sleep',
            4,cadence_ticks=2 if births or mortality else 48,
            birth_ppm=250000 if mortality else 500000 if births else 0,
            death_ppm=500000 if mortality else 50000 if births else 0)
        if interruption=='urgent':
            scheduler.define_biology(c,'qualification-compressed-interrupt-owner',capabilities=(),
                needs=('hunger','fatigue'),initial_needs={'hunger':0,'fatigue':0})
            owner=c.execute("""insert into actors(name,actor_type,subtype,home_location_id,current_location_id,status)
                values('Interrupt food owner','character','qualification-compressed-interrupt-owner',?,?,'active')""",(location,location)).lastrowid
            scheduler.bind_biology(c,owner,'qualification-compressed-interrupt-owner',initial_needs={'hunger':0,'fatigue':0})
            item=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,status,acquired_day)
                values(?,?,'Interrupt ration','food',6,'held',?)""",(owner,owner,tick//48)).lastrowid
            scheduler.authorize_collective_food(c,group,item,owner)
            c.execute("update possessions set quantity=0,status='consumed' where id=?",(item,))
        if idle:
            # Two identities remain event-waiting; two reach the sleep gate
            # after the first actual awake integration and must wake together.
            threshold=sleep_need_gate(45)
            resting={'hunger':20,'fatigue':0}
            near_gate={'hunger':20,'fatigue':threshold-.1}
            after=project_need_quantities(near_gate,.5,scheduler.api.apply_awake_need_drift)
            assert near_gate['fatigue']<threshold<=after['fatigue'],(near_gate,after)
            store_identified_group_execution(c,group,[
                ([(1,1),(3,3)],{'needs':resting}),
                ([(2,2),(4,4)],{'needs':near_gate}),
            ],tick)
        elif windowed:
            scheduler.instruct(c,'compressed-window-request',{'cohort':group},'idle',24,priority=99,
                delay=1,window=(tick%48+2,tick%48+4))
        else:
            scheduler.instruct(c,'compressed-sleep-request',{'cohort':group},'sleep',24,priority=99)
            if partial:
                # Only the tired noncontiguous identities can execute the
                # request. The others reconsider in the same compressed owner.
                resting={'hunger':20,'fatigue':0}
                projected=resting
                for _ in range(length):
                    projected=project_need_quantities(projected,.125,scheduler.api.apply_awake_need_drift)
                assert projected['fatigue']<MIN_SLEEP_NEED_GATE,projected
                store_identified_group_execution(c,group,[
                    ([(1,1),(3,3)],{'needs':{'hunger':20,'fatigue':80}}),
                    ([(2,2),(4,4)],{'needs':resting}),
                ],tick)
        if legacy:
            # Restore a genuine earlier subset opening without the complete
            # captured basic decision. Only its two UIDs need native fallback.
            for uid in (2,4):
                scheduler.schedule_subset_activities(c,group,tick,'qualification-compressed-sleep',.25,45,
                    interval=(uid,uid))
        identities=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? order by uid',(group,)))
        baseline=digest(c)
        if births:
            from rpg_world import population
            c.execute('savepoint zero_change_review')
            try:
                c.execute('update sched_population_groups set next_tick=?,birth_ppm=0 where cohort=?',(tick,group))
                opening_membership=load_identified_group_execution(c,group)
                with patch.object(population,'store_identified_group_execution',wraps=population.store_identified_group_execution) as persist:
                    population.advance_groups(c,tick)
                    assert persist.call_count==0,'Zero-change review rewrote execution membership'
                assert load_identified_group_execution(c,group)==opening_membership
                assert val(c,'select death_carry from sched_population_groups where cohort=?',(group,))==200000
            finally:
                c.execute('rollback to zero_change_review')
                c.execute('release zero_change_review')
            assert digest(c)==baseline
        if partial or legacy:
            try:scheduler.expand_population_execution(c,group,retain_plan=[([(1,4)],{'needs':{'hunger':20,'fatigue':80}})])
            except ValueError as exc:assert 'disjoint opening identity interval suffixes' in str(exc)
            else:raise AssertionError('Invalid retention span was accepted')
            assert digest(c)==baseline,'Rejected selective extraction mutated the frontier'
        if legacy:
            from rpg_world import population
            participant=next(p for p in scheduler.collective_activity_participants(c) if p[0]==group)
            plan=scheduler.compressed_basic_plan(c,tick,participant)
            assert [interval for intervals,_ in plan for interval in intervals]==[(1,1),(3,3)]
            with patch.object(scheduler,'inherit_subset_execution',side_effect=ValueError('injected native inheritance failure')):
                try:scheduler.expand_population_execution(c,group,retain_plan=plan)
                except ValueError as exc:assert str(exc)=='injected native inheritance failure'
                else:raise AssertionError('Failed inheritance accepted')
            assert digest(c)==baseline,'Failed inheritance left owners or retained decisions changed'
            c.execute('savepoint atomic_retained_plan')
            try:
                with patch.object(population,'store_identified_group_execution',wraps=population.store_identified_group_execution) as persist, \
                     patch.object(population,'verify_group_identities',wraps=population.verify_group_identities) as census:
                    assert scheduler.expand_population_execution(c,group,retain_plan=plan)==[identities[2],identities[4]]
                    assert persist.call_count==1,'Retained decision plan written more than once'
                    assert census.call_count==2,'Batch extraction repeated the permanent census per member'
                assert load_identified_group_execution(c,group)==(population.merge_identified_execution_subsets(plan),tick)
            finally:
                c.execute('rollback to atomic_retained_plan')
                c.execute('release atomic_retained_plan')
            assert digest(c)==baseline
        def run(mode):
            c.execute('savepoint compressed_sleep_reference')
            try:
                if mode=='singleton':scheduler.expand_population_execution(c,group)
                snapshots=[]
                for offset in range(length):
                    if offset==1:
                        if mortality and mode=='counted':
                            participant=next(p for p in scheduler.collective_activity_participants(c) if p[0]==group)
                            plan=scheduler.compressed_basic_plan(c,tick+offset,participant)
                            assert [interval for intervals,_ in plan for interval in intervals]==[(3,4)]
                            before=digest(c)
                            with patch.object(scheduler,'inherit_subset_execution',side_effect=ValueError('victim inheritance failed')):
                                try:scheduler.expand_population_execution(c,group,retain_plan=plan)
                                except ValueError as exc:assert str(exc)=='victim inheritance failed'
                                else:raise AssertionError('Partial mortality extraction accepted failed inheritance')
                            assert digest(c)==before
                        if interruption=='cancelled':
                            scheduler.cancel_instruction(c,'compressed-sleep-request',{'cohort':group})
                        elif interruption=='urgent':
                            c.execute("update possessions set quantity=6,status='held' where id=?",(item,))
                    if mode=='mixed' and offset==2:
                        assert resolve_group_member(scheduler,c,group,3)==identities[3]
                        if idle:
                            waiting=row(c,'select due_tick from sched_reconsider where actor=?',(identities[3],))
                            assert waiting is not None and waiting[0] is None
                    scheduler.simulate_tick(c)
                    total=(4,3,3,2)[offset] if mortality else (4,6,6,9)[offset] if births else 4
                    allocated=(4 if offset==0 else 5) if mortality else total
                    mixed_living=mode=='mixed' and (offset==2 if mortality else offset>=2)
                    expected=0 if mode=='singleton' else (2 if legacy else total)-mixed_living
                    view=group_view(c,group)
                    assert (view['population_estimate'],view['anonymous'])==(total,expected),(mode,offset,view)
                    if mortality:
                        retired=set(range(1,(1,3,3,4)[offset]))
                        assert {uid for uid, in c.execute('select uid from sched_group_identities where cohort=? and retired=1',(group,))}==retired
                        linked={uid for uid, in c.execute('select uid from sched_group_identities where cohort=? and actor is not null',(group,))}
                        assert linked==(set(range(1,allocated+1)) if mode=='singleton' else retired|({3} if mixed_living else set()))
                        if offset in (1,3):
                            review=(4,1,2) if offset==1 else (3,0,1)
                            assert tuple(row(c,'select anonymous_before,births,deaths from sched_group_reviews where cohort=? and tick=?',(group,tick+offset+1)))==review
                        if offset==1 and mode=='singleton':
                            newborn=val(c,'select actor from sched_group_identities where cohort=? and uid=5',(group,))
                            assert actor_mind(c,newborn)['needs']=={'hunger':20,'fatigue':80}
                            assert not row(c,'select 1 from sched_activities where actor=?',(newborn,))
                    if births and offset in (1,3):
                        # Births are closing arrivals with reserved identities,
                        # no elapsed needs, no decisions and no inherited action.
                        first=5 if offset==1 else 7
                        newborn=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? and uid>=? order by uid',(group,first)))
                        assert list(newborn)==list(range(first,total+1))
                        assert tuple(row(c,"""select anonymous_before,births,deaths from sched_group_reviews
                            where cohort=? and tick=?""",(group,tick+offset+1)))==(first-1,total-first+1,0)
                        if mode=='singleton':
                            for actor in newborn.values():
                                assert actor_mind(c,actor)['needs']=={'hunger':20,'fatigue':80}
                                assert not row(c,'select 1 from sched_activities where actor=?',(actor,))
                        assert val(c,'select death_carry from sched_population_groups where cohort=?',(group,))==(200000 if offset==1 else 500000)
                    if (partial or windowed or legacy) and mode!='singleton':
                        linked={uid for uid,actor in c.execute('select uid,actor from sched_group_identities where cohort=? and actor is not null',(group,))}
                        expected_linked=({2,4} if legacy else set())|({3} if mode=='mixed' and offset>=2 else set())
                        assert linked==expected_linked,(offset,linked)
                    assert val(c,"""select count(*) from sched_group_identities i join actors a on a.id=i.reserved_actor_id
                        where i.cohort=?""",(group,))==allocated-expected
                    if expected:
                        subsets,frontier=load_identified_group_execution(c,group)
                        assert frontier==tick+offset+1
                        for intervals,state in subsets:
                            if mortality:
                                members={uid for first,last in intervals for uid in range(first,last+1)}
                                assert not members.intersection(retired)
                                for uid in members:
                                    if uid==5 and offset==1:
                                        assert state=={'needs':{'hunger':20,'fatigue':80}}
                                    elif uid==5:
                                        assert state['activity']['kind']=='sleep' and state['activity']['started_tick']==tick+2
                                    elif offset<3:
                                        assert state['activity']['kind']=='sleep' and state['activity']['started_tick']==tick
                                    else:
                                        assert state['activity_receipts'][-1]['outcome']=={'status':'completed','duration':4}
                            elif births:
                                members={uid for first,last in intervals for uid in range(first,last+1)}
                                for uid in members:
                                    if (offset==1 and uid>=5) or (offset==3 and uid>=7):
                                        assert state=={'needs':{'hunger':20,'fatigue':80}},(offset,uid,state)
                                    elif uid>=5:
                                        assert state['activity']['kind']=='sleep' and state['activity']['started_tick']==tick+2
                                        assert not state.get('activity_receipts')
                                    elif offset<3:
                                        assert state['activity']['kind']=='sleep' and state['activity']['started_tick']==tick
                                    else:
                                        assert state['activity_receipts'][-1]['outcome']=={'status':'completed','duration':4}
                            elif idle:
                                members={uid for first,last in intervals for uid in range(first,last+1)}
                                if members.intersection({1,3}):
                                    assert not state.get('activity')
                                    assert 'reconsider_due_tick' in state and state['reconsider_due_tick'] is None,(offset,state)
                                if members.intersection({2,4}):
                                    if offset==0:assert 'reconsider_due_tick' not in state and not state.get('activity')
                                    elif offset<4:assert state['activity']['kind']=='sleep'
                                    else:assert state['activity_receipts'][-1]['outcome']=={'status':'completed','duration':4}
                            elif windowed:
                                assert not state.get('activity')
                                if offset<2:
                                    assert state['reconsider_due_tick'] is None and not state.get('activity_receipts')
                                else:
                                    assert len(state['activity_receipts'])==1
                                    receipt=state['activity_receipts'][0]
                                    assert receipt['activity']['instruction']=='compressed-window-request'
                                    assert receipt['activity']['started_tick']==tick+2 and receipt['finished_tick']==tick+3
                                    assert receipt['outcome']=={'status':'completed','duration':1}
                                    if offset==3:assert state['reconsider_due_tick'] is None
                            elif partial:
                                members={uid for first,last in intervals for uid in range(first,last+1)}
                                if members.intersection({2,4}):
                                    assert not state.get('activity') and not state.get('activity_receipts')
                                    assert state['reconsider_due_tick'] is None
                                else:
                                    if offset<3:assert state['activity']['kind']=='sleep'
                                    else:assert state['activity_receipts'][-1]['outcome']=={'status':'completed','duration':4}
                            elif interruption:
                                if offset==0:assert state['activity']['kind']=='sleep'
                                else:
                                    receipt=state['activity_receipts'][0]
                                    reason='originating instruction cancelled' if interruption=='cancelled' else 'urgent feasible food action'
                                    assert receipt['outcome']=={'status':'interrupted','reason':reason,'duration':1},(mode,offset,state)
                                    assert receipt['finished_tick']==tick+1
                                    assert receipt['activity']['instruction']=='compressed-sleep-request'
                                    if offset==1 and interruption=='urgent':assert state['activity']['kind']==f'eat:{item}'
                            elif offset<3:assert state['activity']['kind']=='sleep'
                            else:
                                assert state['activity_receipts'][-1]['outcome']=={'status':'completed','duration':4}
                    snapshots.append(digest(c))
                scheduler.expand_population_execution(c,group)
                assert group_view(c,group)['anonymous']==0
                final_identities=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? order by uid',(group,)))
                assert all(final_identities[uid]==actor for uid,actor in identities.items())
                for uid,actor in final_identities.items():
                    receipt=row(c,"select kind,started_tick,due_tick,finished_tick,status from sched_activities where actor=? order by started_tick",(actor,))
                    if mortality and uid<=3:
                        finished=tick+(2 if uid<=2 else 4)
                        assert tuple(receipt)==('sleep',tick,tick+4,finished,'interrupted'),(mode,uid,receipt)
                        assert val(c,'select status from actors where id=?',(actor,))=='deceased'
                        assert val(c,"select count(*) from life_events where actor_id=? and event_kind='death'",(actor,))==1
                        assert val(c,'select membership_status from cohort_memberships where cohort_id=? and actor_id=?',(group,actor))=='former'
                        result=json.loads(val(c,'select result from sched_actions where id=?',(f'frontier:{tick}:{actor}',)))
                        assert result['outcome']=={'status':'interrupted','reason':'death, native travel or native location changed','duration':finished-tick}
                    elif births and uid>=7:
                        assert receipt is None and actor_mind(c,actor)['needs']=={'hunger':20,'fatigue':80}
                    elif (births or mortality) and uid>=5:
                        assert tuple(receipt)==('sleep',tick+2,tick+6,None,'running'),(mode,uid,receipt)
                    elif (idle and uid in (1,3)) or (partial and uid in (2,4)):
                        assert receipt is None,(mode,uid,receipt)
                        waiting=row(c,'select due_tick from sched_reconsider where actor=?',(actor,))
                        assert waiting is not None and waiting[0] is None
                        if partial:
                            instruction=row(c,"""select i.consumed_action from sched_instructions i join sched_collective_members m
                                on m.execution=i.id where i.actor=? and m.instruction='compressed-sleep-request'""",(actor,))
                            assert instruction is not None and instruction[0] is None
                    elif idle:
                        assert tuple(receipt)==('sleep',tick+1,tick+5,tick+5,'completed'),(mode,uid,tuple(receipt))
                    elif windowed:
                        assert tuple(receipt)==('idle',tick+2,tick+3,tick+3,'completed'),(mode,uid,tuple(receipt))
                        assert val(c,'select count(*) from sched_activities where actor=?',(actor,))==1
                        waiting=row(c,'select due_tick from sched_reconsider where actor=?',(actor,))
                        assert waiting is not None and waiting[0] is None
                        assert val(c,"""select i.consumed_action from sched_instructions i join sched_collective_members m
                            on m.execution=i.id where i.actor=? and m.instruction='compressed-window-request'""",(actor,))==f'frontier:{tick+2}:{actor}'
                    elif interruption:
                        assert tuple(receipt)==('sleep',tick,tick+4,tick+1,'interrupted'),(mode,uid,tuple(receipt))
                        history=scheduler.outcomes(c,{'cohort':group,'uid':uid},tick)
                        reason='originating instruction cancelled' if interruption=='cancelled' else 'urgent feasible food action'
                        assert history['activities'][0]['outcome']=={'status':'interrupted','reason':reason,'duration':1}
                        request=next(i for i in history['instructions'] if i['origin_instruction']=='compressed-sleep-request')
                        assert request['consumed_action']!=f'frontier:{tick}:{actor}'
                        if interruption=='cancelled':
                            assert request['cancelled_tick']==tick+1 and request['consumed_action'] is None
                    else:
                        assert tuple(receipt)==('sleep',tick,tick+4,tick+4,'completed'),(mode,actor,tuple(receipt))
                        assert val(c,"""select i.consumed_action from sched_instructions i join sched_collective_members m
                            on m.execution=i.id where i.actor=? and m.instruction='compressed-sleep-request'""",(actor,))==f'frontier:{tick}:{actor}'
                assert_database_integrity(c)
                return logical_frontier_digest(c),snapshots
            finally:
                c.execute('rollback to compressed_sleep_reference')
                c.execute('release compressed_sleep_reference')
                assert digest(c)==baseline
        reference,_=run('singleton')
        counted,history=run('counted')
        assert counted==reference,'Compressed sleep changed authoritative logical outcomes'
        assert run('counted')==(counted,history),'Compressed sleep rollback/replay diverged'
        mixed,_=run('mixed')
        assert mixed==reference,'Mid-sleep extraction changed authoritative logical outcomes'
        print('PASS qualified actual compressed '+('selective native mortality and simultaneous births' if mortality else 'nonlethal demographic reviews and births' if births else interruption+' interruption' if interruption else 'atomic selective fallback' if legacy else 'windowed request wake' if windowed else 'infeasible request waiting' if partial else 'idle and need wake' if idle else 'sleep')+
            ', singleton and mixed extraction parity, exact replay',flush=True)
    finally:
        c.rollback()
    assert digest(c)==opening


def qualify_universal(sources,opening,destination):
    """Production installation, all opening identities plus new life/species."""
    from rpg_world.state import actor_detail
    scheduler=Scheduler(sources)
    from engine.household_life import register_birth,resolved_biological_birth_parent
    from rpg_world.population import create_group,group_view
    import json
    with sqlite3.connect(str(destination)+'.universal') as c:
        c.row_factory=sqlite3.Row
        c.executescript(Path(opening).read_text())
        c.execute('pragma foreign_keys=on')
        def resources():
            return tuple(tuple(tuple(r) for r in c.execute(f'select * from {t} order by id'))
                         for t in ('possessions','resources','commercial_stock','civilian_enterprises'))
        before=resources()
        scheduler.install(c)
        assert resources()==before,'Installation minted or changed native possessions/stock/cash'
        tick=scheduler.clock(c);day=tick//48
        natives=[a for a, in c.execute("""select id from actors where actor_type='character'
            and status not in ('dead','deceased','historical') order by id""")]
        statuses=dict(c.execute("select status,count(*) from actors where actor_type='character' group by status order by status"))
        print('Opening native character statuses',statuses,flush=True)
        assert len(natives)==sum(n for status,n in statuses.items() if status not in ('dead','deceased','historical')) and len(natives)>0
        assert not row(c,"select 1 from sched_roster r join actors a on a.id=r.actor where a.status in ('dead','deceased','historical')")
        assert val(c,'select count(*) from sched_roster')==len(natives)
        assert val(c,'select count(*) from sched_actor_biology')==len(natives)
        assert val(c,'select count(*) from sched_actor_detail where need_state is not null')==len(natives)
        # Every living identified character really carries physiology and can split
        # and merge it, rather than merely acquiring a detail-policy label.
        c.execute('begin immediate')
        for actor in natives:
            mind=actor_mind(c,actor)
            mode=scheduler.set_detail(c,actor,'detailed')
            assert mode['provider']=='specialist' and mode['need_state'] is None
            assert actor_mind(c,actor)==mind
            mode=scheduler.set_detail(c,actor,'aggregate')
            assert mode['need_state'] is not None and actor_mind(c,actor)==mind
            scheduler.set_detail(c,actor,'auto')
        c.commit()
        print('PASS universal opening enrolment and actual reversible physiology',len(natives),flush=True)
        qualify_opening_census(c)
        qualify_implicit_identities(c,scheduler,day)
        qualify_native_singleton_latent(c,scheduler,day)
        # Compare logical outcomes, not physical detail tables or transition logs.
        # This is a storage-detail reference, not yet counted execution.
        def detail_reference(policy):
            c.execute('begin immediate')
            try:
                for actor in natives:
                    scheduler.set_detail(c,actor,policy)
                outcomes=[]
                for _ in range(4):
                    scheduler.simulate_tick(c)
                    outcomes.append((
                        scheduler.clock(c),
                        tuple((actor,actor_mind(c,actor)) for actor in natives),
                        tuple(tuple(r) for r in c.execute('select * from sched_activities order by action')),
                        resources(),
                    ))
                return outcomes
            finally:
                c.rollback()
        opening_digest=digest(c)
        detailed=detail_reference('detailed')
        assert digest(c)==opening_digest
        aggregate=detail_reference('aggregate')
        assert digest(c)==opening_digest
        assert detailed==aggregate,'Physiology storage detail changed logical frontier outcomes'
        print('PASS four-frontier detailed/aggregate logical outcome equivalence',flush=True)
        qualify_compressed_basic(c,scheduler)
        qualify_compressed_basic(c,scheduler,idle=True)
        qualify_compressed_basic(c,scheduler,partial=True)
        qualify_compressed_basic(c,scheduler,legacy=True)
        qualify_compressed_basic(c,scheduler,births=True)
        qualify_compressed_basic(c,scheduler,mortality=True)
        qualify_compressed_basic(c,scheduler,windowed=True)
        qualify_compressed_basic(c,scheduler,interruption='cancelled')
        qualify_compressed_basic(c,scheduler,interruption='urgent')
        qualify_counted_food_receipt(c,scheduler)
        qualify_compressed_feeding(c,scheduler)
        qualify_compressed_feeding(c,scheduler,instructed=True)
        qualify_compressed_feeding(c,scheduler,shared=True)
        qualify_compressed_feeding(c,scheduler,shared=True,selective=True)
        start=commit_world_tick(c)
        initial=digest(c)
        # Preserve the exact SQL-dump contract while localizing a replay
        # failure to its earliest checked frontier and changed tables.
        import zlib
        reference={}
        def verify_replay_frontier(label,replay):
            actual='\n'.join(c.iterdump()).encode()
            if not replay:
                reference[label]=zlib.compress(actual,1)
                return
            expected=zlib.decompress(reference.pop(label))
            if actual!=expected:
                changed=describe_replay_difference(expected,actual)
                print('REPLAY DIVERGENCE',label,'changed tables',
                    [(t,old,new,removed,added) for t,old,new,removed,added,_,_ in changed],flush=True)
                for detail in changed[:8]:print('REPLAY TABLE',detail,flush=True)
                raise AssertionError(f'Exact world replay diverged at {label}')
        def run(replay=False):
            c.execute('begin immediate')
            location=val(c,'select current_location_id from actors where id=?',(natives[0],))
            def new(name,subtype):
                return c.execute("""insert into actors(name,actor_type,subtype,current_location_id,status)
                    values(?,'character',?,?,'active')""",(name,subtype,location)).lastrowid
            # A genuine native birth, using an existing living union.
            union=None
            for uid,a,b,plan in c.execute("""select u.id,u.actor_a_id,u.actor_b_id,u.family_plan_json from household_unions u
                    join actors a on a.id=u.actor_a_id join actors b on b.id=u.actor_b_id
                    where u.status='active' and u.started_day<=? and a.status='active' and b.status='active' order by u.id""",(day,)):
                parent=resolved_biological_birth_parent(c,a,b)
                if parent is not None and json.loads(plan or '{}').get('birth_parent_actor_id') in (None,parent):
                    union=uid;break
            assert union is not None,'Opening has no eligible native birth fixture'
            baby=register_birth(c,union,child_name='Universal qualification newborn',demographic_sex='female')
            monster=new('Universal qualification ogre','qualification_universal_ogre')
            for name,awake,duration in [('wolf',2,.5),('ogre',.5,1.5)]:
                scheduler.define_biology(c,'universal-'+name,awake_scale=awake,sleep_duration_scale=duration,
                    capabilities=('sleep','eat'),needs=('hunger','fatigue'),
                    native_subtypes=('qualification_universal_'+name,),initial_needs={'hunger':30,'fatigue':80})
            # The direct submit path must enrol a newly created character,
            # even before the next shared frontier.
            group=create_group(c,'Universal qualification wolf pack',location,'universal-wolf',5,cadence_ticks=48,birth_ppm=0,death_ppm=0)
            pet=scheduler.instruct_group(c,'universal-wolf-sleep',group,1,'sleep',48,priority=99)['actor']
            runtime.InstructionOperations().instruct(c,'universal-ogre-sleep',monster,'sleep',48,priority=99)
            assert actor_detail(c,baby)['provider']=='specialist'
            assert val(c,'select model from sched_actor_biology where actor=?',(baby,))=='native/infant'
            from rpg_world.population import _source_geography,_source_at_location
            birth_event=row(c,"select id,location_id from life_events where actor_id=? and event_kind='birth' order by id",(baby,))
            receipt=row(c,"select event,source,anchor_location from sched_native_life_receipts where actor=? and kind='birth'",(baby,))
            assert birth_event is not None and receipt is not None
            assert tuple(receipt)==(birth_event[0],_source_at_location(birth_event[1],*_source_geography(c)),birth_event[1])
            assert val(c,'select model from sched_actor_biology where actor=?',(pet,))=='universal-wolf'
            assert val(c,'select model from sched_actor_biology where actor=?',(monster,))=='universal-ogre'
            # A Caerness population identity uses the same enrolment and
            # reversible physiological representation immediately on resolution.
            sample=row(c,"""select p.partition_id,p.local_uid from background_person_profiles p left join background_population_identity_links l
                    on l.partition_id=p.partition_id and l.local_uid=p.local_uid where p.status='background'
                    and p.birth_day<=? and l.actor_id is null and l.latent_entity_id is null
                    and (l.status is null or l.status='background') order by p.partition_id,p.local_uid limit 1""",(day-18*365,))
            assert sample is not None
            identity=runtime.InstructionOperations().set_background_detail(c,*sample,'detailed')
            background=identity['actor'];mind=actor_mind(c,background)
            assert identity['provider']=='specialist'
            assert runtime.InstructionOperations().set_background_detail(c,*sample,'aggregate')['need_state'] is not None
            assert actor_mind(c,background)==mind
            scheduler.set_detail(c,background,'auto')
            # Calibrate a real need, not an instruction or a selected action.
            background_mind=actor_mind(c,background)
            background_mind['needs']['fatigue']=95
            persist_actor_mind(c,background,background_mind)
            assert not row(c,'select 1 from sched_instructions where actor=?',(background,))
            # Food and native enterprise stock are explicit test materials,
            # not production-created inventory.
            eligible=[a for a in natives if runtime.allowed_activity(c,a,'eat') and
                      val(c,'select current_location_id from actors where id=?',(a,)) is not None and
                      not runtime.active_native_travel(c,a)]
            target=next(a for a in eligible if runtime.allowed_activity(c,a,'eat-stock'))
            target_location=val(c,'select current_location_id from actors where id=?',(target,))
            # Baseline sleep threshold is autonomous preference, not capability.
            choice=scheduler.decide(c,target)
            assert 'sleep' in choice['scores']
            scheduler.instruct(c,'universal-town-week',target,ticks=336,kind='stay',location=target_location)
            independent=next(a for a in eligible if a!=target and row(c,'select 1 from simulation_profiles where actor_id=?',(a,)))
            native_before=val(c,'select count(*) from decisions where actor_id=?',(independent,))
            c.execute('update simulation_profiles set next_review_day=? where actor_id=?',(day+1,independent))
            good=c.execute("""insert into market_goods(good_key,name,category,base_price,unit)
                values('universal_qualification_ration','Universal qualification ration','food',2,'portion')""").lastrowid
            enterprise=c.execute("""insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,cash,capital,metadata_json,created_day,updated_day)
                values(?,'other',?,?,0,0,?,?,?)""",('Universal qualification stores',target,target_location,dump({'authority':'TEST_CALIBRATION'}),day,day)).lastrowid
            stock=scheduler.agriculture._stock_upsert(c,enterprise,target_location,good,64,day)
            food=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,status,acquired_day)
                values(?,?,?,'food',1,'held',?)""",(target,target,'Qualification food',day)).lastrowid
            scheduler.instruct(c,'universal-eat',target,f'eat:{food}',48,priority=100)
            probe=new('Universal qualification idle food waiter','qualification_idle_waiter')
            scheduler.define_biology(c,'universal-idle-waiter',capabilities=('sleep','eat'),
                sleep_threshold=45,needs=('hunger','fatigue'),native_subtypes=('qualification_idle_waiter',),
                initial_needs={'hunger':30,'fatigue':0})
            scheduler.ensure_enrolled(c,probe)
            all_actors=natives+[baby,pet,monster,background,probe]
            before_needs={a:actor_mind(c,a)['needs'] for a in all_actors}
            probe_decisions=[]
            decide=scheduler.decide
            def count_probe(db,actor):
                if actor==probe:probe_decisions.append(scheduler.clock(db))
                return decide(db,actor)
            c.commit()
            verify_replay_frontier('campaign setup',replay)
            for offset in range(336):
                c.execute('begin immediate')
                if offset==48:
                    # No instruction; automatic next-frontier enrolment must
                    # still pick up this unknown living creature.
                    late=new('Universal qualification unclassified creature','unclassified_creature')
                    all_actors.append(late)
                    assert not row(c,'select 1 from sched_roster where actor=?',(late,))
                if offset==10:
                    probe_food=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,status,acquired_day)
                        values(?,?,?,'food',1,'held',?)""",(probe,probe,'Idle wake qualification food',day)).lastrowid
                if offset<=10:
                    with patch.object(scheduler,'decide',new=count_probe):scheduler.simulate_tick(c)
                else:scheduler.simulate_tick(c)
                if offset<10:
                    assert probe_decisions==[tick],probe_decisions
                    assert tuple(row(c,'select actor,due_tick from sched_reconsider where actor=?',(probe,)))==(probe,None)
                if offset==10:
                    assert tick+10 in probe_decisions,probe_decisions
                assert scheduler.clock(c)==tick+offset+1
                if offset==48:
                    assert actor_detail(c,late)['provider']=='specialist'
                    before_needs[late]=actor_mind(c,late)['needs']
                if offset<335:
                    assert within_location(c,val(c,'select current_location_id from actors where id=?',(target,)),target_location)
                if (offset+1)%48==0:
                    commit_world_tick(c)
                    print('Full world day',(offset+1)//48,flush=True)
                else:c.commit()
                if offset==0 or (offset+1)%48==0:
                    verify_replay_frontier(f'tick {tick+offset+1}',replay)
            assert val(c,'select quantity from possessions where id=?',(food,))==0
            assert val(c,'select quantity from possessions where id=?',(probe_food,))==0
            print('PASS event-only idle waiter stays dormant for ten half-hours, then consumes real newly available food',flush=True)
            assert val(c,'select count(*) from decisions where actor_id=?',(independent,))>native_before
            assert val(c,'select count(*) from sched_clock_events')==7
            assert val(c,"select count(*) from sched_activities where actor=? and kind=? and status='completed'",(target,f'eat-stock:{stock}'))>=2
            assert val(c,"select count(*) from sched_activities where actor=? and kind='sleep' and status='completed'",(target,))>=2
            view=group_view(c,group)
            assert (view['population_estimate'],view['resolved'],view['anonymous'])==(5,5,0),view
            for actor, in c.execute('select actor from sched_group_identities where cohort=? and retired=0 order by uid',(group,)):
                assert actor is not None
                assert val(c,'select observed_tick from sched_roster where actor=?',(actor,))==tick+336
            for a in all_actors:
                if row(c,"select 1 from actors where id=? and status not in ('dead','deceased','historical')",(a,)):
                    assert actor_mind(c,a)['needs']!=before_needs[a],a
                    assert val(c,'select observed_tick from sched_roster where actor=?',(a,))==tick+336
            assert not row(c,"""select a.id from actors a left join sched_roster r on r.actor=a.id
                left join sched_actor_biology b on b.actor=a.id where a.actor_type='character'
                and a.status not in ('dead','deceased','historical') and (r.actor is null or b.actor is null)""")
            for a,duration in ((pet,8),(monster,24)):
                assert row(c,"select 1 from sched_activities where actor=? and kind='sleep' and status='completed' and due_tick-started_tick=?",(a,duration))
            assert not row(c,'select 1 from sched_instructions where actor=?',(background,))
            assert row(c,"select 1 from sched_activities where actor=? and kind='sleep' and status='completed'",(background,)), 'Resolved background character never autonomously completed sleep'
            before_read=digest(c)
            history=scheduler.outcomes(c,{'partition':sample[0],'uid':sample[1]},tick)
            direct=scheduler.outcomes(c,background,tick)
            assert history.pop('target')=={'partition':sample[0],'uid':sample[1]}
            assert history.pop('representation')=='actor' and history==direct
            assert digest(c)==before_read
            sleepers=val(c,"select count(distinct actor) from sched_activities where kind='sleep' and status='completed'")
            assert sleepers>=len(natives),sleepers
            assert not row(c,"select 1 from sched_activities where kind='idle'"),'Autonomous non-actions fabricated idle receipts'
            assert_database_integrity(c)
            result=digest(c)
            print('Seven-day full world initial and late participants',len(all_actors),'completed sleepers',sleepers,'hash',result,flush=True)
            return result
        first=run()
        commit_world_tick(c)
        assert branch_world_tick(c,start,'universal_population_replay')==tick
        assert digest(c)==initial
        assert run(replay=True)==first
        assert not reference
        commit_world_tick(c)
        print('PASS full-world seven-day concurrent physiology, native birth, species, background handoff, stock consumption and exact replay',first,flush=True)


class CalibratedFrontierScheduler(Scheduler):
    """The earlier focussed specialist scenarios isolate their calibrated minds.

    Production enrolment is qualified above on a separate actual opening
    world; calibration must never be part of normal installation.
    """
    def install_default_biologies(self,c):
        pass


def qualify(sources,opening,destination):
    sources=Path(sources).resolve()
    qualify_universal(sources,opening,destination)
    scheduler=CalibratedFrontierScheduler(sources)
    simulation=scheduler.sim
    with sqlite3.connect(destination) as c:
        c.row_factory=sqlite3.Row
        c.executescript(Path(opening).read_text())
        c.execute('pragma foreign_keys=on')
        scheduler.install(c)
        print('Native living characters',val(c,"select count(*) from actors where actor_type='character' and status not in ('dead','deceased','historical')"))
        print('Distinct descriptive native subtypes',val(c,"select count(distinct subtype) from actors where actor_type='character'"))
        assert val(c,'select count(*) from sched_roster')==0
        assert val(c,'select count(*) from sched_accounts')==0
        assert val(c,'select count(*) from explore_sites')==0
        # Real pinned PopSim, without optional interior-navigation providers.
        # The temporary route is explicit test data, not manufactured travel.
        site,parent=row(c,'select id,parent_location_id from locations where parent_location_id is not null order by id limit 1')
        c.execute('savepoint verify_journey')
        route={'qualification-road':{'from':str(parent),'to':str(site),'metres':2100,'open':True}}
        c.execute("insert into explore_sites values(?,'qualification','{}',?)",(site,dump(route)))
        journey=scheduler.verification_journey(c,parent,site)
        assert journey=={'outbound':[2,['qualification-road']],'inbound':[2,['qualification-road']],'ticks':4},journey
        route['qualification-road']['open']=False
        c.execute('update explore_sites set route=? where site=?',(dump(route),site))
        assert scheduler.verification_journey(c,parent,site) is None
        c.execute('rollback to verify_journey')
        c.execute('release verify_journey')
        print('PASS actual pinned PopSim verification round-trip duration and closed-route rejection',flush=True)
        day=simulation.current_day(c);tick=day*48+16
        for _ in range(16):
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        assert scheduler.clock(c)==tick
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
        scheduler.refresh_roster(c)
        c.commit()
        assert val(c,'select count(*) from sched_roster')==2
        assert val(c,'select count(*) from sched_accounts')==0
        # Test-only provisioning of native stock: the runtime never grants it.
        for actor in actors:
            enterprise=c.execute("""insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,cash,capital,
                metadata_json,created_day,updated_day) values(?,?,?,?,?,?,?,?,?)""",
                (f'qualification stock {actor}','other',actor,location,0,0,dump({'authority':'TEST_CALIBRATION'}),day,day)).lastrowid
            scheduler.agriculture._stock_upsert(c,enterprise,location,2,64,day)
            scheduler.bind_account(c,actor,enterprise,2)
        # The opening world's native review cadence may be longer than a week.
        # Make one unrelated native review due during the test, as a fixture,
        # without giving that character a specialist mind or any instruction.
        independent=val(c,"""select a.id from actors a join simulation_profiles p on p.actor_id=a.id
            where a.actor_type='character' and a.status='active' and a.id not in (?,?) order by a.id limit 1""",actors)
        assert independent is not None
        c.execute('update simulation_profiles set next_review_day=? where actor_id=?',(day+1,independent))
        opening_commit=commit_world_tick(c)
        initial=digest(c)
        def run():
            native_before=val(c,'select count(*) from decisions where actor_id=?',(independent,))
            c.execute('begin immediate')
            from engine.continuity import create_cohort,add_cohort_member
            team=create_cohort(c,'Qualification native team','qualification',location_id=location,
                start_day=day,population_estimate=len(actors),status='active')
            for actor in actors:add_cohort_member(c,team,actor,joined_day=day)
            group=scheduler.instruct(c,'team-stay',{'cohort':team},ticks=336,kind='stay',location=location)
            assert group['scope']=='known_native_members' and group['known_members']==len(actors)
            assert [m['actor'] for m in scheduler.collective_outcomes(c,team)['members']]==sorted(actors)
            # Real native membership changes suspend/reinstate the existing
            # request. Roll back the calibration before the seven-day run.
            before_membership=digest(c)
            c.execute('savepoint native_membership_rejoin')
            add_cohort_member(c,team,actors[0],joined_day=day,left_day=day,membership_status='former')
            scheduler.refresh_collective_instructions(c)
            member=next(m for m in scheduler.collective_outcomes(c,team)['members'] if m['actor']==actors[0])
            assert member['interruption_reason']==runtime.MEMBERSHIP_SUSPENDED and member['cancelled_tick'] is None
            add_cohort_member(c,team,actors[0],joined_day=day,membership_status='member')
            scheduler.refresh_collective_instructions(c)
            restored=next(m for m in scheduler.collective_outcomes(c,team)['members'] if m['actor']==actors[0])
            assert restored['execution']==member['execution'] and restored['interrupted_tick'] is None
            scheduler.cancel_instruction(c,'team-stay',actors[0])
            assert val(c,"select cancelled_tick from sched_instructions where id=?",(member['execution'],))==tick
            assert val(c,"select cancelled_tick from sched_instructions where id='team-stay'") is None
            c.execute('rollback to native_membership_rejoin')
            c.execute('release native_membership_rejoin')
            assert digest(c)==before_membership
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
            assert val(c,'select count(*) from decisions where actor_id=?',(independent,))>native_before
            assert val(c,'select count(*) from sched_clock_events')==7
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
        before_history=digest(c)
        for actor in actors:
            history=scheduler.outcomes(c,actor,tick)
            assert history['tick']==tick+336 and all(x['action'].endswith(f':{actor}') for x in history['activities'])
            meals=[a for a in history['activities'] if a['kind']=='meal' and a['status']=='completed']
            assert len(meals)==12 and meals[0]['outcome']['food_consumed']==1
            assert not any(k in meals[0]['outcome'] for k in ('before','after','chain'))
            assert any(i['kind']=='stay' for i in history['instructions'])
        assert scheduler.outcomes(c,independent,tick)['native_decision_receipts']
        assert digest(c)==before_history
        print('PASS read-only actor-scoped outcome and instruction history without unrelated account balances')
        # The two buyers have equivalent local resources, need and instructions.
        # Both begin the same recipe at the same tick; the native market lot has
        # only enough stock for one purchase. No alternative supplier exists.
        assert branch_world_tick(c,opening_commit,'specialist_contention')==tick
        c.execute('begin immediate')
        good=c.execute("""insert into market_goods(good_key,name,category,base_price,unit,notes)
            values('qualification_meal','Qualification meal','food',2,'portion','TEST_CALIBRATION')""").lastrowid
        seller=c.execute("""insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,cash,capital,
            metadata_json,created_day,updated_day) values(?,?,?,?,?,?,?,?,?)""",
            ('qualification limited stock','other',None,location,0,0,dump({'authority':'TEST_CALIBRATION'}),day,day)).lastrowid
        scheduler.agriculture._stock_upsert(c,seller,location,good,2,day)
        for actor in actors:
            account=scheduler.accounts(c)[actor]
            c.execute('update civilian_enterprises set cash=4 where id=?',(account['enterprise'],))
            c.execute('update sched_accounts set food_good=? where actor=?',(good,actor))
            mind=actor_mind(c,actor);mind['needs'].update(hunger=80,fatigue=0)
            persist_actor_mind(c,actor,mind)
            scheduler.instruct(c,f'limited-meal:{actor}',actor,'meal',8,priority=99)
        c.commit()
        contention_commit=commit_world_tick(c)
        def contest():
            for _ in range(2):
                c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
            results=[tuple(x) for x in c.execute("""select actor,kind,status,started_tick,due_tick
                from sched_activities order by actor""")]
            assert results==[(actors[0],'meal','completed',tick,tick+2),
                             (actors[1],'meal','invalidated',tick,tick+2)],results
            assert scheduler.accounts(c)[actors[0]]['food']==1 and scheduler.accounts(c)[actors[1]]['food']==0
            assert scheduler.accounts(c)[actors[0]]['cash']==0 and scheduler.accounts(c)[actors[1]]['cash']==4
            assert val(c,'select quantity from commercial_stock where enterprise_id=? and good_id=?',(seller,good))==0
            assert val(c,'select cash from civilian_enterprises where id=?',(seller,))==4
            assert_database_integrity(c)
            return digest(c)
        result=contest()
        commit_world_tick(c)
        assert branch_world_tick(c,contention_commit,'specialist_contention_replay')==tick
        assert contest()==result
        commit_world_tick(c)
        print('PASS actual simultaneous limited resource contention and deterministic actor ordering',result)
        # An urgent need arises during an eight-hour activity, not before it.
        assert branch_world_tick(c,opening_commit,'specialist_interruption')==tick
        c.execute('begin immediate')
        mind=actor_mind(c,actors[0]);mind['needs'].update(hunger=99.5,fatigue=80)
        persist_actor_mind(c,actors[0],mind)
        scheduler.instruct(c,'unsafe-sleep',actors[0],'sleep',16,priority=100)
        scheduler.instruct(c,'peer-sleep',actors[1],'sleep',16,priority=100)
        c.commit()
        for _ in range(2):
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        interrupted=c.execute("""select status,started_tick,finished_tick,due_tick from sched_activities
            where actor=? and kind='sleep'""",(actors[0],)).fetchone()
        assert tuple(interrupted)==('interrupted',tick,tick+1,tick+16),tuple(interrupted)
        assert val(c,"select count(*) from sched_activities where actor=? and kind='meal' and status='completed'",(actors[0],))==1
        assert val(c,"select count(*) from sched_activities where actor=? and kind='sleep' and status='running'",(actors[1],))==1
        assert_database_integrity(c)
        print('PASS urgent hunger interrupts only affected activity while peer continues sleeping')
        commit_world_tick(c)
        # Native personal food is not a commercial stock projection. Both
        # actors have the same feasible personal consumption mechanism.
        assert branch_world_tick(c,opening_commit,'specialist_personal_food')==tick
        c.execute('begin immediate')
        apples={}
        for actor in actors:
            c.execute('delete from sched_accounts where actor=?',(actor,))
            apples[actor]=c.execute("""insert into possessions(holder_actor_id,legal_owner_actor_id,name,item_type,quantity,acquired_day)
                values(?,?,?,'food',1,?)""",(actor,actor,'Apple',day)).lastrowid
            mind=actor_mind(c,actor);mind['needs'].update(hunger=99,fatigue=0)
            persist_actor_mind(c,actor,mind)
        before=digest(c)
        for a,b in (actors,actors[::-1]):
            assert f'eat:{apples[a]}' in scheduler.decide(c,a)['scores']
            assert f'eat:{apples[b]}' not in scheduler.decide(c,a)['scores']
            assert apples[a] in [item['id'] for item in scheduler.native_view(c,a)['possessions']]
            assert apples[b] not in [item['id'] for item in scheduler.native_view(c,a)['possessions']]
        assert digest(c)==before
        scheduler.instruct(c,'eat-an-apple',actors[0],f'eat:{apples[actors[0]]}',8,priority=100)
        # Other actor independently decides to eat, even without an instruction.
        c.commit()
        for _ in range(2):
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        for actor in actors:
            assert val(c,'select quantity from possessions where id=?',(apples[actor],))==0
            assert val(c,'select status from possessions where id=?',(apples[actor],))=='consumed'
            assert val(c,"select count(*) from sched_activities where actor=? and kind=? and status='completed'",
                       (actor,f'eat:{apples[actor]}'))==1
        assert_database_integrity(c)
        print('PASS two equivalent characters eat only their own native possessions autonomously or by instruction')
        commit_world_tick(c)
        assert branch_world_tick(c,opening_commit,'specialist_biology')==tick
        def species_and_groups():
            from rpg_world.population import create_group,group_view,resolve_group_member
            from engine.background_population import current_world_population
            c.execute('begin immediate')
            creatures={};groups={};opening_fatigue={}
            human_total=current_world_population(c)
            # Illustrative explicit parameters only. No group population or
            # individual behaviour is inferred from the species' spelling.
            for model,awake,recovery,duration in [('human',1,1,1),('wolf',2,1,.5),('ogre',.5,.5,1.5)]:
                initial_needs={'hunger':20,'fatigue':80}
                if model=='human':initial_needs.update(social=0,training_drive=0,family_responsibility=0)
                scheduler.define_biology(c,model,awake_scale=awake,sleep_scale=recovery,sleep_duration_scale=duration,
                    capabilities=['sleep','eat'] if model!='human' else ['sleep','eat','family','meal','native'],
                    needs=initial_needs,native_subtypes=[f'qualification_{model}'],initial_needs=initial_needs)
                if model=='human':
                    actor=c.execute("""insert into actors(name,actor_type,subtype,current_location_id,status)
                        values(?,'character',?,?,'active')""",(f'Qualification {model}',f'qualification_{model}',location)).lastrowid
                    c.execute("""insert into simulation_profiles(actor_id,tier,cadence_days,next_review_day)
                        values(?,'ACTIVE',1,?)""",(actor,day+1))
                else:
                    group=create_group(c,f'Qualification {model}',location,model,11,cadence_ticks=4,
                        birth_ppm=100000 if model=='ogre' else 0,death_ppm=0)
                    groups[model]=group
                    from rpg_world.population import verify_group_identities
                    opening_group=group_view(c,group)
                    assert (opening_group['population_estimate'],opening_group['resolved'],opening_group['anonymous'])==(11,0,11)
                    opening_uids=[tuple(r) for r in c.execute('select uid,retired from sched_group_identities where cohort=? order by uid',(group,))]
                    assert opening_uids==[(uid,0) for uid in range(1,12)]
                    assert val(c,'select actor from sched_group_identities where cohort=? and uid=1',(group,)) is None
                    reserved=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=? order by uid',(group,)))
                    assert list(reserved)==list(range(1,12))
                    assert list(reserved.values())==list(range(reserved[1],reserved[1]+11))
                    assert not row(c,"""select 1 from actors a join sched_group_identities g
                        on g.reserved_actor_id=a.id where g.cohort=?""",(group,))
                    if model=='wolf':
                        from engine.decision_runtime import _rng
                        from rpg_world.population import verify_group_actor_reservations
                        opening=digest(c)
                        c.execute('savepoint reservation_replay')
                        def reveal(order):
                            # A normal Caerness insert between reservation
                            # and extraction must not take any reserved key.
                            unrelated=c.execute("""insert into actors(name,actor_type,subtype,current_location_id,status)
                                values('Reservation qualification native','character','qualification_wolf',?,'active')""",(location,)).lastrowid
                            assert unrelated>max(reserved.values()),(unrelated,reserved)
                            results={}
                            for uid in order:
                                actor=resolve_group_member(scheduler,c,group,uid)
                                assert actor==reserved[uid],(uid,actor,reserved)
                                results[uid]=(actor,_rng(c,actor,day).random())
                            verify_group_actor_reservations(c)
                            return unrelated,results
                        expected=reveal((1,11))
                        c.execute('rollback to reservation_replay')
                        assert digest(c)==opening
                        assert reveal((11,1))==expected
                        c.execute('rollback to reservation_replay')
                        c.execute('release reservation_replay')
                        assert digest(c)==opening

                    from rpg_world.population import load_identified_group_execution,extract_identified_execution_member
                    # Calibrate an evolved opening state using the production kernel,
                    # without advancing unrelated characters or the campaign clock.
                    from rpg_world.population import (advance_execution_subsets,
                        transform_identified_execution_subsets,store_identified_group_execution)
                    subsets,frontier=load_identified_group_execution(c,group)
                    evolved=transform_identified_execution_subsets(subsets,
                        lambda count,state:advance_execution_subsets([(count,state)],frontier-2,frontier,
                            scheduler.api.apply_awake_need_drift,scheduler.sleep,awake,recovery))
                    if model=='wolf':
                        # Preserve a non-default subjective history through the
                        # compressed representation and native actor enrolment.
                        fields={'traits':{'rule_obedience':10},'activity_preferences':{'sleep':70},
                            'recent_actions':[{'action_type':'sleep','day':day,'hour':tick%48//2,'duration_hours':1}],
                            'subjective_note':{'source':'firsthand'}}
                        evolved=[(members,dict(state,mind=fields)) for members,state in evolved]
                    store_identified_group_execution(c,group,evolved,frontier)
                    before_state_read=digest(c)
                    opening_subsets,opening_tick=load_identified_group_execution(c,group)
                    selected_state,expected_survivors=extract_identified_execution_member(opening_subsets,1)
                    assert selected_state['needs']!=initial_needs
                    assert digest(c)==before_state_read
                    if model=='wolf':
                        # Failed specialist handoff must undo every native row,
                        # identity link, roster entry and counted-state change.
                        c.execute('savepoint rejected_handoff')
                        broken=runtime.frontier_activity('verify:invalid',tick,4,start_location=location)
                        store_identified_group_execution(c,group,
                            [(members,dict(state,activity=broken)) for members,state in opening_subsets],opening_tick)
                        before_rejected=digest(c)
                        try:resolve_group_member(scheduler,c,group,1)
                        except ValueError as exc:assert 'opening decision' in str(exc),str(exc)
                        else:raise AssertionError('Incomplete opening decision was silently accepted')
                        assert digest(c)==before_rejected
                        c.execute('rollback to rejected_handoff')
                        c.execute('release rejected_handoff')
                        assert digest(c)==before_state_read
                    if model=='wolf':
                        projected=scheduler.select_subset_activity(c,group,selected_state,tick,model,duration,10)
                        autonomous_kind=projected.get('activity',{}).get('kind','idle')
                    instruction=scheduler.instruct_group(c,f'sleep:{model}',group,1,'sleep',48,priority=50)
                    actor=instruction['actor']
                    assert actor==reserved[1]
                    assert actor_mind(c,actor)['needs']==selected_state['needs']
                    if model=='wolf':
                        from rpg_world.characters import new_activity_mind
                        assert actor_mind(c,actor)==new_activity_mind(selected_state['needs'],selected_state['mind'])
                        actual_kind=scheduler.decide(c,actor)['selected']
                        assert actual_kind==autonomous_kind,(actual_kind,autonomous_kind)
                    surviving_subsets,surviving_tick=load_identified_group_execution(c,group)
                    assert surviving_tick==opening_tick
                    assert surviving_subsets==expected_survivors
                    assert scheduler.instruct_group(c,f'sleep:{model}',group,1,'sleep',48,priority=50)==instruction
                    before_resolution_repeat=digest(c)
                    assert resolve_group_member(scheduler,c,group,1)==actor
                    assert digest(c)==before_resolution_repeat
                    # Native social membership can change without changing
                    # the permanent identity or creating another actor.
                    c.execute('savepoint role_change')
                    c.execute("update cohort_memberships set role='former-resolved' where cohort_id=? and actor_id=?",(group,actor))
                    after_role=digest(c)
                    assert resolve_group_member(scheduler,c,group,1)==actor
                    assert digest(c)==after_role
                    c.execute('rollback to role_change')
                    c.execute('release role_change')
                    assert digest(c)==before_resolution_repeat
                    settled_group=group_view(c,group)
                    assert (settled_group['population_estimate'],settled_group['resolved'],settled_group['anonymous'])==(11,1,10)
                    assert [tuple(r) for r in c.execute('select uid,retired from sched_group_identities where cohort=? order by uid',(group,))]==opening_uids
                    assert val(c,'select actor from sched_group_identities where cohort=? and uid=1',(group,))==actor
                    assert tuple(row(c,'select origin,partition_id,uid from sched_native_identities where actor=?',(actor,)))==('cohort',group,1)
                    assert val(c,'select count(*) from sched_roster where actor=?',(actor,))==1
                    verify_group_identities(c,group)

                    assert tuple(row(c,"""select cohort_type,location_id,start_day,population_estimate,
                        shared_context_json,status,is_canon from cohorts where id=?""",(group,)))==(
                            'ecological_population',location,day,11,'{}','active',0)
                    assert [tuple(r) for r in c.execute("""select actor_id,role,joined_day,left_day,membership_status,significance
                        from cohort_memberships where cohort_id=? order by actor_id""",(group,))]==[
                            (actor,'resolved:1',day,None,'member',.5)]
                    before=digest(c)
                    assert scheduler.native_view(c,actor)['self_state']['id']==actor
                    assert scheduler.native_choices(c,actor)['actions']==[]
                    assert digest(c)==before
                    mind=actor_mind(c,actor)
                    assert scheduler.set_group_detail(c,group,1,'aggregate')['actor']==actor
                    view=group_view(c,group)
                    assert (view['anonymous'],view['resolved'],view['identified_aggregate'],view['population_estimate'])==(10,1,1,11)
                    assert scheduler.set_group_detail(c,group,1,'detailed')['actor']==actor
                    assert group_view(c,group)['identified_detailed']==1
                    assert actor_mind(c,actor)==mind
                    if model=='wolf':
                        # Native and counted identities must share mortality eligibility.
                        # Exercise actual pinned lifecycle consequences, then restore the fixture.
                        from rpg_world.population import advance_groups
                        before_death=digest(c)
                        c.execute('savepoint counted_death')
                        mortality=create_group(c,'Counted mortality qualification',location,model,2,cadence_ticks=4,birth_ppm=0,death_ppm=1000000)
                        doomed=resolve_group_member(scheduler,c,mortality,1)
                        # Mortality must include the native actor and the counted identity.
                        assert group_view(c,mortality)['resolved']==1
                        scheduler.refresh_roster(c)
                        c.execute("insert into simulation_profiles(actor_id,tier,cadence_days,next_review_day) values(?,'ACTIVE',1,?)",(doomed,day+1))
                        c.execute('update sched_population_groups set next_tick=? where cohort=?',(tick,mortality))
                        unlinked=digest(c)
                        try:advance_groups(c,tick)
                        except ValueError as exc:assert str(exc)=='Demographic mortality requires native ownership for every victim'
                        else:raise AssertionError('Mortality skipped the native lifecycle')
                        assert digest(c)==unlinked
                        other=resolve_group_member(scheduler,c,mortality,2)
                        advance_groups(c,tick)
                        assert val(c,'select status from actors where id=?',(other,))=='deceased'
                        assert val(c,"select count(*) from life_events where actor_id=? and event_kind='death'",(other,))==1
                        assert val(c,'select status from actors where id=?',(doomed,))=='deceased'
                        assert not row(c,'select 1 from simulation_profiles where actor_id=?',(doomed,))
                        assert val(c,"select count(*) from life_events where actor_id=? and event_kind='death'",(doomed,))==1
                        assert group_view(c,mortality)['population_estimate']==0
                        assert val(c,'select count(*) from sched_group_identities where cohort=? and retired=1',(mortality,))==2
                        assert val(c,"select membership_status from cohort_memberships where cohort_id=? and actor_id=?",(mortality,doomed))=='former'
                        dead_state=digest(c)
                        advance_groups(c,tick)
                        assert digest(c)==dead_state,'Counted mortality was applied twice'
                        c.execute('rollback to counted_death')
                        c.execute('release counted_death')
                        assert digest(c)==before_death
                        c.execute('savepoint mixed_mortality')
                        mixed=create_group(c,'Mixed mortality qualification',location,model,7,cadence_ticks=4,birth_ppm=0,death_ppm=600000)
                        doomed=resolve_group_member(scheduler,c,mixed,2)
                        survivor=resolve_group_member(scheduler,c,mixed,6)
                        scheduler.refresh_roster(c)
                        c.execute('update sched_population_groups set next_tick=? where cohort=?',(tick,mixed))
                        opening=digest(c)
                        c.execute('savepoint replay_mortality')
                        try:advance_groups(c,tick)
                        except ValueError as exc:assert str(exc)=='Demographic mortality requires native ownership for every victim'
                        else:raise AssertionError('Unqualified retained mortality was accepted')
                        assert digest(c)==opening,'Rejected demographic review changed the frontier'
                        for attempt in range(2):
                            victims=[doomed]+[resolve_group_member(scheduler,c,mixed,uid) for uid in (1,3,4)]
                            from rpg_world import population
                            with patch.object(population,'store_identified_group_execution',wraps=population.store_identified_group_execution) as persist:
                                advance_groups(c,tick)
                                assert persist.call_count==0,'Native mortality rewrote surviving execution spans'
                            assert [uid for uid, in c.execute("select uid from sched_group_identities where cohort=? and retired=1 order by uid",(mixed,))]==[1,2,3,4]
                            assert val(c,'select status from actors where id=?',(survivor,))=='active'
                            for victim_actor in victims:
                                assert val(c,'select status from actors where id=?',(victim_actor,))=='deceased'
                                assert val(c,"select count(*) from life_events where actor_id=? and event_kind='death'",(victim_actor,))==1
                            assert (group_view(c,mixed)['population_estimate'],group_view(c,mixed)['anonymous'])==(3,2)
                            remaining,frontier=load_identified_group_execution(c,mixed)
                            assert frontier==tick and sorted(interval for intervals,_ in remaining for interval in intervals)==[(5,5),(7,7)]
                            if attempt==0:
                                closing=digest(c)
                                c.execute('rollback to replay_mortality')
                                assert digest(c)==opening
                            else:assert digest(c)==closing
                        c.execute('release replay_mortality')
                        c.execute('rollback to mixed_mortality')
                        c.execute('release mixed_mortality')
                        assert digest(c)==before_death
                        assert actor==reserved[1],'Mortality fixture changed the selected protagonist handle'
                scheduler.instruct(c,f'sleep:{model}',actor,'sleep',48,priority=50)
                creatures[model]=actor
                # The human is enrolled at the opening frontier, not when its
                # native actor row is inserted. Group openings already have state.
                opening_fatigue[model]=(initial_needs if model=='human' else selected_state['needs'])['fatigue']
            c.commit()
            for offset in range(8):
                c.execute('begin immediate')
                if offset==4:
                    for model in ('wolf','ogre'):
                        actor=creatures[model];before=actor_mind(c,actor)
                        running=tuple(c.execute("select action,started_tick,due_tick from sched_activities where actor=? and status='running'",(actor,)).fetchone())
                        scheduler.set_group_detail(c,groups[model],1,'aggregate')
                        assert actor_mind(c,actor)==before
                        assert tuple(c.execute("select action,started_tick,due_tick from sched_activities where actor=? and status='running'",(actor,)).fetchone())==running
                scheduler.simulate_tick(c);c.commit()
            for model,duration in [('human',16),('wolf',8),('ogre',24)]:
                actor=creatures[model]
                activity=c.execute("select kind,started_tick,due_tick,status from sched_activities where actor=?",(actor,)).fetchone()
                assert tuple(activity)==('sleep',tick,tick+duration,'completed' if duration==8 else 'running'),(model,tuple(activity))
                assert scheduler.accounts(c).get(actor) is None
                assert val(c,'select model from sched_actor_biology where actor=?',(actor,))==model
            # The group openings were deliberately aged before resolution.
            # Compare against the preserved opening fatigue, not the original
            # species defaults: four hours of sleep at each recovery rate.
            for model,recovered in [('human',40),('wolf',40),('ogre',20)]:
                actual=actor_mind(c,creatures[model])['needs']['fatigue']
                expected=max(0,opening_fatigue[model]-recovered)
                assert actual==expected,(model,opening_fatigue[model],actual,expected)
            assert set(actor_mind(c,creatures['wolf'])['needs'])=={'hunger','fatigue'}
            assert set(actor_mind(c,creatures['ogre'])['needs'])=={'hunger','fatigue'}
            assert current_world_population(c)==human_total
            before=digest(c)
            for model,expected in [('wolf',11),('ogre',13)]:
                view=group_view(c,groups[model])
                assert (view['population_estimate'],view['resolved'],view['anonymous'])==(expected,expected,0)
                assert val(c,'select count(*) from sched_group_reviews where cohort=?',(groups[model],))==2
            assert digest(c)==before
            # A native detailed death is debited once, not independently by
            # the cohort's demographic event. Other creatures keep progressing.
            c.execute('begin immediate')
            last_mind=actor_mind(c,creatures['wolf'])
            c.execute("update actors set status='deceased' where id=?",(creatures['wolf'],))
            scheduler.simulate_tick(c);c.commit()
            assert group_view(c,groups['wolf'])['resolved']==10
            assert group_view(c,groups['wolf'])['population_estimate']==10
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
            assert group_view(c,groups['wolf'])['population_estimate']==10
            assert actor_mind(c,creatures['wolf'])==last_mind
            assert_database_integrity(c)
            return creatures,groups,digest(c)
        first=species_and_groups()
        commit_world_tick(c)
        assert branch_world_tick(c,opening_commit,'specialist_biology_replay')==tick
        assert species_and_groups()==first
        commit_world_tick(c)
        print('PASS shared human, animal and monster scheduler, abstract cohort progression, promotion and deterministic replay')
        assert branch_world_tick(c,opening_commit,'specialist_native_travel')==tick
        c.execute('begin immediate')
        traveler,sleeper=actors
        from engine import ecology
        destination=None
        for target, in c.execute("""select case when from_location_id=? then to_location_id else from_location_id end
                from travel_routes where (from_location_id=? or (bidirectional=1 and to_location_id=?))
                and status in ('open','restricted') order by id""",(location,location,location)):
            if ecology.find_route_path(c,location,target,day=day):
                destination=target;break
        assert destination is not None
        plan=ecology.start_travel(c,'actor',traveler,destination)
        scheduler.instruct(c,'simultaneous-sleep',sleeper,'sleep',16,priority=100)
        c.commit()
        for _ in range(16):
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        assert scheduler.clock(c)==tick+16
        assert val(c,'select status from travel_plans where id=?',(plan,))=='active'
        assert val(c,'select count(*) from sched_activities where actor=?',(traveler,))==0
        assert actor_mind(c,traveler)['needs']['hunger']>40
        assert val(c,"select count(*) from sched_activities where actor=? and kind='sleep' and status='completed'",(sleeper,))==1
        assert_database_integrity(c)
        print('PASS native travel occupies one character concurrently with another sleeping on the shared clock')
        commit_world_tick(c)

        assert branch_world_tick(c,opening_commit,'specialist_time_condition')==tick
        c.execute('begin immediate')
        scheduler.instruct(c,'ordinary-idle',actors[0],'idle',kind='prefer',priority=1)
        scheduler.instruct(c,'conditional-sleep',actors[0],'sleep',48,priority=10,
            window=((tick+1)%48,(tick+2)%48))
        c.commit()
        c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        assert val(c,"select count(*) from sched_activities where actor=? and kind='idle' and status='completed'",(actors[0],))==1
        assert val(c,"select consumed_action from sched_instructions where id='conditional-sleep'") is None
        c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        assert val(c,"select count(*) from sched_activities where actor=? and kind='sleep' and status='running'",(actors[0],))==1
        assert val(c,"select consumed_action from sched_instructions where id='conditional-sleep'") is None
        due=val(c,"select due_tick from sched_activities where actor=? and kind='sleep' and status='running'",(actors[0],))
        for _ in range(due-scheduler.clock(c)):
            c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
        receipt=val(c,"select consumed_action from sched_instructions where id='conditional-sleep'")
        assert receipt is not None
        assert val(c,'select status from sched_activities where action=?',(receipt,))=='completed'
        commit_world_tick(c)
        print('PASS time-window instruction activates within the window, earns its receipt only after actual completion')

        assert branch_world_tick(c,opening_commit,'specialist_paid_work')==tick
        from rpg_world.economy import WorkScheduler, native_stock_quantity
        work=WorkScheduler(sources)
        c.execute('begin immediate')
        # Configure explicit native facilities and an existing funded employer.
        # All reclassification and test wages remain in the test setup.
        employer=c.execute("""select e.id from civilian_enterprises e join commercial_stock s on s.enterprise_id=e.id
            where e.location_id=? and s.location_id=? and s.good_id=2 and s.quantity>=8 and e.cash>=8
            and e.status in ('active','strained') and e.id not in (select enterprise from sched_accounts)
            order by e.id limit 1""",(location,location)).fetchone()
        def enterprise(name,owner,kind):
            return c.execute("""insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,
                cash,capital,metadata_json,created_day,updated_day) values(?,?,?,?,0,0,?,?,?)""",
                (name,kind,owner,location,dump({'authority':'TEST_CALIBRATION'}),day,day)).lastrowid
        if employer is None:
            # Opening settlement has no employer with a sufficient local lot.
            # Provision the fixture explicitly; production installation itself
            # can only bind existing native resources.
            employer=enterprise('Qualification funded employer',None,'other')
            c.execute('update civilian_enterprises set cash=16 where id=?',(employer,))
            work.stock(c,employer,2,12)
        else:employer=employer[0]
        escrow=enterprise('Qualification wage escrow',None,'other')
        raw=c.execute("""insert into market_goods(good_key,name,category,base_price,unit)
            values('qualification_raw_grain','Unsorted qualification grain','food',2,'portion')""").lastrowid
        work.stock(c,employer,2,-8);work.stock(c,employer,raw,8)
        recipe=work.craft.create_recipe(c,'qualification_grain_sort','Sort and bag grain',2,output_quantity=2,base_duration_days=.25,
            metadata={'authority':'TEST_CALIBRATION'})
        work.craft.add_recipe_input(c,recipe,raw,group_key='unsorted_grain',units_per_batch=2)
        work.craft.add_recipe_facility_requirement(c,recipe,'grain_sorting_station')
        sites=[]
        for actor in actors:
            account=work.accounts(c)[actor]
            work.stock(c,account['enterprise'],2,-account['food'])
            mind=actor_mind(c,actor);mind['needs'].update(hunger=70,fatigue=0)
            mind['activity_preferences']['work']=100
            persist_actor_mind(c,actor,mind)
            ent=enterprise(f'Qualification processing {actor}',actor,'workshop')
            site=c.execute("""insert into production_sites(enterprise_id,good_id,capacity_per_30,efficiency,
                material_access,skilled_labor,production_mode) values(?,2,120,100,100,50,'tracked')""",(ent,)).lastrowid
            work.craft.bind_recipe_to_site(c,site,recipe);work.craft.assign_site_worker(c,site,actor)
            work.craft.add_facility(c,ent,location,'grain_sorting_station','Qualification grain station')
            sites.append([actor,ent,site])
        c.commit()
        work.install_work(c,{'employer':employer,'escrow':escrow,'raw_good':raw,'recipe':recipe,'location':location,
            'target':int(native_stock_quantity(c,employer,2))+8,'sites':sites})
        for actor in actors:work.instruct(c,f'work-stay:{actor}',actor,ticks=336,kind='stay',location=location)
        c.commit()
        for offset in range(336):
            c.execute('begin immediate');work.simulate_tick(c)
            if (offset+1)%48==0:commit_world_tick(c)
            else:c.commit()
        fulfilled=val(c,"select count(*) from work_jobs where status='fulfilled'")
        assert fulfilled>0,'No autonomous wage delivery'
        assert val(c,"select count(*) from sched_learning where signature='work:paid_shift'")>0
        for actor in actors:
            assert within_location(c,val(c,'select current_location_id from actors where id=?',(actor,)),location)
        assert_database_integrity(c)
        print('PASS seven-day native work and wage qualification',fulfilled)
        commit_world_tick(c)

        # A pre-existing ordinary identity is resolved through the same
        # instruction API. A monthly sample step cannot kill the newly
        # materialized actor independently of native physical state.
        assert branch_world_tick(c,opening_commit,'population_resolution')==tick
        from engine import background_population as population
        profile=c.execute("""select p.* from background_person_profiles p
            left join background_population_identity_links l on l.partition_id=p.partition_id and l.local_uid=p.local_uid
            where p.status='background' and p.open_core=0 and p.birth_day<=? and p.current_location_id is not null and l.actor_id is null
            and l.latent_entity_id is null and (l.status is null or l.status='background')
            order by p.partition_id,p.local_uid limit 1""",(day-18*365,)).fetchone()
        assert profile is not None
        part,uid=profile['partition_id'],profile['local_uid']
        total=population.current_world_population(c)
        initial_population=digest(c)
        def promote_and_step():
            c.execute('begin immediate')
            result=scheduler.instruct_background(c,'background-stay',part,uid,kind='stay',ticks=48)
            actor=result['actor']
            assert scheduler.instruct_background(c,'background-stay',part,uid,kind='stay',ticks=48)==result
            assert val(c,'select birth_day from actor_life_profiles where actor_id=?',(actor,))==profile['birth_day']
            assert val(c,'select demographic_sex from actor_life_profiles where actor_id=?',(actor,))==profile['demographic_sex']
            assert val(c,'select current_location_id from actors where id=?',(actor,))==profile['current_location_id']
            assert population.current_world_population(c)==total
            _,state=population.load_partition(c,part)
            assert uid-1 not in state.active_uids and state.snapshot(uid)['alive']
            # Calibrate due reviews only in the test: a low-significance
            # actor is demoted by the native two-review hysteresis, not deleted.
            from engine.resolution_controller import review_entity
            review=review_entity(c,'actor',actor,day=day)
            assert review['action']=='defer' and review['proposed_level']=='STRUCTURAL',review
            c.execute("update entity_resolution set next_review_day=? where entity_kind='actor' and entity_id=?",(day+1,actor))
            # Explicit test-only due-date calibration: exercise the normal
            # monthly partition handler at the next native midnight.
            c.execute('update background_population_partitions set next_step_day=? where id=?',(day+1,part))
            c.commit()
            for _ in range(32):
                c.execute('begin immediate');scheduler.simulate_tick(c);c.commit()
            assert scheduler.clock(c)==(day+1)*48
            assert val(c,"select resolution_level from entity_resolution where entity_kind='actor' and entity_id=?",(actor,))=='STRUCTURAL'
            _,after=population.load_partition(c,part)
            assert uid-1 not in after.active_uids
            assert after.snapshot(uid)['age_days']==state.snapshot(uid)['age_days']
            assert val(c,'select status from background_population_identity_links where partition_id=? and local_uid=?',(part,uid))=='crystallized'
            assert val(c,'select actor_id from background_person_profiles where partition_id=? and local_uid=?',(part,uid))==actor
            assert_database_integrity(c)
            return actor,digest(c)
        actor,first=promote_and_step()
        commit_world_tick(c)
        assert branch_world_tick(c,opening_commit,'population_resolution_replay')==tick
        assert digest(c)==initial_population
        assert promote_and_step()==(actor,first)
        commit_world_tick(c)
        print('PASS native background identity promotion, native demotion, single mortality owner and deterministic replay',part,uid,actor,first)

        # Every existing living native character accepts both policies,
        # independent of origin, subtype or specialist enrollment. A change
        # of representation alone must not modify any authoritative fact.
        from rpg_world.state import actor_detail
        assert branch_world_tick(c,opening_commit,'all_character_resolution')==tick
        natives=[a for a, in c.execute("select id from actors where actor_type='character' and status not in ('dead','deceased','historical') order by id")]
        assert len(natives)>0
        native_before=[tuple(r) for r in c.execute('select * from actors order by id')]
        profile_before=[tuple(r) for r in c.execute('select * from simulation_profiles order by actor_id')]
        start_minds={a:actor_mind(c,a) for a, in c.execute('select actor from explore_minds order by actor')}
        c.execute('begin immediate')
        for a in natives:
            assert scheduler.set_detail(c,a,'aggregate')['mode']=='aggregate'
            assert scheduler.set_detail(c,a,'detailed')['mode']=='detailed'
            assert scheduler.set_detail(c,a,'aggregate')['mode']=='aggregate'
        assert profile_before==[tuple(r) for r in c.execute('select * from simulation_profiles order by actor_id')]
        assert native_before==[tuple(r) for r in c.execute('select * from actors order by id')]
        assert all(actor_detail(c,a)['mode']=='aggregate' for a in natives)
        assert start_minds=={a:actor_mind(c,a) for a in start_minds}
        c.commit()
        commit_world_tick(c)
        print('PASS bidirectional detail policy for every living native identity',len(natives))

        def canonical_gameplay_hash():
            # Test-only projection normalization. Strip only resolution
            # representation/audit rows; leave all native state and all
            # individual action receipts and minds in the digest.
            c.execute('savepoint canonical_resolution')
            try:
                for a, in c.execute('select actor from sched_actor_detail where need_state is not null order by actor').fetchall():
                    scheduler.set_detail(c,a,'detailed')
                assert val(c,'select count(*) from sched_need_states')==0
                c.execute('delete from sched_detail_events')
                c.execute('delete from sched_actor_detail')
                return digest(c)
            finally:
                c.execute('rollback to canonical_resolution')
                c.execute('release canonical_resolution')

        def run_detail_frontier(variable):
            c.execute('begin immediate')
            for a in actors:
                scheduler.set_detail(c,a,'aggregate' if variable else 'detailed')
                scheduler.instruct(c,f'resolution-sleep:{a}',a,'sleep',ticks=48,priority=100)
            if variable:
                assert actor_detail(c,actors[0])['physiology_members']==2
                assert actor_detail(c,actors[0])['need_state']==actor_detail(c,actors[1])['need_state']
            c.commit()
            for offset in range(40):
                c.execute('begin immediate')
                if variable and offset in (4,8):
                    a=actors[0];before=actor_mind(c,a)
                    activity=tuple(c.execute("select action,started_tick,due_tick from sched_activities where actor=? and status='running'",(a,)).fetchone())
                    scheduler.set_detail(c,a,'detailed' if offset==4 else 'aggregate')
                    assert actor_mind(c,a)==before
                    assert tuple(c.execute("select action,started_tick,due_tick from sched_activities where actor=? and status='running'",(a,)).fetchone())==activity
                    assert scheduler.clock(c)==tick+offset
                scheduler.simulate_tick(c)
                c.commit()
            assert scheduler.clock(c)==tick+40
            assert_database_integrity(c)
            before=digest(c)
            logical=canonical_gameplay_hash()
            assert digest(c)==before
            return before,logical

        assert branch_world_tick(c,opening_commit,'detail_variable')==tick
        first=run_detail_frontier(True)
        commit_world_tick(c)
        assert branch_world_tick(c,opening_commit,'detail_variable_replay')==tick
        assert run_detail_frontier(True)==first
        commit_world_tick(c)
        assert branch_world_tick(c,opening_commit,'detail_individual_reference')==tick
        reference=run_detail_frontier(False)
        assert reference[1]==first[1],(reference,first)
        commit_world_tick(c)
        print('PASS exact aggregate/detailed physiology, mid-activity transitions, cross-day gameplay equivalence and DoltLite replay',first)

        assert branch_world_tick(c,opening_commit,'background_youth_resolution')==tick
        c.execute('begin immediate')
        youth=c.execute("""select p.* from background_person_profiles p
            left join background_population_identity_links l on l.partition_id=p.partition_id and l.local_uid=p.local_uid
            where p.status='background' and p.birth_day<=? and p.birth_day>? and l.actor_id is null
            and l.latent_entity_id is null and (l.status is null or l.status='background')
            order by p.partition_id,p.local_uid limit 1""",(day-14*365,day-18*365)).fetchone()
        assert youth is not None
        a=scheduler.set_background_detail(c,youth['partition_id'],youth['local_uid'],'detailed')['actor']
        assert val(c,'select birth_day from actor_life_profiles where actor_id=?',(a,))==youth['birth_day']
        assert val(c,'select life_stage from actor_life_profiles where actor_id=?',(a,))=='youth'
        assert scheduler.set_background_detail(c,youth['partition_id'],youth['local_uid'],'aggregate')['actor']==a
        assert scheduler.set_background_detail(c,youth['partition_id'],youth['local_uid'],'detailed')['actor']==a
        c.commit()
        assert_database_integrity(c)
        commit_world_tick(c)
        print('PASS native youth resolution and reversible identity continuity',a)









if __name__=='__main__':
    qualify(*sys.argv[1:])
