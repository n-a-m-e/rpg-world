import os,sys,sqlite3,json,pickle,hashlib,tempfile
from pathlib import Path
from dataclasses import asdict
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(next((r/'quest_bridge/src').iterdir())/'src'),str(r/'replan/popsim-main/src'),str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
from engine import simulation,agriculture
from questless.sim.ledger import Asset
from popsim.resources import Economy
from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
from popsim.people import new_person,goal
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action,record_recent_action
sha=lambda b:hashlib.sha256(b).hexdigest()
f=Path(sys.argv[1])
if 'init' in sys.argv:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_308/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row;c.execute('begin immediate');
 pass
 d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert d==simulation.current_day(c)>=308
 stock=lambda:c.execute('select sum(quantity) from commercial_stock where enterprise_id=113 and good_id=2').fetchone()[0]
 _,b,h=c.execute('select * from integration_questless').fetchone();assert sha(b)==h;board,tracker,ledger,npcs,stats=pickle.loads(b)
 _,b,h=c.execute('select * from integration_popsim').fetchone();assert sha(b.encode())==h;e=Economy(**json.loads(b))
 actor,_,tick,b,h=c.execute('select * from integration_aevum').fetchone();assert sha(b.encode())==h;ch=json.loads(b);assert actor==645
 with tempfile.TemporaryDirectory() as tmp:
  blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();assert sha(blob)==h;mf=Path(tmp)/'m.json';mf.write_bytes(blob);n=NAc();n.load(str(mf),apply_decay=False);expectation=n.get_links_for_event('meal:645')[0].predicted_value
 from engine import merchant
 before=stock();assert before==0
 cash,loc=c.execute('select cash,location_id from civilian_enterprises where id=113').fetchone()
 sid,qty,sloc=c.execute('select id,quantity,location_id from commercial_stock where enterprise_id=114 and good_id=2').fetchone();assert loc==sloc
 person=new_person('645');person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue']);vals={'cash':cash,'food':before,'raw':0,'position':'bakery','shop_stock':qty,'household_food':0,'social_partners':[],'worker':False}
 v=PerceivedState('645',tick,person['condition'],{k:{'value':v,'tick':tick,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('645','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
 plan=BoundedPlanner().choose(v)['selected']['steps'];print(plan,flush=True);assert plan[0]['recipe']=='purchase';state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
 offer=merchant.create_trade_offer(c,114,sid,2,2);cid=merchant.create_trade_contract(c,113,offer,2);merchant.dispatch_trade_contract(c,cid);assert c.execute('select status from merchant_trade_contracts where id=?',(cid,)).fetchone()[0]=='fulfilled'
 ledger.transfer('113','114',Asset.COIN,4,tick=d,reason='scarcity purchase');ledger.transfer('114','113',Asset.FOOD,2,tick=d,reason='scarcity purchase');ledger.check_conservation()
 e.holdings['food:113']['quantity']=stock();assert stock()==state['food']==ledger.balance('113',Asset.FOOD)==2
 ch['needs']['hunger']=100-state['nourishment'];ch['needs']['fatigue']=100-state['rest'];record_recent_action(ch,{'day':d,'hour':(tick%48)/2},'purchase',0.5)
 c.execute('update integration_clock set tick=?',(tick+1,));c.execute('update integration_aevum set tick=?',(tick+1,))
 import subprocess
 snap,rng=c.execute('select snapshot,state from integration_aeon cross join integration_aeon_rng').fetchone()
 x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(snap),rng=json.loads(rng),tick=tick+1)),text=True));print('mission results',x['results'])
 b=json.dumps(x['snapshot'],sort_keys=True);c.execute('update integration_aeon set tick=?,snapshot=?,sha256=?',(tick+1,b,sha(b.encode())))
 b=json.dumps(x['rng'],sort_keys=True);c.execute('update integration_aeon_rng set state=?,sha256=?',(b,sha(b.encode())))
 for table,obj in [('integration_popsim',asdict(e)),('integration_aevum',ch)]:
  b=json.dumps(obj,sort_keys=True);c.execute(f'update {table} set snapshot=?,sha256=?',(b,sha(b.encode())))
 b=pickle.dumps((board,tracker,ledger,npcs,stats),protocol=4);c.execute('update integration_questless set snapshot=?,sha256=?',(b,sha(b)))
 s=json.loads(raw);balances={str(i):{'coin':c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0],'food':c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]} for i in (113,114)}
 result=dict(day=d,tick=tick+1,plan=plan,balances=balances,contract=cid,needs=ch['needs']);s['current_projection']['economic_projection']=balances;s['current_projection']['action_tick']=tick+1;s['current_projection']['plan_status']='invalidated';s['scarcity_purchase']=result
 c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.execute('insert into integration_receipts values(?,?,?)',('scarcity-purchase:15034',d,'purchase'));assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit();print(json.dumps(result));(p/'purchase.json').write_text(json.dumps(result,indent=2))
