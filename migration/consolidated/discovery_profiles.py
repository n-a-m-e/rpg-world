"""Historical story, discovery and experimentation profiles; trusted fixtures only."""
import argparse
from contextlib import closing
import dataclasses
import json
import os
from pathlib import Path
import random
import subprocess
import sqlite3
import sys
from types import SimpleNamespace as N

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import (backup,verify_checkpoint,persist_checkpoint_payload,
                             record_integration_receipt,digest,sha,dump)
from rpg_world.characters import (restore_memory,record_expedition_injury,health_consequences,
                                  health_capacity,health_adjusted_preferences,score_named_actions,historical_health_scores)
from rpg_world.environment import navigation_mask
from rpg_world.economy import advance_material_aging,material_aging_checkpoint,persist_material_aging
from rpg_world.upstream import run_worker,item_entitlement,load_discovery_graph
from rpg_world.characters import (experiment_action_scores as experiment_scores,loom_state,roll_in_state,loom_check_spec,
    observe_result,native_social_request,apply_native_decision,start_native_care,health_social_tradeoff)
from rpg_world.story import (resolve_dream_projection,knowledge_gated_encounters as encounters,match_discovery,observed_discovery_claim,
    register_ritual,register_ritual_obligation,ritual_consequences)
from rpg_world.information import infer_known_facts,observe_testimony,carry_rumor
from rpg_world.runtime import perceived_state
from rpg_world.economy import (register_craft_order,production_totals,native_offer_trade,register_aging_assets,native_asset_quality_search)
from rpg_world.world import file_entitlement_case
from rpg_world.state import database_integrity_report,advance_to_native_day


def dream(World,theme,strength,day,*,explicit_previous=False):
    w=World(seed=1947,population=2);t=w.agents[0]
    t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.
    return resolve_dream_projection(w,t.id,theme,strength,day,explicit_previous=explicit_previous)


def experiment_check(evaluate_action,make_context,actor='a',seed=5):
    # Exact historical equation (not the capacity check's 1d20+0).
    return roll_in_state(loom_state([actor]),actor,0,10,seed,evaluate_action,make_context,unmodified_equation=True)


def experiment_outcome(n,Valence,success,signature='experiment',outcome='result'):
    return observe_result(n,signature,outcome,Valence.POSITIVE if success else Valence.NEGATIVE,event_type='tool').predicted_value


def fire_evidence(c,belief,actor,key,eid):
    return observed_discovery_claim(c,belief,actor,key,eid,'Flint and wood can produce fire','Successful experiment')


def integrity(c,r=None,*,fk_key='foreign_keys'):
    result=database_integrity_report(c,fk_key=fk_key)
    if r is not None:r.update(result)


def fire(c,name,strength,positive,materials,g,api,n):
    response=dream(api.World,'mastering fire',strength,1)
    for _ in range(20):v=experiment_outcome(n,api.Valence,positive)
    scores=[s for _,s in experiment_scores(api.score_self_directed_action,1,39,100*v,response.noticed)]
    choice=max(scores,key=lambda x:x['score'])['action']
    discovery=match_discovery(g,materials,[],enabled=choice=='experiment')
    r=dict(name=name,noticed=response.noticed,interpretation=response.interpretation,memory=v,scores=scores,choice=choice,discovery=discovery)
    day=api.simulation.current_day(c);actor=99
    def event(kind,detail):
        return api.simulation.log_event(c,api.simulation.SimEvent(day,kind,kind,json.dumps(detail),source_actor_id=actor,visibility='private'))
    if response.noticed:event('external_dream',{'theme':'mastering fire','interpretation':response.interpretation})
    knowledge=[]
    if discovery:
        out=experiment_check(api.evaluate_action,api.make_context)
        r['loom']={k:out[k] for k in ['degree','roll','natural']}
        success=out['degree']=='success'
        if success:
            eid=event('external_discovery',{'discovery':discovery,'roll':out['roll']})
            r['belief']=dataclasses.asdict(fire_evidence(c,api.belief,actor,'experiment:fire',eid))
            knowledge=[discovery]
        r['grounded']=api.is_narration_grounded(f'You roll {out["roll"]}.',[out['roll']])
        r['fabricated_rejected']=not api.is_narration_grounded('You roll 99.',[out['roll']])
    else:success=False
    if choice=='experiment':r['updated_memory']=experiment_outcome(n,api.Valence,success)
    r['encounters']=encounters(api.check_encounters,'workshop',knowledge,[('fire_lesson','fire')])
    if r['encounters']:event('external_encounter',r['encounters'])
    integrity(c,r)
    return r


def checkpoint(c,strength,path,g,api):
    d,s,blob=verify_checkpoint(c,api.simulation.current_day(c))
    _,_,_,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone()
    n=restore_memory(api.NAc,(blob,h),path/'input.json')
    response=dream(api.World,'mastering fire',strength,d,explicit_previous=True)
    scores={key:score['score'] for key,score in experiment_scores(api.score_self_directed_action,d,60,50,response.noticed)}
    choice=max(scores,key=scores.get)
    discovery=match_discovery(g,['flint','wood'],[],enabled=choice=='experiment')
    result=dict(day=d,actor=142,strength=strength,noticed=response.noticed,interpretation=response.interpretation,scores=scores,choice=choice,discovery=discovery)
    if discovery:
        v=experiment_check(api.evaluate_action,api.make_context,'142',5)
        result['roll']=v['roll'];result['success']=v['degree']=='success'
        if result['success']:
            eid=api.simulation.log_event(c,api.simulation.SimEvent(d,'external_discovery','Fire experiment',json.dumps(result),source_actor_id=142,visibility='private'))
            result['belief']=fire_evidence(c,api.belief,142,'experiment:fire:142',eid).as_dict()
            result['expectation']=experiment_outcome(n,api.Valence,True,'experiment:fire','success')
    file=path/f'{strength}.json';n.save(str(file),overwrite=True);blob=file.read_bytes()
    s['discovery']=result
    record_integration_receipt(c,'discovery:301',d,'discovery')
    persist_checkpoint_payload(c,s,memory=blob,checkpoint_id=1)
    integrity(c)
    return result,s


def reload_checkpoint(c,result,s,path,api):
    d,stored,blob=verify_checkpoint(c,api.simulation.current_day(c))
    assert d==result['day'] and stored==s
    h=c.execute('select sha256 from integration_checkpoint').fetchone()[0]
    m=restore_memory(api.NAc,(blob,h),path/'reload.json')
    integrity(c)
    if result.get('success'):
        assert abs(m.get_links_for_event('experiment:fire')[0].predicted_value-result['expectation'])<1e-9


def story(c,branch,physical,biology,access,nav,ct,graph_factory,api,n):
    """Historical story stack: authored clue and proxy evidence policies retained."""
    r={};day=api.simulation.current_day(c)
    def event(kind,data,actor=99):
        return api.simulation.log_event(c,api.simulation.SimEvent(day,kind,kind,json.dumps(data,default=str),source_actor_id=actor,visibility='private'))
    def grant(key,actor,summary,reliability=1):
        cid=api.belief.ensure_claim(c,'story:'+key,summary)
        observe_testimony(c,api.belief,cid,actor,evidence_kind='observation',summary=summary,reliability=reliability)
        return cid
    pid=api.opportunity.create_proposal(c,140,'commission','trade','Investigate missing food shipment',target_actor_id=99,metadata={'external_contract':ct.id,'quantity':ct.qty,'reward':ct.reward})
    r['proposal']=pid
    rumor=api.Rumor('Someone might have taken the food','140',(0,0),confidence_level=.9,rumor_id='fixture')
    rumor=carry_rumor(rumor,140,99,4,mutation_chance=1)
    r['rumor']=[rumor.content,rumor.confidence_level];grant('rumor',99,rumor.content,rumor.confidence_level)
    report=physical['reports'][0];grant('identity',99,'Witness alleges actor 140 was present',report['identity_confidence'])
    mind={};api.note_perception(mind,'140','Witness','tavern','Tavern','neutral','seen',0,day)
    r['stale']=api.stale_belief(mind,[('140','Witness')],lambda _: 'vault')
    r['surprise']=api.note_perception(mind,'140','Witness','vault','Vault','neutral','seen',1,day) if branch=='clue' else None
    layout=json.loads(c.execute('select notes from locations where id=?',(access['location'],)).fetchone()[0])
    # Preserve the original geometry-only mask, NOT an actor-specific permissions check.
    cost=navigation_mask(layout,());start=(layout['entry_x'],layout['entry_y'])
    goal=next(tuple(x['goal']) for x in nav['rows'] if x['actor']==99 and x['kind']=='storage')
    path=api._astar(cost,start,goal);r['path_steps']=len(path);assert path
    d=api.generate_dungeon_instance('food-vault',api.DungeonTheme.EMBER_VAULT,api.DungeonDifficulty.NORMAL,42,day,['99'])
    r['dungeon_rooms']=len(d.rooms);event('dungeon_generated',{'rooms':[dataclasses.asdict(x) for x in d.rooms]})
    facts={'report':'Witness allegation exists','ledger':'Ledger records diversion','diversion':'Shipment was diverted'}
    known={'report'}
    if branch=='clue' and path:known.add('ledger');grant('ledger',99,'Ledger records diversion')
    inferred=infer_known_facts(api,facts,{'infer':({'report','ledger'},'diversion')},known,1,source='scenario')
    r['inferred']=[x.fact_id for x in inferred]
    for x in inferred:grant(x.fact_id,99,'Shipment was diverted');event('inference',x.model_dump(mode='json'))
    group=N(members=['99','140','142'],rules={'decision_rule':'majority'},roles={})
    soc=N(agents={i:N(alive=True) for i in group.members})
    votes={'99':'yes' if inferred else 'no','140':'yes','142':'no'}
    r['vote']=api.tally(soc,group,N(votes=votes))
    if r['vote']=='adopted':api.opportunity.present_proposal(c,pid)
    event('council_vote',{'votes':votes,'result':r['vote']})
    response=dream(api.World,'mastering fire',1.,1);r['dream']=response.noticed
    if response.noticed:
        register_ritual_obligation(c,api.religion,99,day,'hearth_rites','Remember ancestors')
    def learn():
        return n.observe('action','investigate:140','result','clue',api.Valence.POSITIVE if inferred else api.Valence.NEGATIVE,1.).predicted_value
    v=learn();r['memory']=v
    for _ in range(19):v=learn()
    r['trained_memory']=v;r['trust_before']=api.relationships.relationship_view(c,99,140)['trust']
    api.relationships.adjust_relationship(c,99,140,day,trust_delta=(v-.5)*10)
    r['trust_after']=api.relationships.relationship_view(c,99,140)['trust']
    r['biology']=biology
    if any(x['phase']=='SYMPTOMATIC' for x in biology):
        r['condition']=api.health.add_condition(c,142,'illness','Fictional fever',severity=30,capacity_impact=20,recovery_rate_per_30=20)
    scores=[s for _,s in experiment_scores(api.score_self_directed_action,day,39,100*v)]
    r['choice']=max(scores,key=lambda x:x['score'])['action']
    g=graph_factory()
    r['discovery']=match_discovery(g,['flint','wood'],[],enabled=r['choice']=='experiment' and response.noticed)
    if r['discovery']:grant('fire',99,'Flint and wood produce fire')
    known=r['inferred']+([r['discovery']] if r['discovery'] else [])
    r['encounters']=encounters(api.check_encounters,'vault',known,[('recovery','diversion'),('fire_lesson','fire')])
    event('story_encounters',r['encounters']);api.simulation.advance_connection(c,7)
    r['day']=api.simulation.current_day(c)
    r['proposal_status']=c.execute('select status from opportunity_proposals where id=?',(pid,)).fetchone()[0]
    integrity(c,r,fk_key='fk')
    return r


def craft_order(c,api,day,enterprise,good,key,name,inputs,quantity,*,output_quantity=None):
    """Historical production setup, leaving reservations and settlement to Caerness."""
    return register_craft_order(c,api.craft,api.civilian,day,enterprise,good,key,name,inputs,quantity,output_quantity=output_quantity)


def choose_experiment(score,day,hunger,value,action='experiment'):
    scores=[s for _,s in experiment_scores(score,day,hunger,100*value,action_name=action)]
    return max(scores,key=lambda x:x['score'])['action']


def charcoal(c,name,wood,seed,g,api,n):
    v=n.get_links_for_event('experiment')[0].predicted_value
    response=dream(api.World,'charcoal craft',1.,1)
    choice=choose_experiment(api.score_self_directed_action,1,39,v)
    r=dict(name=name,dream=response.noticed,choice=choice,memory_before=v)
    day=api.simulation.current_day(c);loc=15
    ent=api.civilian.create_enterprise(c,'Test charcoal workshop','merchant_house',location_id=loc,cash=100,owner_actor_id=99)
    good=c.execute("insert into market_goods(good_key,name,category,base_price,unit) values('test-charcoal','Test charcoal','material',2,'unit')").lastrowid
    if wood:api.agriculture._stock_upsert(c,ent,loc,4,wood,day)
    disc=match_discovery(g,['wood'] if wood else [],['fire']);r['discovery']=disc
    roll=experiment_check(api.evaluate_action,api.make_context,'a',seed);r['roll']=roll['roll']
    success=bool(disc=='charcoal' and roll['degree']=='success' and choice=='experiment' and response.noticed)
    if success:
        oid=craft_order(c,api,day,ent,good,'test-charcoal','Charcoal',[(4,'wood',2)],3)
        due=c.execute('select next_review_day from craft_production_orders where id=?',(oid,)).fetchone()[0]
        api.simulation.advance_connection(c,due-day)
        r['order']=dict(c.execute('select status,completed_day from craft_production_orders where id=?',(oid,)).fetchone())
        r.update(production_totals(c,oid))
    r['day']=api.simulation.current_day(c);integrity(c,r)
    r['encounters']=encounters(api.check_encounters,'workshop',['charcoal'] if success else [],[('charcoal_lesson','charcoal')])
    return r,success


def decision_sweep(n,score):
    v=n.get_links_for_event('experiment')[0].predicted_value
    scores=[[h,choose_experiment(score,4,h,v)] for h in range(20,61)]
    return dict(memory=v,first_accept=next((h for h,a in scores if a=='experiment'),None),scores=scores)


def charcoal_trade(c,api):
    ent=c.execute("select id,location_id,cash from civilian_enterprises where name='Test charcoal workshop'").fetchone()
    stock=c.execute("select s.id,s.quantity,s.good_id from commercial_stock s join market_goods g on g.id=s.good_id where s.enterprise_id=? and g.good_key='test-charcoal'",(ent[0],)).fetchone()
    buyer=api.civilian.create_enterprise(c,'Test charcoal buyer','merchant_house',location_id=ent[1],cash=100)
    contract=native_offer_trade(c,api.merchant,ent[0],buyer,stock[0],2,8,require_fulfilled=False)
    r=dict(initial_stock=stock[1],status=c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0],
           cash_before=ent[2]+100,cash_after=c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(ent[0],buyer)).fetchone()[0],
           stocks=[list(x) for x in c.execute('select enterprise_id,quantity from commercial_stock where good_id=?',(stock[2],))])
    integrity(c);r['integrity']='ok'
    return r


def health_chain(c,name,seed,strength,api,n):
    response=dream(api.World,'dangerous expedition',strength,1)
    def choose():
        v=n.get_links_for_event('experiment')[0].predicted_value
        return choose_experiment(api.score_self_directed_action,1,39,v,'expedition')
    r=dict(name=name,noticed=response.noticed,choice=choose(),before=n.get_links_for_event('experiment')[0].predicted_value)
    day=api.simulation.current_day(c);r['start_day']=day
    if response.noticed and r['choice']=='expedition':
        roll=experiment_check(api.evaluate_action,api.make_context,'a',seed);r['roll']=roll['roll'];success=roll['degree']=='success'
        if not success:record_expedition_injury(c,api.health,api.psych,99)
        r['after']=experiment_outcome(n,api.Valence,success)
    r['next_choice']=choose();r['timeline']=[]
    for target in (0,14,30,60):
        if target:api.simulation.advance_connection(c,day+target-api.simulation.current_day(c))
        r['timeline'].append(dict(day=api.simulation.current_day(c),**health_consequences(c,99)))
    integrity(c,r)
    return r


def religion_chain(c,name,strength,fulfill,api):
    response=dream(api.World,'household remembrance',strength,1)
    day=api.simulation.current_day(c);r=dict(name=name,noticed=response.noticed);oid=obs=None
    if response.noticed:
        oid,obs=register_ritual(c,api.religion,99,15,day,'hearth_rites','Remember ancestors',observance_label='Household remembrance')
    api.simulation.advance_connection(c,5)
    if fulfill and oid:api.religion.fulfill_obligation(c,oid)
    api.simulation.advance_connection(c,25)
    r.update(ritual_consequences(c,99,oid,obs))
    integrity(c,r);return r


def health_adaptation(c,branch,api):
    day=api.simulation.current_day(c);assert day==158
    if branch=='injured':
        api.health.add_condition(c,645,'injury','Expedition shoulder injury',severity=80,capacity_impact=80,pain_impact=40,recovery_rate_per_30=30,next_review_days=14)
    api.health.refresh_health_profile(c,645);timeline=[]
    for elapsed in (0,14,30,60):
        delta=day+elapsed-api.simulation.current_day(c)
        if delta:api.simulation.advance_connection(c,delta)
        h,bonus=health_capacity(api.health,c,645);cap=h['functional_capacity']
        # Reuse the original state/check objects across all 200 seeded samples.
        state=loom_state(['645']);check=loom_check_spec(bonus,15)
        wins=sum(api.evaluate_action(state,check,api.make_context(state,'645',seed))['degree']=='success' for seed in range(200))
        scores=health_social_tradeoff(api.score_self_directed_action,day+elapsed,cap,.57,preference=57)
        timeline.append(dict(day=day+elapsed,health=h,bonus=bonus,wins=wins,scores=scores,choice=max(scores,key=scores.get)))
    r=dict(timeline=timeline);integrity(c,r,fk_key='fk');return r


def smelting(c,spec,api):
    day=api.simulation.current_day(c);loc=15
    ent=api.civilian.create_enterprise(c,'Experimental smelter','merchant_house',location_id=loc,cash=100,owner_actor_id=99)
    def good(key):
        return c.execute('insert into market_goods(good_key,name,category,base_price,unit) values(?,?,?,?,?)',(key,key,'material',2,'kg')).lastrowid
    ore,fuel,iron=[good('lab-'+k) for k in ('hematite','charcoal','iron')]
    api.agriculture._stock_upsert(c,ent,loc,ore,5,day)
    if spec['name']!='missing_fuel':api.agriculture._stock_upsert(c,ent,loc,fuel,spec['fuel'],day)
    oid=craft_order(c,api,day,ent,iron,'lab-smelt','Smelt hematite',[(ore,'ore',5),(fuel,'fuel',spec['fuel'])],spec['iron'],output_quantity=spec['iron'])
    api.simulation.advance_connection(c,3)
    r=dict(spec,order=dict(c.execute('select status,blocked_reason from craft_production_orders where id=?',(oid,)).fetchone()),**production_totals(c,oid))
    integrity(c,r,fk_key='fk');return r


def load_api(profile):
    from engine import db,simulation
    if profile in ('story','fire','checkpoint'):
        from engine import belief
    if profile not in ('charcoal-followup','health-adaptation','smelting'):
        from playing_god.core.world import World
    if profile in ('story','fire','checkpoint','charcoal'):
        from genesis.world.discovery import DiscoveryGraph
        from genesis.world.properties import PropertyBook
    if profile not in ('religion','smelting'):
        from maxim.decisions.nac import NAc
        from aevum.character.decision import score_self_directed_action
    if profile in ('checkpoint','health-adaptation'):
        from maxim.decisions.nac import Valence
    elif profile not in ('religion','smelting','charcoal-followup'):
        from maxim.decisions.causal_link import Valence
    if profile in ('story','fire','charcoal'):
        from rpg_engine.trigger_engine import check_encounters
    if profile in ('fire','checkpoint','charcoal','health','health-adaptation'):
        from loom_engine.ruleset_ast import evaluate_action,make_context
    if profile in ('charcoal','smelting'):
        from engine import craft,civilian,agriculture
    if profile=='charcoal-followup':
        from engine import merchant,civilian
    if profile in ('health','health-adaptation'):
        from engine import health
    if profile=='health':
        from engine import psych
    if profile=='religion':
        from engine import religion
    if profile=='fire':
        from loom_engine.narration_contract import is_narration_grounded
    if profile=='story':
        from engine import opportunity,religion,relationships,health
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
        from onesim.tom import note_perception,stale_belief
        from rumor_engine import Rumor
        from ethosutra.institutions.grammar import tally
        from questless import Simulation
        from everfeld.dungeons import generate_dungeon_instance,DungeonTheme,DungeonDifficulty
        from brileta.util.pathfinding import _astar
    return N(**locals())


def load_graph(api,cfg):
    return load_discovery_graph(api.DiscoveryGraph,api.PropertyBook,cfg)


def worker(path,source):
    return json.loads(subprocess.check_output([sys.executable,str(path.resolve())],env={**os.environ,'PYTHONPATH':str(source.resolve())}))


ASSET_FIXTURES=(('plain iron','alloy_Fe98C2','humid_air',1),
                ('oiled iron','alloy_Fe98C2','humid_air',2),
                ('coastal iron','alloy_Fe98C2','salt_water',1),
                ('bronze','alloy_Cu70Sn30','humid_air',1),
                ('oak','wood_oak','wet_soil',1))
AGE_YEARS=(1,2,5)
YEAR_SECONDS=365*86400


def provenance_case(c,branch,claim,law,civilian,simulation):
    """A provisional entitlement assessment drives a native civil test case, not a theft finding."""
    assert isinstance(claim['latent_claim_violation'],bool)
    a=civilian.create_enterprise(c,'Claimant fixture','merchant_house',location_id=15,cash=100,owner_actor_id=99)
    b=civilian.create_enterprise(c,'Respondent fixture','merchant_house',location_id=15,cash=100,owner_actor_id=140)
    j=law.create_jurisdiction(c,'test-provenance','Test jurisdiction','local',location_id=15,priority=100)
    law.add_rule(c,j,'test-property','Property claim','property',evidence_threshold=50,default_remedy='restitution')
    law.create_office(c,'test-office','Test office',j,location_id=15,capacity=100,integrity=70,corruption_pressure=0)
    case=file_entitlement_case(c,law,claim,location=15,claimant=a,respondent=b,amount=20,claim_text='Disputed item fixture')
    start=simulation.current_day(c)
    advance_to_native_day(simulation,c,start+40)
    record=c.execute('select * from law_cases where id=?',(case,)).fetchone()
    judgment=c.execute('select * from law_judgments where case_id=?',(case,)).fetchone()
    assert record is not None and judgment is not None,'Native case or judgment missing'
    result=dict(branch=branch,claim=claim,case=dict(record),judgment=dict(judgment),
                cash=[c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0] for i in (a,b)])
    integrity(c,result,fk_key='fk')
    return result


def aging_input():
    return dict(spawn=[dict(id=i,material=material,owner=owner,time=0,exposure=exposure)
                      for i,(_,material,exposure,owner) in enumerate(ASSET_FIXTURES,1)],
                practices=[dict(owner=2,practice='oiling')],instances=[])


def aging_register(c,opportunity,result):
    specs=[dict(id=i,name=name,kind='test_equipment',options=dict(owner_actor_id=99,location_id=15,
        quality=100,public_visibility=100,offered_for_sale=True)) for i,(name,_,_,_) in enumerate(ASSET_FIXTURES,1)]
    return register_aging_assets(c,opportunity,result['spawned'],specs)


def aging_search(c,opportunity,year,mapping):
    quality,eligible=native_asset_quality_search(c,opportunity,140,'test_equipment',mapping,minimum_quality=80)
    assert len(quality)==5
    return dict(year=year,quality=quality,eligible=eligible)


def aging_branch(branch,db,opportunity,simulation,worker):
    args=aging_input()
    timepoints=[year*YEAR_SECONDS for year in AGE_YEARS]
    continuous=worker('material_aging_sequence',dict(args,times=timepoints)) if branch=='continuous' else None
    if continuous is not None:assert len(continuous)==len(AGE_YEARS)
    rows=[];checkpoints=[];day=None
    for i,(year,elapsed) in enumerate(zip(AGE_YEARS,timepoints)):
        # Reconnect to the same branch DB; restored worker only receives durable SQL state.
        with closing(db.connect()) as c,c:
            c.execute('pragma foreign_keys=on');c.execute('begin immediate')
            current=simulation.current_day(c)
            if day is None:day=current
            assert current==day
            state,prior_time,mapping=material_aging_checkpoint(c)
            if i==0:
                assert not state and prior_time is None and not mapping
                result=continuous[0] if continuous is not None else worker('material_aging',dict(args,time=elapsed))
                mapping=aging_register(c,opportunity,result)
                persist_material_aging(c,result,elapsed,mapping)
            elif continuous is not None:
                result=continuous[i]
                assert not result['spawned']
                persist_material_aging(c,result,elapsed)
            else:
                advance_material_aging(c,worker,elapsed)
            state,stored_time,mapping=material_aging_checkpoint(c)
            assert stored_time==elapsed
            row=aging_search(c,opportunity,year,mapping)
            assert simulation.current_day(c)==day
            integrity(c)
            rows.append(row);checkpoints.append(sha(dump(state)))
    # Verify even the final checkpoint can be restored, without another ageing tick.
    with closing(db.connect()) as c,c:
        c.execute('begin immediate');state,elapsed,mapping=material_aging_checkpoint(c)
        restored=worker('material_aging',dict(state=state,instances=list(mapping.values()),inspect=True))
        quality={str(v):c.execute('select quality from strategic_assets where id=?',(a,)).fetchone()[0]
                 for a,v in mapping.items()}
        assert restored['quality']==quality and elapsed==timepoints[-1]
        assert simulation.current_day(c)==day
        result=dict(rows=rows);integrity(c,result,fk_key='fk')
        return result,checkpoints,digest(c)


def run_asset_experiments(args,p):
    from engine import db,simulation
    root=args.source_root.resolve(strict=True) if args.source_root else None
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        if args.profile=='provenance':
            from engine import law,civilian
            if args.physical_worker:
                def assess(owner,context):
                    return json.loads(subprocess.check_output([sys.executable,str(args.physical_worker.resolve(strict=True)),
                        json.dumps([owner,context])],env={**os.environ,'PYTHONPATH':str(args.physical_source.resolve(strict=True))}))
            else:
                def assess(owner,context):return item_entitlement(root,owner,context,140)
            out=[]
            for branch,owner,context in [('private',99,'actor_drop'),('salvage',None,'scene_salvage'),('own',140,'actor_drop')]:
                f=p/(branch+'.db');backup(args.database,f)
                os.environ['CAERNESS_DB_PATH']=str(f.resolve())
                claim=assess(owner,context)
                with closing(db.connect()) as c,c:
                    c.row_factory=sqlite3.Row
                    c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                    result=provenance_case(c,branch,claim,law,civilian,simulation)
                with closing(db.connect()) as c:
                    integrity(c)
                    assert c.execute('select 1 from law_judgments where case_id=?',(result['case']['id'],)).fetchone()
                out.append(result)
        else:
            from engine import opportunity
            def invoke(mode,value):return run_worker(root,mode,value)
            out={};hashes={};db_hashes={}
            for branch in ('continuous','restored'):
                folder=p/branch;folder.mkdir();f=folder/'world.db';backup(args.database,f)
                os.environ['CAERNESS_DB_PATH']=str(f.resolve())
                out[branch],hashes[branch],db_hashes[branch]=aging_branch(branch,db,opportunity,simulation,invoke)
            out['equal']=out['continuous']==out['restored']
            out['state_equal']=hashes['continuous']==hashes['restored']
            out['database_equal']=db_hashes['continuous']==db_hashes['restored']
            assert out['equal'] and out['state_equal'] and out['database_equal'], 'Continuous and restored branches differ'
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))


HEALTH_PROFILES=('native-health-decision','native-care','health-replan')


def native_health_decision(c,branch,api,n,packet_dir):
    value=n.get_links_for_event('experiment')[0].predicted_value
    api.mg.set_model_config(c,packet_dir=str(packet_dir))
    rid,opts,h=native_social_request(c,api.mg,api.health,99);day=api.simulation.current_day(c)
    # Historical experiment memory was reported, not used as a decision preference.
    scored,choice=historical_health_scores(api.score_self_directed_action,
        lambda:{'day':api.simulation.current_day(c),'hour':10},opts,h)
    applied=apply_native_decision(c,api.mg,rid,choice['key'],'Aevum score with native utility tie break')
    assert api.simulation.current_day(c)==day
    result=dict(branch=branch,health=h,memory=value,options=opts,scores=scored,choice=choice,result=applied)
    integrity(c,result)
    return result


def native_care(c,branch,health,simulation):
    assert branch in ('control','rest','clinic')
    day=simulation.current_day(c)
    found=c.execute("select id from health_conditions where actor_id=99 and label='Expedition injury'").fetchone()
    assert found is not None,'Historical expedition injury missing'
    cid=found[0]
    r=dict(branch=branch,start=health.build_health_packet(c,99),timeline=[])
    start_native_care(c,health,99,cid,kind=branch,day=day,
        rest_options=dict(quality=80,adherence=80,end_day=day+30),
        clinic=('test:clinic','Test clinic',dict(quality=80,capacity_per_day=2,metadata={'aggregate_provider_domains':{'medicine':80}})))
    for offset in (14,30,60):
        advance_to_native_day(simulation,c,day+offset)
        r['timeline'].append(dict(offset=offset,health=health.build_health_packet(c,99),
            requests=[dict(x) for x in c.execute('select status,treated_day,delay_days from health_care_requests where actor_id=99')],
            interactions=[dict(x) for x in c.execute('select id,status,interaction_type,resolution_summary from interactions where proposer_actor_id=99 order by id desc limit 3')]))
    integrity(c,r)
    return r


def health_replan(c,branch,api,n):
    day=api.simulation.current_day(c)
    cap=api.health.build_health_packet(c,645)['functional_capacity']
    value=n.get_links_for_event('cooperate:140')[0].predicted_value
    scores=health_social_tradeoff(api.score_self_directed_action,day,cap,value)
    rows=[]
    for stock in (0,20):
        person=api.new_person('645')
        person['condition'].update(nourishment=35,rest=100,health=round(cap))
        vals={'cash':16,'food':0,'raw':0,'position':'home','shop_stock':stock,'household_food':0,'social_partners':[],
              'worker':False,'route:shop':{'from':'home','to':'bakery','metres':1000,'open':True}}
        view=perceived_state(api.PerceivedState,645,0,person,vals,[api.goal('645','nourishment','pressure',30,70)],
            source='fixture',budget=3,commitment={'due':32,'fulfilled':True})
        plan=api.BoundedPlanner().choose(view)
        r=dict(branch=branch,day=day,capacity=cap,memory=value,scores=scores,
               choice=max(scores,key=scores.get),stock=stock,plan=plan)
        integrity(c);r['integrity']='ok';rows.append(r)
    assert api.simulation.current_day(c)==day
    return rows


def run_health_experiments(args,p):
    from engine import db,simulation,health
    api=N(simulation=simulation,health=health)
    if args.profile!='native-care':
        from maxim.decisions.nac import NAc
        from aevum.character.decision import score_self_directed_action
        api.score_self_directed_action=score_self_directed_action
    if args.profile=='native-health-decision':
        from engine import model_gateway
        api.mg=model_gateway
        branches=('success','injury')
    elif args.profile=='health-replan':
        from popsim.planning import BoundedPlanner,PerceivedState
        from popsim.people import new_person,goal
        api.BoundedPlanner=BoundedPlanner;api.PerceivedState=PerceivedState
        api.new_person=new_person;api.goal=goal
        branches=('control','injured')
    else:branches=('control','rest','clinic')
    previous=os.environ.get('CAERNESS_DB_PATH');out=[]
    try:
        for branch in branches:
            f=p/(branch+('-care' if args.profile=='native-care' else '')+'.db')
            source=args.database if args.profile=='native-care' else args.database/(branch+'.db')
            backup(source,f)
            os.environ['CAERNESS_DB_PATH']=str(f.resolve())
            if args.profile!='native-care':
                memory=(args.memory_directory or args.database)/(branch+'.memory.json') if args.profile=='native-health-decision' else args.memory
                n=NAc();n.load(str(memory.resolve(strict=True)),apply_decay=False)
            with closing(db.connect()) as c,c:
                c.row_factory=sqlite3.Row
                c.execute('pragma foreign_keys=on')
                if args.profile=='health-replan':
                    c.execute('pragma query_only=on');before=digest(c)
                    out.extend(health_replan(c,branch,api,n))
                    assert digest(c)==before
                else:
                    c.execute('begin immediate')
                    if args.profile=='native-care':r=native_care(c,branch,health,simulation)
                    else:r=native_health_decision(c,branch,api,n,p/'packets')
                    out.append(r)
            with closing(db.connect()) as c:integrity(c)
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/('care.json' if args.profile=='native-care' else 'results.json')).write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=['story','fire','checkpoint','charcoal','charcoal-followup','health','religion','health-adaptation','smelting','provenance','asset-aging',*HEALTH_PROFILES],required=True)
    parser.add_argument('--source',type=Path,action='append',required=True,help='Trusted pinned upstream import directory; repeat as needed')
    parser.add_argument('--database',type=Path,required=True,help='Trusted database or branch directory for health decision/replan')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--genesis-config',type=Path)
    parser.add_argument('--source-root',type=Path,help='Trusted isolated upstream checkout root for provenance or asset-aging')
    parser.add_argument('--memory',type=Path,help='Trusted prior Maxim JSON for charcoal, health, health-adaptation or health-replan')
    parser.add_argument('--memory-directory',type=Path,help='Directory of branch memory files for charcoal-followup or native-health-decision')
    for key in ('physical-worker','physical-source','biology-worker','biology-source','quest-scenario','access-report','navigation-report'):
        parser.add_argument('--'+key,type=Path)
    args=parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    if args.profile in ('provenance','asset-aging'):
        if args.profile=='provenance' and args.physical_worker:
            if not args.physical_source:parser.error('--physical-source required with --physical-worker')
        else:
            pattern='genesis-engine-*' if args.profile=='asset-aging' else 'bakerrrr-*'
            if not args.source_root or len(list(args.source_root.glob(pattern)))!=1:
                parser.error('--source-root must contain exactly one '+pattern+' checkout')
    if args.profile in ('story','fire','checkpoint','charcoal') and args.genesis_config is None:
        parser.error('--genesis-config required for '+args.profile)
    if args.profile in ('charcoal','health','health-adaptation','health-replan') and args.memory is None:
        parser.error('--memory required for '+args.profile)
    if args.profile=='charcoal-followup' and args.memory_directory is None:parser.error('--memory-directory required for charcoal-followup')
    if args.profile=='smelting' and (args.physical_worker is None or args.physical_source is None):
        parser.error('--physical-worker and --physical-source required for smelting')
    if args.profile=='story':
        for key in ('physical_worker','physical_source','biology_worker','biology_source','quest_scenario','access_report','navigation_report'):
            if getattr(args,key) is None:parser.error('--'+key.replace('_','-')+' required for story')
    p=args.output.resolve();p.mkdir(parents=True,exist_ok=False)
    sys.path[:0]=[str(x.resolve()) for x in args.source]
    if args.profile in HEALTH_PROFILES:return run_health_experiments(args,p)
    if args.profile in ('provenance','asset-aging'):return run_asset_experiments(args,p)
    api=load_api(args.profile)
    cfg=args.genesis_config.resolve() if args.genesis_config else None
    if args.profile=='story':
        physical=worker(args.physical_worker,args.physical_source)
        q=api.Simulation.from_scenario(args.quest_scenario.resolve());q.step(14);q.shock('site_output',.4,25,'crop loss','farms');q.step(21)
        ct=next(x for x in q.contracts('open') if str(x.good)=='food');print('contract',ct.id,flush=True)
        biology=worker(args.biology_worker,args.biology_source)
        access=json.loads(args.access_report.read_text());nav=json.loads(args.navigation_report.read_text())
        cases=[('clue',),('no_clue',)];results={}
    elif args.profile=='fire':
        g=load_graph(api,cfg)
        cases=[('weak',.1,True,['flint','wood']),('negative',1.,False,['flint','wood']),('positive',1.,True,['flint','wood']),('missing_material',1.,True,['flint']),('positive_replay',1.,True,['flint','wood'])]
        results=[]
    elif args.profile=='checkpoint':
        g=load_graph(api,cfg);cases=[(.1,),(1.,)];results=[]
    elif args.profile=='charcoal':
        g=load_graph(api,cfg);cases=[('success',10,5),('missing',0,5),('failed_roll',10,2)];results=[]
    elif args.profile=='health':
        cases=[('success',5,1.),('injury',2,1.),('missed',5,.1)];results=[]
    elif args.profile=='religion':
        cases=[('observed',1.,True),('neglected',1.,False),('missed',.1,False)];results=[]
    elif args.profile=='health-adaptation':
        cases=[('control',),('injured',)];results={}
    elif args.profile=='smelting':
        physical=worker(args.physical_worker,args.physical_source)
        cases=[(spec['name'],spec) for spec in physical+[dict(physical[-1],name='missing_fuel')]];results=[]
    else:
        cases=[];results={}

    old=os.environ.get('CAERNESS_DB_PATH');rng=random.getstate()
    try:
        if args.profile=='charcoal-followup':
            for name in ('success','missing','failed_roll'):
                n=api.NAc();n.load(str((args.memory_directory/f'{name}.memory.json').resolve()),apply_decay=False)
                results[name]=decision_sweep(n,api.score_self_directed_action)
            f=p/'trade.db';backup(args.database,f);os.environ['CAERNESS_DB_PATH']=str(f)
            with closing(api.db.connect()) as c,c:results['trade']=charcoal_trade(c,api)
        for case in cases:
            name=case[0];basename='rite_'+name if args.profile=='religion' else str(name)
            f=p/f'{basename}.db';backup(args.database,f);os.environ['CAERNESS_DB_PATH']=str(f)
            if args.profile=='story':
                n=api.NAc();random.seed(7)
                with closing(api.db.connect()) as c,c:
                    r=story(c,name,physical,biology,access,nav,ct,lambda:load_graph(api,cfg),api,n)
                n.save(str(p/f'{name}.memory.json'),overwrite=True)
                results[name]=r
            elif args.profile=='fire':
                n=api.NAc()
                with closing(api.db.connect()) as c,c:
                    r=fire(c,*case,g,api,n)
                n.save(str(p/f'{name}.memory.json'),overwrite=True);results.append(r)
            elif args.profile in ('charcoal','health','health-adaptation'):
                n=api.NAc();n.load(str(args.memory.resolve()),apply_decay=False)
                with closing(api.db.connect()) as c,c:
                    if args.profile=='charcoal':r,success=charcoal(c,*case,g,api,n)
                    elif args.profile=='health':
                        c.execute('begin immediate');r=health_chain(c,*case,api,n)
                    else:r=health_adaptation(c,name,api)
                if args.profile=='charcoal':r['memory_after']=experiment_outcome(n,api.Valence,success)
                if args.profile=='health-adaptation':results[name]=r
                else:
                    n.save(str(p/f'{name}.memory.json'),overwrite=True);results.append(r)
            elif args.profile=='religion':
                with closing(api.db.connect()) as c,c:r=religion_chain(c,*case,api)
                results.append(r)
            elif args.profile=='smelting':
                with closing(api.db.connect()) as c,c:r=smelting(c,case[1],api)
                results.append(r)
            else:
                with closing(api.db.connect()) as c,c:
                    c.execute('begin immediate');r,s=checkpoint(c,name,p,g,api)
                with closing(api.db.connect()) as c:reload_checkpoint(c,r,s,p,api)
                r['reload']=True;results.append(r)
            print(name,r,flush=True)
    finally:
        random.setstate(rng)
        if old is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=old
    output_name={'religion':'religion_results.json','charcoal-followup':'followup.json'}.get(args.profile,'results.json')
    (p/output_name).write_text(json.dumps(results,indent=2,default=str) if args.profile=='story' else json.dumps(results,indent=2))


if __name__=='__main__':
    main()
