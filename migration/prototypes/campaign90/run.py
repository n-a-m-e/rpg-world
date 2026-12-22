import sys,os,json,sqlite3,random,glob,collections
from pathlib import Path
p=Path(__file__).parent;root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src',glob.glob('/tmp/rpgtest/questless-*')[0]+'/src','/tmp/benchnew/age-of-scribes-sse-main',glob.glob('/tmp/rpgtest/one-sim*')[0]+'/sim']
from engine import db,simulation,health,model_gateway as mg,relationships,belief
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from aevum.character.decision import score_self_directed_action
from questless import Simulation
from rumor_engine import Rumor
from onesim.tom import note_perception
q=Simulation.from_scenario(Path(glob.glob('/tmp/rpgtest/questless-*')[0])/'scenarios/baseline.toml')
dest=p/'campaign.db';dest.unlink(missing_ok=True)
with sqlite3.connect(root/'story_stack/clue.db') as a,sqlite3.connect(dest) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(dest)
mem={};tracked={};seen=set();events=[];daily=[];minds={};pending=None;rumors={};decisions=0;delivered=0;v=.5
with db.connect() as c:
 ids=[99,140,142,146,139,141,143,144,145,147];ids += [x[0] for x in c.execute("select id from actors where actor_type='character' and status='active' order by id") if x[0] not in ids][:90]
 mem={i:NAc() for i in ids};minds={i:{} for i in ids};mg.set_model_config(c,packet_dir=str(p/'packets'));start=simulation.current_day(c)
 for tick in range(90):
  day=simulation.current_day(c);random.seed(123+tick)
  if tick in (14,49):q.shock('site_output',.4,25,'crop loss '+str(tick),'farms')
  q.step()
  if pending:
   cid,cost,qty,reward=pending
   if str(q.contract(cid).status)!='accepted':events.append([tick,'expired',cid]);pending=None
   elif q.player()['goods'].get('food',0)>=qty:
    q.deliver(cid);delivered+=qty;events.append([tick,'delivery',cid,qty,reward-cost]);v=mem[99].observe('action','expedition','result',cid,Valence.POSITIVE if reward>cost else Valence.NEGATIVE,1.).predicted_value;pending=None
  if pending is None:
   for ct in q.contracts('open'):
    if str(ct.good)!='food':continue
    quote=q.quote(ct.id)
    if not quote or quote.source!='caravan' or quote.cost>q.player()['coin'] or quote.profit<=0:continue
    q.accept(ct.id);before=q.player()['coin'];q.caravan('food',ct.qty);pending=(ct.id,before-q.player()['coin'],ct.qty,ct.reward);events.append([tick,'contract',ct.id]);rumors[99]=Rumor('Guild requests food shipment '+ct.id,'99',(0,0),confidence_level=.9,rumor_id=ct.id);break
  if tick%7==0:
   for actor in random.Random(123+tick).sample(ids,len(ids)):
    r=mg.create_decision_request(c,actor,'ACTIVE','chatgpt');rid=r['request_id'];opts=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0])['candidate_options'];h=health.build_health_packet(c,actor);char={'needs':{'fatigue':100-h['stamina_capacity'],'connection':50,'safety':100-h['functional_capacity']},'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]};scores=[]
    for o in opts:
     kind=o['action_kind'];target=o['target_actor_id'];links=mem[actor].get_links_for_event('socialize:'+str(target));char['activity_preferences']={'socialize':100*(links[0].predicted_value if links else .5)};a={'name':o['candidate_key'],'action_type':'rest' if kind=='hold_position' else 'socialize','satisfies':{'fatigue':40} if kind=='hold_position' else ({'safety':40,'connection':20} if kind=='social_request' else {'connection':40})};scores.append((score_self_directed_action(char,{'day':day,'hour':10},a)['score'],o['utility_hint'],o['candidate_key']))
    if not scores:continue
    before=c.execute('select coalesce(max(id),0) from interactions').fetchone()[0];mg.import_response(c,rid,json.dumps({'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':max(scores)[2],'rationale':'Aevum with learned recipient preference'}}));mg.apply_model_request(c,rid);decisions+=1
    for x in c.execute('select id,recipient_actor_id from interactions where id>? and proposer_actor_id=?',(before,actor)):tracked[x[0]]=(actor,x[1])
  simulation.advance_connection(c,1)
  for x in c.execute("select id,status from interactions where status in ('accepted','rejected','declined','refused')"):
   if x['id'] in seen or x['id'] not in tracked:continue
   seen.add(x['id']);actor,target=tracked[x['id']];ok=x['status']=='accepted';mem[actor].observe('action','socialize:'+str(target),'result','response',Valence.POSITIVE if ok else Valence.NEGATIVE,1.);events.append([tick,'social',actor,target,x['status']])
   if ok and target in minds:
    note_perception(minds[actor],str(target),str(target),'interaction','Interaction','neutral','seen',0,day)
    if actor in rumors and target not in rumors:
     ru=rumors[actor].spread(str(actor),str(target),mutation_chance=.2);ru.decay(1);rumors[target]=ru;cid=belief.ensure_claim(c,'campaign:rumor:'+str(ru.rumor_id)+':'+str(target),ru.content);eid=belief.add_claim_evidence(c,cid,evidence_kind='report',summary=ru.content,reliability=ru.confidence_level);belief.observe_claim(c,target,cid,eid);events.append([tick,'rumor',actor,target,ru.content])
  daily.append({'day':tick+1,'hungry':q.summary()['hungry_npcs'],'delivered':delivered,'decisions':decisions,'resolved':len(seen),'rumor_holders':len(rumors)})
  if tick%15==14:print(daily[-1],flush=True)
  if tick==44:
   q.save(p/'mid.quest');hash0=q.summary()['state_hash'];q=Simulation.load(p/'mid.quest');assert q.summary()['state_hash']==hash0
   for i,n in mem.items():n.save(str(p/f'mid-{i}.json'),overwrite=True);mem[i]=NAc();mem[i].load(str(p/f'mid-{i}.json'),apply_decay=False)
 q.save(p/'final.quest');result={'start':start,'end':simulation.current_day(c),'decisions':decisions,'actors':len(ids),'events':events,'daily':daily,'integrity':c.execute('pragma integrity_check').fetchone()[0],'fk':len(c.execute('pragma foreign_key_check').fetchall()),'pending':pending,'quest_summary':q.summary()}
for i,n in mem.items():n.save(str(p/f'final-{i}.json'),overwrite=True)
(p/'results.json').write_text(json.dumps(result,indent=2,default=str))
