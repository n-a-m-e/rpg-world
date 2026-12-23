"""Test canonical continuation and isolated failure, replay, privacy and lifecycle branches."""
from __future__ import annotations
import argparse,collections,json,os,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
from loop import backup,connect,digest,dump,val,row,sha
from work import gameplay_digest
from story import StoryScheduler,attitude,PARENT

def main():
 p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--base',required=True);p.add_argument('--db',required=True);p.add_argument('--results',required=True);a=p.parse_args()
 s=StoryScheduler(a.sources);tests=[];start=time.perf_counter();cli=Path(__file__).with_name('story.py')
 def check(name,ok):
  assert ok,name;tests.append(name);print('PASS',name,flush=True)
 with connect(a.base) as c:
  parent=digest(c);old=dict(c.execute('select id,result from sched_actions'));explore=dict(c.execute('select id,result from explore_runs'));initial=s.patterns(c);clock=s.clock(c)
  oldwork={t:[tuple(r) for r in c.execute('select * from '+t)] for t in ('work_contracts','work_jobs','work_events','work_config','work_sites')}
  initial_accounts=s.accounts(c);initial_raw=s.summary(c)['raw_remaining']
  check('Exact previous canonical parent',parent==PARENT)
  check('Existing asymmetry is native, not seeded','asymmetric_attitudes:142:141' in initial)
 with connect(a.db) as c:
  s.verify_full(c);final=digest(c);summary=s.summary_story(c)
  actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'story:%' order by tick_before,id")]
  check('All 126 prior scheduler receipts and exploration receipts unchanged',len(old)==126 and all(val(c,'select result from sched_actions where id=?',(k,))==v for k,v in old.items()) and all(val(c,'select result from explore_runs where id=?',(k,))==v for k,v in explore.items()))
  check('100 sequential committed scheduled actions share native clock',len(actions)==100 and actions[0]['tick_before']==clock and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.clock(c)//48==s.sim.current_day(c))
  check('Prior paid-work ledger is unchanged',all([tuple(r) for r in c.execute('select * from '+t)]==v for t,v in oldwork.items()))
  check('Exhausted raw supply stays exhausted and cash is not minted',s.accounts(c)==initial_accounts and s.summary(c)['raw_remaining']==initial_raw==0)
  firsttick={r[0] for r in c.execute('select id from story_patterns where first_tick=?',(clock,))}
  check('Initial recognized patterns match parent actual native relationship projection',firsttick==set(initial) and len(initial)==155)
  check('Current story index exactly matches native world recomputation',summary['patterns']=={'asymmetric_attitudes':131,'mutual_animosity':24})
  check('Pattern history tracks actual changed relationship without inventing event',summary['pattern_transitions'].get('updated',0)>0 and not any('romance' in r for r in initial))
  contacts=summary['contacts'];closed=[r for r in contacts if r['status'] in ('accepted','rejected')];rejected=next(r for r in closed if r['status']=='rejected')
  check('Real native invitations: four accepted, one rejected, one pending',collections.Counter(r['status'] for r in contacts)=={'accepted':4,'rejected':1,'pending':1} and (rejected['actor'],rejected['target'])==(142,141))
  check('Both scheduled actors autonomously initiated contact',set(r['actor'] for r in contacts)=={142,645})
  check('No fabricated physical meetings, and replies follow native due days',all(not a['outcome']['physical_meeting'] for a in actions if a['outcome']['status']=='invited') and all(r['reply_tick']//48==r['resolved_day'] and r['reply_tick']>r['invitation_tick'] for r in closed))
  for r in closed:
   i,eid,cid=r['interaction'],r['evidence'],r['claim'];expected='accept' if r['status']=='accepted' else 'reject'
   check(f'Contact {i} evidence is the actual recipient action and native directional consequences',val(c,'select source_id from claim_evidence where id=?',(eid,))==val(c,'select id from interaction_actions where interaction_id=? and actor_id=? and action_type=?',(i,r['target'],expected)) and set(tuple(x) for x in c.execute("select source_actor_id,target_actor_id from relationship_history where source_kind='interaction' and source_id=?",(i,)))=={(r['actor'],r['target']),(r['target'],r['actor'])})
   check(f'Contact {i} only participants have evidence and accepted event belief',set(x[0] for x in c.execute('select actor_id from actor_evidence_access where evidence_id=?',(eid,)))=={r['actor'],r['target']} and set(x[0] for x in c.execute("select actor_id from actor_beliefs where claim_id=? and stance='accepts'",(cid,)))=={r['actor'],r['target']})
   m=json.loads(val(c,'select moodlet from story_appraisals where interaction=?',(i,)));learn=json.loads(val(c,'select learning from story_appraisals where interaction=?',(i,)))
   check(f'Contact {i} upstream appraises and learns from actual valence',m['label']==('gratitude' if expected=='accept' else 'resentment') and (m['dp']>0)==(expected=='accept') and (learn['prediction']>.5)==(expected=='accept'))
  check('Aevum later decisions consume same learned memory and mood',any(json.loads(r[0])['social_context']['learned_preference']!=0 and json.loads(r[0])['social_context']['own_pad'][0]<0 for r in c.execute("select decision from sched_actions where id like 'story:%'")))
  check('Maxim memory persisted with validated hash',all(sha(m)==h for m,h in c.execute('select memory,sha256 from explore_memory')) and s.learning_bias(c,142)!=0 and s.learning_bias(c,645)!=0)
  cue=next(x for x in s.visible_cues(c,142) if x['interaction']==rejected['interaction'])
  check('Talktown observed signal is qualified, not private motive',cue['type']=='possible_asymmetric_attitude' and 'does not establish' in cue['text'] and 'declined' in cue['text'])
  check('Uninvolved actor has no access to private reply',not s.visible_cues(c,87) and not any(x['interaction']==rejected['interaction'] for x in s.visible_cues(c,645)))
  check('Recipient sees own actual response, not Aven private feeling',next(x for x in s.visible_cues(c,141) if x['interaction']==rejected['interaction'])['type']=='observed_reply')
  packets=[json.loads(x[0]) for x in c.execute('select packet from story_packets')]
  check('100 native narrative packets, exactly five distinct newly delivered verified cues',len(packets)==100 and sum(len(z['new_cues']) for z in packets)==5==val(c,'select count(*) from story_deliveries') and all(x['text'] in p['narration'] for p in packets for x in p['new_cues']))
  check('Packets do not contain global dramatic index or reverse relationship data',all('story_patterns' not in dump(p) and 'own_trust' not in dump(p) and 'asymmetric_attitudes:' not in dump(p) for p in packets))
  for i in ('story:0','story:1','story:65','story:99','work:0'):
   check(i+' duplicate retry is exact no-op',s.step(c,i)==json.loads(val(c,'select result from sched_actions where id=?',(i,))) and digest(c)==final)
  s.scene(c,142);s.scene(c,141);check('Read-only scene views preserve exact entire DB',digest(c)==final)
  check('One Sim moodlets decay instead of permanently freezing affect',not s.mood(c,645)['moodlets'] and s.mood(c,142)['pad'][0]>0)
  check('SQLite integrity and reference constraints',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
 fresh=json.loads(subprocess.check_output([sys.executable,str(cli),'--sources',a.sources,'--db',a.db,'verify'],text=True))
 check('Fresh process restores exact canonical digest',fresh['digest']==final)
 for name,cmd in [('work.py',['run','--count','1','--prefix','bypass']),('scheduler.py',['run','--count','1','--prefix','bypass']),('loop.py',['run','bypass'])]:
  res=subprocess.run([sys.executable,str(cli.with_name(name)),'--sources',a.sources,'--db',a.db,*cmd],capture_output=True,text=True)
  with connect(a.db) as c:check('Obsolete '+name+' cannot mutate canonical campaign',res.returncode==2 and digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_story(c);h=digest(c)
   check('Recognized hidden pattern alone produces no visible cue',not s.visible_cues(c,142))
   c.execute('begin immediate')
   try:
    with patch.object(s,'packet',side_effect=RuntimeError('injected after native invitation')):s.step(c,'story:0')
    raise AssertionError('Did not inject failure')
   except RuntimeError as e:assert str(e)=='injected after native invitation'
   finally:c.rollback()
   check('Invitation, action, clock and derived index rollback together',digest(c)==h)
   c.execute('begin immediate');r=s.step(c,'story:0');game=gameplay_digest(c);c.rollback()
   check('Explicit rollback of actual invitation is exact',digest(c)==h and r['outcome']['status']=='invited')
   c.execute('begin immediate');r2=s.step(c,'story:0');c.commit()
   check('Actual invitation replay preserves receipt and gameplay state',r==r2 and gameplay_digest(c)==game)
   first=digest(c)
  crashcode='''import os,sys;sys.path.insert(0,sys.argv[1]);from loop import connect;from story import StoryScheduler;s=StoryScheduler(sys.argv[2]);c=connect(sys.argv[3]);c.execute("begin immediate");s.step(c,"crash");os._exit(77)'''
  run=subprocess.run([sys.executable,'-c',crashcode,str(cli.parent),a.sources,str(db)])
  with connect(db) as c:check('Process crash before commit recovers exact pending invitation and time',run.returncode==77 and digest(c)==first)
  # Isolated branch alters native relationship only for testing recognition lifecycle.
  with connect(db) as c:
   before=s.scene(c,142);rid='asymmetric_attitudes:142:141';oldr=row(c,'select * from relationships where actor_a_id=141 and actor_b_id=142');day=s.sim.current_day(c)
   c.execute('begin immediate')
   s.relationships.record_relationship_effect(c,141,142,day,source_kind='test_only',summary='Isolated test fixture',stance_delta=-oldr['stance'],trust_delta=-oldr['trust'],resentment_delta=-oldr['resentment']);change=s.refresh_patterns(c)
   check('Native attitude change resolves recognized pattern',val(c,'select status from story_patterns where id=?',(rid,))=='resolved' and change.get('resolved',0)>0)
   check('Private relationship change alone does not alter observer scene',s.scene(c,142)==before)
   now=row(c,'select * from relationships where actor_a_id=141 and actor_b_id=142')
   s.relationships.record_relationship_effect(c,141,142,day,source_kind='test_only',summary='Isolated restore',stance_delta=oldr['stance']-now['stance'],trust_delta=oldr['trust']-now['trust'],resentment_delta=oldr['resentment']-now['resentment']);change=s.refresh_patterns(c)
   check('Native restored attitude reopens same pattern identity',val(c,'select status from story_patterns where id=?',(rid,))=='active' and change.get('reopened',0)>0);c.rollback()
   check('Recognition lifecycle fixture never alters canonical or pending state',digest(c)==first)
  # Explicit disposable native fixtures exercise three recognizers absent in the live world.
  with connect(db) as c:
   c.execute('begin immediate');day=s.sim.current_day(c)
   x,y=458,193
   for a1,b1 in ((x,y),(y,x)):s.relationships.adjust_relationship(c,a1,b1,day,stance_delta=-200,trust_delta=-200)
   s.refresh_patterns(c)
   check('Sibling animosity predicate uses actual native kinship and directional edges',row(c,"select 1 from story_patterns where id='sibling_animosity:193:458' and status='active'"))
   targets=[r[0] for r in c.execute("select id from actors where actor_type='character' and status='active' and id!=? order by id limit 10",(x,))]
   for target in targets:s.relationships.adjust_relationship(c,x,target,day,stance_delta=-200,trust_delta=-200)
   s.refresh_patterns(c)
   check('Many-adverse-relationships predicate honors Talktown configured threshold',row(c,"select 1 from story_patterns where id='many_adverse_relationships:458' and status='active'"))
   from engine import civilian
   e1=civilian.create_enterprise(c,'Test seller one','shop',owner_actor_id=x,location_id=51)
   e2=civilian.create_enterprise(c,'Test seller two','shop',owner_actor_id=y,location_id=51)
   for e in (e1,e2):c.execute('insert into commercial_stock(enterprise_id,location_id,good_id,quantity,updated_day) values(?,51,2,1,?)',(e,day))
   s.refresh_patterns(c);rid='market_rivalry:193:458'
   check('Market rival recognition requires actual same-location same-good stock and hostile directions',row(c,"select 1 from story_patterns where id=? and status='active'",(rid,)))
   c.execute('update commercial_stock set quantity=0 where enterprise_id=?',(e2,));s.refresh_patterns(c)
   check('Market rivalry resolves when live competition disappears',val(c,'select status from story_patterns where id=?',(rid,))=='resolved')
   c.rollback();check('All test-only family and commercial fixtures roll back exactly',digest(c)==first)
  pending=Path(tmp)/'pending.db';backup(a.db,pending)
  with connect(pending) as c:
   item=row(c,"select x.*,i.response_due_day from story_contacts x join interactions i on i.id=x.interaction where i.status='pending'");assert item
   check('Pending invitation survives checkpoint restore without premature evidence',item['claim'] is None and item['reply_tick'] is None and not row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
  subprocess.run([sys.executable,str(cli),'--sources',a.sources,'--db',str(pending),'run','--count','24','--prefix','continued'],check=True,stdout=subprocess.DEVNULL)
  with connect(pending) as c:
   s.verify_full(c)
   check('Pending native invitation resolves normally after fresh process continuation',val(c,'select status from interactions where id=?',(item['interaction'],)) in ('accepted','rejected') and row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
  cancel=Path(tmp)/'cancel.db';backup(a.db,cancel)
  with connect(cancel) as c:
   c.execute('begin immediate');other=val(c,'select id from locations where id!=(select current_location_id from actors where id=?) order by id limit 1',(item['target'],));c.execute('update actors set current_location_id=? where id=?',(other,item['target']));c.commit()
   for k in range(40):
    c.execute('begin immediate');s.step(c,f'cancel:{k}');c.commit()
    if val(c,'select status from interactions where id=?',(item['interaction'],))!='pending':break
   s.verify_full(c)
   check('Undeliverable local invitation cancels without fake refusal, belief or learning',val(c,'select status from interactions where id=?',(item['interaction'],))=='cancelled' and val(c,'select claim from story_contacts where interaction=?',(item['interaction'],)) is None and not row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
  priv=Path(tmp)/'privacy.db';backup(a.db,priv)
  with connect(priv) as c:
   before=s.scene(c,142);c.execute('begin immediate');c.execute('delete from actor_evidence_access where actor_id=? and evidence_id=?',(142,rejected['evidence']));check('Even involved actor cue requires available evidence',not any(x['interaction']==rejected['interaction'] for x in s.visible_cues(c,142)));c.rollback()
   check('Evidence isolation test does not modify saved scene',s.scene(c,142)==before)
 with connect(a.db) as c:check('Canonical campaign remains exact after all test branches',digest(c)==final)
 report={'passed':len(tests),'tests':tests,'parent_digest':parent,'canonical_digest':final,'elapsed_seconds':round(time.perf_counter()-start,3),'summary':summary,'actions':actions}
 Path(a.results).write_text(json.dumps(report,indent=2,sort_keys=True));print('ALL',len(tests),'CHECKS PASSED',flush=True)
if __name__=='__main__':main()
