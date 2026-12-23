"""Regression and failure-path checks for the canonical continuation."""
import argparse,collections,json,math,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
from loop import backup,connect,data,digest,dump,row,val
from news import NewsScheduler,PARENT
def main():
 p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--base',required=True);p.add_argument('--db',required=True);p.add_argument('--results',required=True);a=p.parse_args()
 s=NewsScheduler(a.sources);tests=[];start=time.monotonic()
 def check(name,x):
  assert x,name
  tests.append(name);print('PASS',name,flush=True)
 with connect(a.base) as b,connect(a.db) as c:
  parent=digest(b);final=digest(c);summary=s.summary_news(c);s.verify_full(c)
  check('Exact preceding checkpoint retained',parent==PARENT==summary['news_parent'])
  for tab in ['sched_actions','story_packets','explore_runs','explore_stages','explore_visits','explore_maps','explore_reports','explore_checks','explore_learning','supply_orders','supply_aid','sched_economy_journal']:
   # Some previously pending supply orders can complete; this parent has only allocated ones.
   rows=b.execute('select * from '+tab).fetchall()
   columns=[q[1] for q in b.execute('pragma table_info('+tab+')')];pk=[q[1] for q in b.execute('pragma table_info('+tab+')') if q[5]]
   check('All prior '+tab+' rows preserved',all(tuple(row(c,'select * from '+tab+' where '+' and '.join(k+' is ?' for k in pk),tuple(r[k] for k in pk)) or ())==tuple(r) for r in rows))
  actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'diffusion:%' order by tick_before")]
  check('140 subsequent scheduler actions, contiguous shared clock',len(actions)==140 and actions[0]['tick_before']==s.clock(b) and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.sim.current_day(c)==s.clock(c)//48)
  check('Exactly one persisted native story packet per new action',val(c,'select count(*) from story_packets')-val(b,'select count(*) from story_packets')==len(actions))
  origins=c.execute('select * from news_origins order by origin_tick').fetchall()
  check('Historical facts anchored in actual fulfilled native production and wage transfer',len(origins)>=9 and all(val(c,'select status from craft_production_orders where id=(select order_id from work_jobs where contract=?)',(o['contract'],))=='completed' and val(c,'select transfer_kind from commercial_cash_transfers where id=?',(o['transfer'],))=='delivery_and_wage' and val(c,'select actor from sched_actions where id=?',(o['action'],))==o['actor'] and val(c,'select source_id from claim_evidence where id=?',(o['evidence'],))==o['transfer'] for o in origins))
  check('Earlier work knowledge was acquired at installation, not backdated',all(val(c,'select received_day from actor_evidence_access where actor_id=? and evidence_id=?',(o['actor'],o['evidence']))>=s.clock(b)//48 for o in origins))
  relays=c.execute('select n.*,e.reliability,e.metadata_json,b.confidence,b.stance from news_access n join claim_evidence e on e.id=n.evidence join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim where n.hop>0 order by n.tick,n.claim').fetchall()
  check('Native accepted conversation required for every testimony',len(relays)>=3 and all(row(c,"select 1 from news_contacts n join interactions i on i.id=n.interaction join interaction_actions p on p.id=n.proof where n.interaction=? and i.status='accepted' and p.action_type='accept' and p.actor_id=n.target and p.interaction_id=i.id",(r['interaction'],)) for r in relays))
  check('Same identity and actual intermediate source retained, not synthetic independent origins',any(r['hop']>=2 for r in relays) and all(json.loads(r['metadata_json'])['information_id']=='work_info:'+val(c,'select contract from news_origins where claim=?',(r['claim'],)) and val(c,'select holder from news_access where evidence=?',(r['parent_evidence'],))==r['source'] for r in relays))
  check('Original Playing God attenuation applied exactly with recipient-to-sender trust',all(abs(r['reliability']-s.info._testimony_reliability(json.loads(r['metadata_json'])['source_confidence'],val(c,'select reliability from claim_evidence where id=?',(r['parent_evidence'],)),json.loads(r['metadata_json'])['relationship']))<1e-8 and r['reliability']<val(c,'select reliability from claim_evidence where id=?',(r['parent_evidence'],)) for r in relays))
  check('No duplicate grant or confidence laundering through cycles',not c.execute('select n.claim,n.holder,count(*) from news_access n group by n.claim,n.holder having count(*)>1').fetchall() and not c.execute('select n.claim,n.holder from news_access n join actor_evidence_access x on x.actor_id=n.holder join claim_evidence e on e.id=x.evidence_id and e.claim_id=n.claim group by n.claim,n.holder having count(*)!=1').fetchall())
  check('Native evidence access and individual beliefs are the only current belief store',all(row(c,'select 1 from actor_evidence_access where actor_id=? and evidence_id=?',(r['holder'],r['evidence'])) and r['stance'] in ['accepts','uncertain','rejects'] for r in relays) and not c.execute('select 1 from actor_evidence_access a join claim_evidence e on e.id=a.evidence_id join news_origins o on o.claim=e.claim_id left join news_access n on n.evidence=a.evidence_id and n.holder=a.actor_id where n.claim is null').fetchall())
  check('Diffusion snapshot is the upstream read-only projection, with shared origin and actual two-hop reach',any(x['max_hops_from_origin']>=2 and x['reached_agent_count']>=3 for x in summary['diffusion']) and digest(c)==final)
  check('Receipt age measured from original event, not recollection or repeat',all(0<=r['tick']//48-val(c,'select origin_tick from news_origins where claim=?',(r['claim'],))//48<=s.info.MAX_TESTIMONY_AGE_DAYS for r in relays))
  check('At least one received report flowed into native story narration',val(c,'select count(*) from news_deliveries')>=1 and all(any(v['claim']==r['claim'] and 'not a guarantee' in v['text'] for v in data(c,'select packet from story_packets where action=?',(r['action'],))['news_cues']) for r in c.execute('select * from news_deliveries')))
  check('Non-participants cannot see globally known reports',all(not s.scene(c,a)['visible_work_reports'] for a in [141,646] if row(c,'select 1 from actors where id=?',(a,)) and not row(c,'select 1 from news_access where holder=?',(a,))))
  check('Maxim learns from resolved accepted conversation, not unsupported testimony',val(c,"select count(*) from sched_learning where signature='news:exchange'")>=3 and all(row(c,'select 1 from sched_learning where action=? and actor=? and signature=?',(q['action'],q['actor'],'news:exchange')) for q in c.execute("select n.* from news_contacts n join interactions i on i.id=n.interaction where i.status='accepted'")))
  decisions=[json.loads(r[0]) for r in c.execute("select decision from sched_actions where id like 'diffusion:%'")]
  check('Learned social preference is actually applied to later candidate scores',any(d['news_context']['learned_exchange_bias']>0 and d['news_context']['candidates'] for d in decisions))
  work=[d for d in decisions if d['news_context']['work_bonus']>0]
  check('Historical report actually influences an eligible funded work decision',len(work)>0 and any(d['selected'].startswith('work:start:') for d in work))
  check('Work advice never invents eligibility or cash',all(d['news_context']['work_reports'] and any(k.startswith('work:start:') for k in d['scores']) and d.get('work') for d in work))
  counts=collections.Counter(x['selected'].split(':')[0] for x in actions)
  meals=[x for x in actions if x['selected']=='meal' and x['outcome']['status']=='completed'];paid=[x for x in actions if x['selected'].startswith('work:deliver:') and x['outcome']['status']=='completed']
  check('Existing paid work, physical production, hunger and meals continue',bool(meals and paid) and all(o['origin_tick']>=s.clock(b) for o in origins if o['action'].startswith('diffusion:')))
  check('Read-only view, current diffusion and old/new idempotent retries',s.step(c,actions[0]['id'])==actions[0] and s.step(c,actions[-1]['id'])==actions[-1] and digest(c)==final)
  check('SQLite integrity and foreign keys',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
  # Duplicate and access revocation tests run transactionally and never modify the delivered state.
  r=next(x for x in relays if x['hop']>=2);q=row(c,'select * from news_contacts where interaction=?',(r['interaction'],))
  c.execute('begin immediate')
  assert s.transmit(c,r['source'],r['holder'],r,r['interaction'],q['proof']) is None
  check('Attempted repeat of same information does not add evidence or change confidence',digest(c)==final)
  c.execute('delete from actor_evidence_access where actor_id=? and evidence_id=?',(r['holder'],r['evidence']))
  s.api.belief.recompute_actor_belief(c,r['holder'],r['claim'],day=s.clock(c)//48)
  check('Revoked native access removes report from current narration and ability to relay',not any(v['claim']==r['claim'] for v in s.known(c,r['holder'])) and not any(v['claim']==r['claim'] for v in s.scene(c,r['holder'])['visible_work_reports']))
  c.rollback();check('Revocation branch leaves canonical database byte-equivalent logically',digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_news(c);h=digest(c)
   check('Install grants only origin actor access, no historical omniscience',val(c,'select count(*) from news_origins')==8 and val(c,'select count(*) from news_access')==8 and not row(c,'select 1 from news_access where holder!=source or hop>0'))
   original=s.interactions.create_interaction
   def fail(*args,**kw):original(*args,**kw);raise RuntimeError('injected after native contact')
   c.execute('begin immediate')
   try:
    with patch.object(s.interactions,'create_interaction',fail):s.step(c,'retry:0')
    raise AssertionError('injection did not run')
   except RuntimeError as exc:assert str(exc)=='injected after native contact'
   finally:c.rollback()
   check('Native contact creation failure rolls back receipt, interaction, belief and shared clock',digest(c)==h)
   c.execute('begin immediate');r=s.step(c,'retry:0');c.commit()
   check('Successful retry creates exactly one pending actual interaction',r['selected'].startswith('news:exchange:') and val(c,'select count(*) from news_contacts')==1 and val(c,'select count(*) from news_access where hop>0')==0)
   before=digest(c);q=row(c,'select * from news_contacts')
  # Restore while pending in fresh process and resolve normally.
  resumed=Path(tmp)/'resume.db';backup(db,resumed)
  cli=Path(__file__).with_name('news.py')
  subprocess.run([sys.executable,str(cli),'--sources',a.sources,'--db',str(resumed),'run','--count','26','--prefix','resume'],check=True,stdout=subprocess.DEVNULL)
  with connect(resumed) as c:
   check('Fresh process resumes pending conversation and native testimony',row(c,'select 1 from news_contacts where interaction=? and reply_tick is not null',(q['interaction'],)) and row(c,'select 1 from news_access where interaction=?',(q['interaction'],)))
  with connect(db) as c:
   # Isolated counterfactual: recipient is in a different actual native settlement at delivery.
   # Use a temporary native actor position, restore before checking branch; no canonical edits.
   c.execute('begin immediate')
   loc=val(c,'select current_location_id from actors where id=?',(q['target'],));other=val(c,'select min(id) from locations where id!=?',(loc,))
   c.execute('update actors set current_location_id=? where id=?',(other,q['target']))
   s.advance(c,48-(s.clock(c)%48))
   check('Undeliverable contact cancels without native testimony or learning',val(c,'select status from interactions where id=?',(q['interaction'],))=='cancelled' and not row(c,'select 1 from news_access where interaction=?',(q['interaction'],)) and val(c,'select learning from news_contacts where interaction=?',(q['interaction'],)) is None)
   c.rollback();check('Cancellation counterfactual rolls back all changes',digest(c)==before)
 fresh=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('news.py')),'--sources',a.sources,'--db',a.db,'verify'],text=True))
 check('Fresh verifier restores identical entire campaign',fresh['digest']==final)
 with connect(a.db) as c:check('All tests and counterfactuals leave canonical checkpoint untouched',digest(c)==final)
 out={'passed':len(tests),'tests':tests,'parent_digest':parent,'canonical_digest':final,'elapsed_seconds':round(time.monotonic()-start,3),'actions':actions,'summary':summary,'meals':len(meals),'new_paid_jobs':len(paid),'action_counts':dict(counts),'work_decisions_using_reports':len(work)}
 Path(a.results).write_text(json.dumps(out,indent=2,sort_keys=True));print('ALL',len(tests),'CHECKS PASSED',flush=True)
if __name__=='__main__':main()
