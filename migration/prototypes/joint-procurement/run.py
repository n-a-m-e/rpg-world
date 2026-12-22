import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,merchant,civilian,agriculture
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
out={}
for branch in ['full','partial']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'cooperation'/(branch+'.db')) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone();supplier=civilian.create_enterprise(c,'Joint test supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99);stock=agriculture._stock_upsert(c,supplier,loc,good,10,day);offer=merchant.create_trade_offer(c,supplier,stock,10,6);ents={a:civilian.create_enterprise(c,'Joint test buyer '+str(a),'merchant_house',location_id=loc,cash=30,owner_actor_id=a) for a in [140,645]};choices={};contracts=[]
  for actor,partner in [(140,645),(645,140)]:
   n=NAc();n.load(str(p.parent/'cooperation'/f'{branch}-{actor}.json'),apply_decay=False);v=n.get_links_for_event(f'cooperate:{partner}')[0].predicted_value
   char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]};acts=[{'name':'cooperate','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}];sc={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in acts};choices[actor]=max(sc,key=sc.get)
  if all(x=='cooperate' for x in choices.values()):
   for actor,ent in ents.items():
    merchant.observe_trade_offer(c,ent,actor,offer);cid=merchant.create_trade_contract(c,ent,offer,5);merchant.dispatch_trade_contract(c,cid);contracts.append(c.execute('select status from merchant_trade_contracts where id=?',(cid,)).fetchone()[0])
  cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(supplier,*ents.values()))];stocks=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (?,?,?) and good_id=? group by enterprise_id',(supplier,*ents.values(),good))];simulation.advance_connection(c,7);out[branch]=dict(choices=choices,contracts=contracts,cash=cash,stocks=stocks,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
