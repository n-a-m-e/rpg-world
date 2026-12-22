import sys,os,json,sqlite3,hashlib,dataclasses
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src','Aevum-main/src']]+[str(r/'interdependence/loom-engine-main/python'),str(p/'src/The-Playing-God-main/src'),str(p/'src/genesis-main/src')]
from engine import db,simulation,belief
from playing_god.core.world import World
from genesis.world.discovery import DiscoveryGraph
from genesis.world.properties import PropertyBook
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
from loom_engine.ruleset_ast import evaluate_action,make_context
cfg=p/'src/genesis-main/configs';g=DiscoveryGraph.from_file(cfg/'discoveries.json',PropertyBook.from_file(cfg/'properties.json'))
results=[]
for strength in [.1,1.]:
 dest=p/f'{strength}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_politics/1.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  (p/'input.json').write_bytes(blob);n=NAc();n.load(str(p/'input.json'),apply_decay=False)
  w=World(seed=1947,population=2);t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.;w.day=d-1;w.create_intervention(kind='dream',target_id=t.id,theme='mastering fire',suggested_action='train',strength=strength);w.day=d;response=w.resolve_interventions()[0]
  char={'needs':{'hunger':60,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':50},'recent_actions':[]};acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  if response.noticed:acts.append({'name':'experiment','action_type':'train','satisfies':{'hunger':40},'tags':['risk']})
  scores={a['name']:score_self_directed_action(char,{'day':d,'hour':10},a)['score'] for a in acts};choice=max(scores,key=scores.get);discovery=g.match(['flint','wood'],[]) if choice=='experiment' else None
  result=dict(day=d,actor=142,strength=strength,noticed=response.noticed,interpretation=response.interpretation,scores=scores,choice=choice,discovery=discovery)
  if discovery:
   state={'epoch':0,'worldSeed':0,'entities':{'142':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20'},'dc':{'type':'literal','value':10},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};v=evaluate_action(state,check,make_context(state,'142',5));result['roll']=v['roll'];result['success']=v['degree']=='success'
   if result['success']:
    eid=simulation.log_event(c,simulation.SimEvent(d,'external_discovery','Fire experiment',json.dumps(result),source_actor_id=142,visibility='private'));cid=belief.ensure_claim(c,'experiment:fire:142','Flint and wood can produce fire',authoritative_event_id=eid);ev=belief.add_claim_evidence(c,cid,evidence_kind='observation',summary='Successful experiment',reliability=1.);result['belief']=belief.observe_claim(c,142,cid,ev).as_dict();result['expectation']=n.observe(event_type='tool',event_signature='experiment:fire',outcome_type='result',outcome_signature='success',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value
  n.save(str(p/f'{strength}.json'),overwrite=True);blob=(p/f'{strength}.json').read_bytes();s['discovery']=result;c.execute('insert into integration_receipts values(?,?,?)',('discovery:301',d,'discovery'));c.execute('update integration_checkpoint set payload=?,memory=?,sha256=? where id=1',(json.dumps(s),blob,hashlib.sha256(blob).hexdigest()));c.commit()
 with db.connect() as c:
  day,raw,b,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert day==simulation.current_day(c)==d;assert hashlib.sha256(b).hexdigest()==h;assert json.loads(raw)==s;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();(p/'reload.json').write_bytes(b);m=NAc();m.load(str(p/'reload.json'),apply_decay=False)
  if result.get('success'):assert abs(m.get_links_for_event('experiment:fire')[0].predicted_value-result['expectation'])<1e-9
 result['reload']=True;results.append(result);print(result,flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
