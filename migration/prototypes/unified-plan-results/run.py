import sys,os,sqlite3,json,hashlib
from pathlib import Path
p=Path(__file__).parent;r=p.parent;sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src','Aevum-main/src']]+[str(r/'replan/popsim-main/src')]
from engine import db,simulation,merchant,health
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
from popsim.planning import BoundedPlanner,PerceivedState
from popsim.people import new_person,goal
out=[]
for branch in ['available','unavailable']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'native_atomic/world.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  (p/'input.json').write_bytes(blob);n=NAc();n.load(str(p/'input.json'),apply_decay=False)
  cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
  stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
  loc=lambda x:c.execute('select current_location_id from actors where id=?',(x,)).fetchone()[0]
  assert loc(142)==loc(645)==s['location'];cap=health.build_health_packet(c,142)['functional_capacity'];person=new_person('142');person['condition'].update(nourishment=35,rest=100,health=round(cap))
  # Existing two grain units are raw inventory, not ready food. Map purchased grain to food portions only for this test.
  if branch=='unavailable':c.execute('update commercial_stock set quantity=0 where enterprise_id=? and good_id=2',(seller,))
  initial=[cash(seller),cash(buyer),stock(seller),stock(buyer)]
  char={'needs':{'hunger':80,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]};acts=[{'name':'procure','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={a['name']:score_self_directed_action(char,{'day':d,'hour':10},a)['score'] for a in acts};assert max(scores,key=scores.get)=='procure'
  def plan():
   vals={'cash':cash(buyer),'food':max(0,stock(buyer)-initial[3]),'raw':initial[3],'position':'bakery','shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False};view=PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True});return BoundedPlanner().choose(view)['selected']['steps']
  before=plan();cid=None;v=None
  if before[0]['recipe']=='purchase':
   c.execute('insert into integration_receipts values(?,?,?)',('planned-purchase:294',d,'purchase'));cid=merchant.create_trade_contract(c,buyer,offer,2);merchant.dispatch_trade_contract(c,cid);assert c.execute('select status from merchant_trade_contracts where id=?',(cid,)).fetchone()[0]=='fulfilled';v=n.observe(event_type='social',event_signature='purchase:294',outcome_type='result',outcome_signature='fulfilled',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value
  after=plan();final=[cash(seller),cash(buyer),stock(seller),stock(buyer)];assert sum(initial[:2])==sum(final[:2]) and sum(initial[2:])==sum(final[2:]);n.save(str(p/(branch+'.json')),overwrite=True);blob=(p/(branch+'.json')).read_bytes();s['planner']={'day':d,'actor':142,'before':before,'after':after,'balances':final,'contract':cid};c.execute('update integration_checkpoint set payload=?,memory=?,sha256=? where id=1',(json.dumps(s),blob,hashlib.sha256(blob).hexdigest()));c.commit()
 with db.connect() as c:
  day,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert day==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h;assert json.loads(raw)['planner']['balances']==final;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();(p/'reload.json').write_bytes(blob);m=NAc();m.load(str(p/'reload.json'),apply_decay=False);assert abs(m.get_links_for_event('purchase:294')[0].predicted_value-(v or .57))<1e-9
 out.append(dict(branch=branch,day=d,scores=scores,before=before,after=after,initial=initial,final=final,contract=cid,expectation=v,reload=True));print(out[-1],flush=True)
assert out[0]['contract'] and not out[1]['contract'];assert out[0]['after'][0]['recipe']=='prepare'
(p/'results.json').write_text(json.dumps(out,indent=2))
