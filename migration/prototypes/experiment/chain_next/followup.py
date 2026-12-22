import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;sys.path[:0]=['/mnt/data/newtests/Caerness-master','/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src'];from engine import db,simulation,merchant,civilian
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
out={}
for name in ['success','missing','failed_roll']:
 n=NAc();n.load(str(p/(name+'.memory.json')),apply_decay=False);v=n.get_links_for_event('experiment')[0].predicted_value
 scores=[]
 for hunger in range(20,61):
  char={'needs':{'hunger':hunger,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]};acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'experiment','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}];s=[score_self_directed_action(char,{'day':4,'hour':10},x) for x in acts];scores.append([hunger,max(s,key=lambda x:x['score'])['action']])
 out[name]={'memory':v,'first_accept':next((h for h,a in scores if a=='experiment'),None),'scores':scores}
source=p/'success.db';dest=p/'trade.db';dest.unlink(missing_ok=True)
with sqlite3.connect(source) as a,sqlite3.connect(dest) as z:a.backup(z)
os.environ['CAERNESS_DB_PATH']=str(dest)
with db.connect() as c:
 ent=c.execute("select id,location_id,cash from civilian_enterprises where name='Test charcoal workshop'").fetchone();stock=c.execute("select s.id,s.quantity,s.good_id from commercial_stock s join market_goods g on g.id=s.good_id where s.enterprise_id=? and g.good_key='test-charcoal'",(ent[0],)).fetchone();buyer=civilian.create_enterprise(c,'Test charcoal buyer','merchant_house',location_id=ent[1],cash=100);offer=merchant.create_trade_offer(c,ent[0],stock[0],2,4);contract=merchant.create_trade_contract(c,buyer,offer,2);merchant.dispatch_trade_contract(c,contract);out['trade']={'initial_stock':stock[1],'status':c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0],'cash_before':ent[2]+100,'cash_after':c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(ent[0],buyer)).fetchone()[0],'stocks':[list(x) for x in c.execute('select enterprise_id,quantity from commercial_stock where good_id=?',(stock[2],))],'integrity':c.execute('pragma integrity_check').fetchone()[0]}
(p/'followup.json').write_text(json.dumps(out,indent=2));print({k:{a:b for a,b in v.items() if a!='scores'} for k,v in out.items()})
