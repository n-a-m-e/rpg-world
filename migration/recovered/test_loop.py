"""Rebuild a campaign from its available saved database; use copied native tables."""
import argparse,json,subprocess,sys,time
from pathlib import Path
from loop import Loop,backup,connect,digest,integrity,val,row,dump

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--sources',required=True);ap.add_argument('--base',required=True);ap.add_argument('--db',required=True);ap.add_argument('--results',required=True);args=ap.parse_args()
    start=time.perf_counter();L=Loop(args.sources);backup(args.base,args.db)
    tests=[];results=[]
    with connect(args.db) as c:
        site=L.init(c);integrity(c)
        parent=val(c,'select parent_location_id from locations where id=?',(site,))
        def count(t,run):return val(c,f'select count(*) from {t} where run=?',(run,))
        def run(name,**kwargs):return L.run(c,name,142,645,site,**kwargs)
        def check(name,condition):
            assert condition,name;tests.append(name)
        # Transaction rollback of an entire 12-stage cycle, deterministic replay and idempotence.
        h0=digest(c);c.execute('begin immediate')
        a=run('first',dc=12);trial=digest(c);c.rollback()
        check('whole-loop rollback restores exact logical database',digest(c)==h0)
        c.execute('begin immediate');b=run('first',dc=12);check('whole-loop replay is deterministic',a==b and digest(c)==trial);c.commit()
        check('correct reported coordinates verified on site',b['status']=='confirmed' and b['reported']==b['actual'] and b['check']['location']==site);results.append(b)
        h=digest(c);check('duplicate request is a no-op',run('first',dc=12)==b and digest(c)==h);c.commit()
        try:run('first',dc=1)
        except ValueError:tests.append('same ID with conflicting inputs refused')
        else:raise AssertionError('conflicting duplicate accepted')
        # Actual Loom failure, then retry exact original objective.
        c.execute('begin immediate');bad=run('second',skill=1,dc=12);c.commit();results.append(bad)
        check('failed check leaves existing objective pending',bad['status']=='challenge_failed' and val(c,'select status from explore_objectives where id=?',(bad['objective'],))=='pending')
        check('failed check creates no verification knowledge or learning',count('explore_learning','second')==0 and val(c,"select count(*) from explore_visits where run='second' and kind='verification'")==0)
        reports=val(c,'select count(*) from explore_reports')
        c.execute('begin immediate');corrected=L.retry(c,'second-retry',bad['objective'],dc=1);c.commit();results.append(corrected)
        check('retry resolves identical persisted objective without new report',corrected['objective']==bad['objective'] and val(c,'select count(*) from explore_reports')==reports)
        check('false map corrected by direct evidence',corrected['status']=='contradicted' and corrected['reported']!=corrected['actual'] and corrected['belief']['stance']=='rejects')
        check('negative source feedback lowers source value',corrected['source_value']<b['source_value'])
        h=digest(c);check('retry replay is a no-op',L.retry(c,'second-retry',bad['objective'],dc=1)==corrected and digest(c)==h);c.commit()
        c.execute('begin immediate');third=run('third',dc=1);c.commit();results.append(third)
        check('learned source value used by next transmission',third['previous_source_value']==corrected['source_value'] and third['report_confidence']<.25+.7*b['source_value'])
        check('positive source feedback raises source value',third['source_value']>corrected['source_value'])
        c.execute('begin immediate');blocked=run('blocked',close=True,dc=1);c.commit();results.append(blocked)
        check('access revalidated after journey planning',blocked['status']=='access_blocked' and count('explore_checks','blocked')==0 and count('explore_learning','blocked')==0)
        c.execute('begin immediate');reopened=L.retry(c,'reopened',blocked['objective'],dc=1);c.commit();results.append(reopened)
        check('blocked objective resumes when access restored',reopened['status']=='confirmed' and reopened['objective']==blocked['objective'])
        c.execute('begin immediate');deferred=run('deferred',rest=True);c.commit();results.append(deferred)
        check('Aevum can choose competing needs',deferred['status']=='deferred' and deferred['selected']=='rest' and count('explore_checks','deferred')==0)
        # Separate counters and actor knowledge do not leak on failed paths.
        h=digest(c);c.execute('begin immediate');private=run('private',target=2,dc=1);check('staff-only room access blocks source navigation',private['status']=='source_blocked');c.rollback();check('private access test rolled back',digest(c)==h)
        h=digest(c);c.execute('begin immediate');c.execute("update locations set notes=json_set(notes,'$.rooms[0].x',99) where id=?",(site,))
        try:run('stale',dc=1)
        except ValueError as e:check('stale layout is rejected',str(e).startswith('World layout changed'))
        else:raise AssertionError('stale layout accepted')
        c.rollback();check('layout mutation rollback exact',digest(c)==h)
        # No restaging of maps or truth for uninvolved actors.
        check('uninvolved actor no firsthand observations',val(c,'select count(*) from explore_visits where actor=140')==0)
        check('uninvolved actor no report evidence',val(c,'select count(*) from actor_evidence_access where actor_id=140 and evidence_id in (select id from claim_evidence where claim_id in (select claim from explore_reports))')==0)
        check('source and recipient physically return to parent location',all(val(c,'select current_location_id from actors where id=?',(a,))==parent for a in (142,645)))
        integrity(c);tests.append('SQLite integrity and foreign keys passed')
        final=digest(c);counts={t:val(c,f'select count(*) from {t}') for t in ['explore_runs','explore_stages','explore_rooms','explore_objects','explore_maps','explore_reports','explore_objectives','explore_checks','explore_learning','explore_visits']}
        remaining=[dict(r) for r in c.execute("select id,status from explore_objectives where status='pending'")]
    fresh=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('loop.py')),'--sources',args.sources,'--db',args.db,'verify'],text=True))
    assert fresh['digest']==final;tests.append('fresh-process reload has exact logical database digest')
    output=dict(tests=tests,results=results,counts=counts,pending_objectives=remaining,digest=final,seconds=round(time.perf_counter()-start,2),database_bytes=Path(args.db).stat().st_size,base='caerness.db (older saved native campaign, not day-313 checkpoint)')
    Path(args.results).write_text(json.dumps(output,indent=2));print(json.dumps(output,indent=2))
if __name__=='__main__':main()
