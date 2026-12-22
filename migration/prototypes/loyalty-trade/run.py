import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,merchant,civilian,agriculture
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
out={}
for branch,need in [('loyalty',0),('financial_pressure',80)]:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'delayed/delayed.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest);n=NAc();n.load(str(p.parent/'delayed/delayed-memory.json'),apply_decay=False)
 def value(t):
  ls=n.get_links_for_event(f'partner:{t}');return sum(x.predicted_value*x.observation_count for x in ls)/sum(x.observation_count for x in ls) if ls else .5
 with db.connect() as c:
  day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone(); seller=civilian.create_enterprise(c,'Test trader','merchant_house',location_id=loc,cash=0,owner_actor_id=140); buyers={t:civilian.create_enterprise(c,'Test buyer '+str(t),'merchant_house',location_id=loc,cash=100,owner_actor_id=t) for t in [645,142]};stock=agriculture._stock_upsert(c,seller,loc,good,5,day)
  scores=[]
  for t,price in [(645,4),(142,10)]:
   char={'needs':{'connection':57,'hunger':need},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*value(t)},'recent_actions':[]};act={'name':str(t),'action_type':'socialize','satisfies':{'connection':40,'hunger':price*4}};scores.append((score_self_directed_action(char,{'day':day,'hour':10},act)['score'],t,price))
  # separate loyalty from financial utility: native score uses price-derived need satisfaction; sweep below
  chosen=max(scores);_,t,price=chosen
  offer=merchant.create_trade_offer(c,seller,stock,5,price,metadata={'experiment':'competing buyers'});contract=merchant.create_trade_contract(c,buyers[t],offer,5);merchant.dispatch_trade_contract(c,contract)
  status=c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0];simulation.advance_connection(c,7)
  out[branch]=dict(scores=scores,chosen=t,price=price,status=status,day=simulation.current_day(c),cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(seller,*buyers.values()))],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
 print(branch,out[branch],flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
