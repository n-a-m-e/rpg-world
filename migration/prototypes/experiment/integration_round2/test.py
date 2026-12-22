import os,sys,json,sqlite3,time
from pathlib import Path
p=Path(__file__).parent; old=p.parent/'integration_trial'; sys.path.insert(0,str(p.parent/'newtests/Caerness-master'))
from engine import db,merchant,civilian,ecology,agriculture,background_population as pop,model_gateway as mg
out={}
def run(name,fn):
 dest=p/(name+'.db'); src=sqlite3.connect(old/'caerness.db'); target=sqlite3.connect(dest); src.backup(target);src.close();target.close();os.environ['CAERNESS_DB_PATH']=str(dest);t=time.monotonic()
 try:
  with db.connect() as c:
   r=fn(c);r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_key_errors']=len(c.execute('pragma foreign_key_check').fetchall());out[name]=r
 except Exception as e: out[name]={'error':repr(e)}
 out[name]['seconds']=round(time.monotonic()-t,3);print(name,out[name],flush=True)
def trade(c):
 q=json.loads((old/'quest.json').read_text());qty=q['qty'];price=257/qty
 s=c.execute('select * from commercial_stock where id=6').fetchone();seller=s['enterprise_id'];buyer=civilian.create_enterprise(c,'TEST external buyer','merchant_house',location_id=s['location_id'],cash=300)
 def totals():return [c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(seller,buyer)).fetchone()[0],c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?) and good_id=?',(seller,buyer,s['good_id'])).fetchone()[0]]
 # actual stock is insufficient; test rejection before scaled mapping
 try:merchant.create_trade_offer(c,seller,s['id'],qty,price);reject=False
 except ValueError:reject=True
 qty=qty/2;price=257/qty;before=totals();offer=merchant.create_trade_offer(c,seller,s['id'],qty,price,metadata={'questless_id':q['id']});cid=merchant.create_trade_contract(c,buyer,offer,qty);merchant.dispatch_trade_contract(c,cid);after=totals();row=c.execute('select status,amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
 try:merchant.dispatch_trade_contract(c,cid);duplicate=False
 except ValueError:duplicate=True
 assert before==after and row[0]=='fulfilled' and duplicate and reject
 return dict(contract=cid,unscaled_rejected=reject,quantity=qty,paid=row[1],before=before,after=after,duplicate_dispatch_rejected=duplicate)
def history(c):
 e=json.loads((old/'results.json').read_text())['history']['payload'];n=e['deltas']['count'];a,b=[r[0] for r in c.execute('select id from background_population_sources order by population_estimate desc limit 2')];f=lambda: [c.execute('select population_estimate from background_population_sources where id=?',(i,)).fetchone()[0] for i in (a,b)];before=f();mid=pop.transfer_population(c,a,b,n,reason='external test migration',metadata={'external_id':e['id']});after=f();assert abs(sum(before)-sum(after))<1e-6;return dict(source_ids=[a,b],before=before,after=after,movement=mid,external_id=e['id'])
def weather(c):
 field=c.execute('select * from agriculture_fields where id=1').fetchone();loc=field['location_id'];day=field['next_harvest_day'];w=json.loads((old/'weather.json').read_text());ecology.configure_environment(c,loc,climate_label='test');c.execute('savepoint baseline');base=agriculture._resolve_field(c,field,day);c.execute('rollback to baseline');c.execute('release baseline');ecology.add_environmental_condition(c,loc,'hail','Genesis hail',day,end_day=day,production_factor=.7,metadata=w);actual=agriculture._resolve_field(c,field,day);assert abs(actual['actual']/base['actual']-.7)<1e-8;return dict(baseline=base['actual'],hail=actual['actual'],factor=ecology.production_factor(c,loc,day,'food'),after_expiry=ecology.production_factor(c,loc,day+1,'food'))
for n,f in [('trade',trade),('history',history),('weather',weather)]:run(n,f)
(p/'results.json').write_text(json.dumps(out,indent=2))
from engine import civilian_life

def village(c):
 v=json.loads((old/'village.json').read_text());ids=[]
 for i,b in enumerate(v['buildings']):
  ids.append(civilian_life.create_building(c,b['name'], 'other',location_id=51,metadata={'external_world_seed':v['world']['seed'],'external_building_index':i,'original':b}))
 return dict(imported=len(ids),location=51,first_id=ids[0],last_id=ids[-1])
def decision(c):
 mg.set_model_config(c,packet_dir=str(p/'packets'));r=mg.create_decision_request(c,99,'ACTIVE','chatgpt');rid=r['request_id'];payload=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0]);opts=payload['candidate_options'];print('CANDIDATES',[(x['candidate_key'],x['action_kind'],x['utility_hint']) for x in opts]);
 if not opts:return {'candidates':0}
 choice=max(opts,key=lambda x:x['utility_hint']);response={'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':choice['candidate_key'],'rationale':'Test selection of highest engine utility; external psychology not yet calibrated.'}};mg.import_response(c,rid,json.dumps(response));result=mg.apply_model_request(c,rid);return dict(candidates=len(opts),chosen=choice['candidate_key'],result=result)
for n,f in [('village',village),('decision',decision)]:run(n,f)
(p/'results.json').write_text(json.dumps(out,indent=2))
