import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,merchant,civilian,agriculture
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
out={}
for branch in ['loyalty','financial_pressure']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'loyalty'/(branch+'.db')) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock where enterprise_id=107').fetchone();alt=civilian.create_enterprise(c,'Alternative supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99);stock=agriculture._stock_upsert(c,alt,loc,good,10,day);offer=merchant.create_trade_offer(c,alt,stock,10,6);rows=[]
  for actor,ent in [(645,108),(142,109)]:
   qty=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=?',(ent,good)).fetchone()[0];cash=c.execute('select cash from civilian_enterprises where id=?',(ent,)).fetchone()[0];n=NAc();n.observe(event_type='trade',event_signature='supplier:140',outcome_type='allocation',outcome_signature='received',outcome_valence=Valence.POSITIVE if qty>=5 else Valence.NEGATIVE,delta_seconds=1.);v=n.get_links_for_event('supplier:140')[0].predicted_value
   # inventory shortfall mapped to need; alternative procurement and waiting are fixture actions
   char={'needs':{'hunger':max(0,5-qty)*16,'connection':40},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'work':50},'recent_actions':[]};actions=[{'name':'wait','action_type':'socialize','satisfies':{'connection':40}},{'name':'buy','action_type':'work','satisfies':{'hunger':40}}];scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in actions};choice=max(scores,key=scores.get);status=None
   if choice=='buy' and cash>=30:
    merchant.observe_trade_offer(c,ent,actor,offer);contract=merchant.create_trade_contract(c,ent,offer,5);merchant.dispatch_trade_contract(c,contract);status=c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0]
   n.save(str(p/f'{branch}-{actor}.json'),overwrite=True);rows.append(dict(actor=actor,initial_qty=qty,initial_cash=cash,expectation=v,scores=scores,choice=choice,status=status))
  simulation.advance_connection(c,7);out[branch]=dict(actors=rows,day=simulation.current_day(c),cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (107,108,109,?)',(alt,))],stock=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (107,108,109,?) and good_id=? group by enterprise_id',(alt,good))],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
 print(branch,out[branch],flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
