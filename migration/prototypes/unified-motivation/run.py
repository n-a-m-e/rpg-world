import sys,sqlite3,json,hashlib,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,str(r/'retest/src/Aevum-main/src'))
from aevum.axiom.resolution import apply_awake_need_drift,apply_sleep_need_recovery
from aevum.character.decision import score_self_directed_action
sha=lambda b:hashlib.sha256(b.encode()).hexdigest()
f=p/'world.db'
acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
def scores(ch,day,hour):return {a['name']:score_self_directed_action(ch,{'day':day,'hour':hour},a)['score'] for a in acts}
if len(sys.argv)==1:
 with sqlite3.connect(r/'unified_reservation_restore/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
 with sqlite3.connect(f) as c:
  day=c.execute('select day from integration_checkpoint').fetchone()[0]; actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0];assert actor==645
  ch={'needs':{'hunger':80,'family_responsibility':50,'fatigue':60},'traits':{'rule_obedience':0},'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]}
  blob=json.dumps(ch,sort_keys=True);c.execute('create table integration_aevum(actor_id integer primary key references actors(id),day integer,tick integer,snapshot text,sha256 text)');c.execute('insert into integration_aevum values(?,?,?,?,?)',(actor,day,day*48,blob,sha(blob)))
 subprocess.run([sys.executable,__file__,'restore'],check=True)
else:
 with sqlite3.connect(f) as c:
  actor,day,tick,blob,h=c.execute('select * from integration_aevum').fetchone();assert sha(blob)==h;assert day==c.execute('select day from integration_checkpoint').fetchone()[0];assert tick==day*48;ch=json.loads(blob);initial=scores(ch,day,0);before=json.loads(blob)['needs'];apply_awake_need_drift(ch,4);awake=dict(ch['needs']);apply_sleep_need_recovery(ch,8);after=dict(ch['needs']);assert after['fatigue']==0 and after['hunger']==96;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();result=dict(actor=actor,day=day,tick=tick,initial=before,awake=awake,after=after,initial_scores=initial,projected_scores=scores(ch,day,12),projection_only=True);print(json.dumps(result,indent=2));(p/'results.json').write_text(json.dumps(result,indent=2))
