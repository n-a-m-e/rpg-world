import sys,os,json,sqlite3,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'newtests/Caerness-master'),'/tmp/rpgtest/simulation-main','/tmp/benchnew/Maxim-main/src']
from engine import db,simulation,relationships
from medsim.engine import headless
from medsim.actions import lord_options,resolve_lord
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
results={}
for label,skill in [('experienced',4),('novice',1)]:
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'drama_causal/high.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 eng=headless(7,1379,3,fixed_rent=2);w=eng.w;w.manor.fixed_rent=None
 def stats():
  h=w.active_households();return dict(unrest=sum(x.unrest for x in h)/len(h),rent=w.manor.rent_level,grievances=sum(w.grievance_weight(x) for x in h),month=w.t)
 n=NAc();n.load(str(r/'campaign90/final-99.json'),apply_decay=False)
 with db.connect() as c:
  events=[]
  def event(kind,data,parent):
   eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),kind,kind,json.dumps(dict(parent=parent,data=data)),source_actor_id=99,visibility='private'));events.append(dict(id=eid,kind=kind,data=data,parent=parent));return eid
  before=stats();social=json.loads(subprocess.check_output([sys.executable,str(r/'drama_stack/worker.py'),'social',str(skill)]));success=social['resolution'][0]=='full_success';eid=event('followup_mediation',social,195)
  opt=next(x for x in lord_options(w) if x['action']==('CONCEDE' if success else 'NO_ACTION'));resolve_lord(w,[opt]);eid=event('manor_policy',dict(action=opt['action'],after=stats()),eid)
  link=n.observe(event_type='social',event_signature='manor_mediation',outcome_type='result',outcome_signature='resolution',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.)
  n.save(str(p/(label+'.json')),overwrite=True);eid=event('mediation_learning',dict(value=link.predicted_value),eid)
  eng.month();simulation.advance_connection(c,30);after=stats();event('manor_followup',after,eid)
  results[label]=dict(before=before,after=after,events=events,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  print(label,results[label],flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
