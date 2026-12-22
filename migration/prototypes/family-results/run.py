import sys,sqlite3,json,hashlib,subprocess,os
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
from engine import simulation
from aevum.character.decision import score_self_directed_action,record_recent_action
from aevum.axiom.resolution import resolve_self_directed_action
sha=lambda b:hashlib.sha256(b).hexdigest()
f=Path(sys.argv[1])
if 'init' in sys.argv:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_purchase_close/recovered.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row;c.execute('begin immediate')
 if c.execute("select 1 from integration_receipts where event_key='family:15036'").fetchone():print('duplicate');sys.exit(0)
 actor,d,t,b,h=c.execute('select * from integration_aevum').fetchone();assert sha(b.encode())==h;ch=json.loads(b);before=ch['needs'].copy();assert t==15036
 name,loc=c.execute('select name,current_location_id from actors where id=?',(actor,)).fetchone();ch['name']=name
 kin=c.execute('select distinct a.id,a.name from kinship_links k join actors a on a.id=k.actor_b_id where k.actor_a_id=? and k.ended_day is null and a.current_location_id=?',(actor,loc)).fetchall();assert kin
 acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={a['name']:score_self_directed_action(ch,{'day':d,'hour':t%48/2},a)['score'] for a in acts};assert max(scores,key=scores.get)=='family'
 world={'day':d,'hour':(t%48)//2};out=resolve_self_directed_action(world,ch,{'action':'family','action_type':'family_duty','action_data':{'satisfies':acts[1]['satisfies']}});nt=t+int(out['duration_hours']*2);assert world['day']==d and world['hour']==nt%48/2
 record_recent_action(ch,{'day':d,'hour':t%48/2},'family_duty',out['duration_hours']);c.execute('update integration_clock set tick=?',(nt,));b=json.dumps(ch,sort_keys=True);c.execute('update integration_aevum set tick=?,snapshot=?,sha256=?',(nt,b,sha(b.encode())))
 if 'crash' in sys.argv:os._exit(81)
 snap,rng=c.execute('select snapshot,state from integration_aeon cross join integration_aeon_rng').fetchone();x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(snap),rng=json.loads(rng),tick=nt)),text=True));assert not x['results'];b=json.dumps(x['snapshot'],sort_keys=True);c.execute('update integration_aeon set tick=?,snapshot=?,sha256=?',(nt,b,sha(b.encode())));b=json.dumps(x['rng'],sort_keys=True);c.execute('update integration_aeon_rng set state=?,sha256=?',(b,sha(b.encode())))
 result=dict(actor=actor,kin=[list(k) for k in kin],location=loc,scores=scores,before=before,after=ch['needs'],tick_before=t,tick_after=nt,outcome=out);s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);s['family_action']=result;s['current_projection']['action_tick']=nt;s['current_projection']['plan_status']='invalidated';assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.execute('insert into integration_receipts values(?,?,?)',('family:15036',d,'family_duty'));c.commit();print(json.dumps(result));(p/'results.json').write_text(json.dumps(result,indent=2))
