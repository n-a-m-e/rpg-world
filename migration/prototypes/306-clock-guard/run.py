import sqlite3,json,hashlib,sys
from pathlib import Path
p=Path(__file__).parent;r=p.parent
src=r/'unified_306_recovery/recovered.db';dest=p/'world.db'
sha=lambda x:hashlib.sha256(x).hexdigest()
with sqlite3.connect(src) as a,sqlite3.connect(dest) as b:a.backup(b)
with sqlite3.connect(dest) as c:
 d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);tick=c.execute('select tick from integration_aevum').fetchone()[0];assert tick==s['current_projection']['action_tick'];print(json.dumps(s['current_projection'],indent=2))
 c.execute('begin immediate');c.execute('create table if not exists integration_clock(id integer primary key check(id=1), tick integer not null, day integer not null check(day=tick/48))');c.execute('insert into integration_clock values(1,?,?)',(tick,d));c.execute('create trigger clock_no_reverse before update on integration_clock when new.tick<old.tick begin select raise(abort,\'clock reversal\'); end');c.execute('create trigger aevum_clock_guard before update of tick on integration_aevum when new.tick != (select tick from integration_clock where id=1) begin select raise(abort,\'clock mismatch\'); end');c.commit()
 before=sha('\n'.join(c.iterdump()).encode());tests={}
 for name,sql in [('reverse','update integration_clock set tick=tick-1'),('wrong_day','update integration_clock set day=305'),('actor_clock_drift','update integration_aevum set tick=tick+1')]:
  try:c.execute(sql);raise AssertionError(name)
  except sqlite3.IntegrityError as e:tests[name]=str(e);c.rollback()
 assert before==sha('\n'.join(c.iterdump()).encode());assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();result={'day':d,'tick':tick,'rejected':tests,'unchanged_after_rejections':True,'sql_hash':before};(p/'results.json').write_text(json.dumps(result,indent=2));print(result)
