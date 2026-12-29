"""Receipt-gated historical exploration and purchase learning profiles."""
import argparse,json,sys,tempfile,subprocess
from pathlib import Path
from contextlib import closing
import sqlite3
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup,digest,sha
from rpg_world.characters import restore_memory,persist_memory,observe_memory_snapshot


def learn(c,receipt,profile,NAc,Valence):
    row=c.execute('select day,result from integration_receipts where event_key=?',(receipt,)).fetchone()
    expected={'exploration':'exploration','purchase':'purchase'}[profile]
    if not row or row[1]!=expected:
        raise ValueError('unsupported or uncommitted outcome')
    payload=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    if profile=='exploration':
        x=payload['access_roundtrip']; tick=x['tick_after']
        assert receipt==f"access-roundtrip:{x['tick_before']}" and tick//48==row[0] and x['path'] and x['return_path']
        actor=x['actor']; key=f"exploration:site:{x['site']}"; outcome='roundtrip_completed'
    else:
        x=payload['scarcity_purchase']; tick=x['tick']; print('source',x)
        if receipt!=f'scarcity-purchase:{tick-1}': raise ValueError('unmapped receipt')
        key='procurement:food'; outcome='purchase_completed'
    if c.execute('select 1 from integration_learning where receipt=?',(receipt,)).fetchone(): return False
    if profile=='purchase':
        actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0]
    old=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(actor,)).fetchone()
    if profile=='purchase' and old is None: raise ValueError('missing purchase memory')
    with tempfile.TemporaryDirectory() as tmp:
        m=Path(tmp)/'memory.json'; n=restore_memory(NAc,old,m)
        clock=tick*1800 if profile=='exploration' else json.loads(old[0])['saved_at']
        if old and profile=='exploration': clock=max(clock,json.loads(old[0])['saved_at'])
        v=observe_memory_snapshot(n,m,clock,event_type='tool',signature=key,outcome=outcome,
                                  valence=Valence.POSITIVE,delay=0.).predicted_value
        blob=m.read_bytes()
        if profile=='exploration':
            z=NAc(); z.load(str(m),apply_decay=False); assert z.get_links_for_event(key)[0].predicted_value==v
    h=persist_memory(c,actor,blob,historical=True,mode='upsert' if profile=='exploration' else 'update')
    c.execute('insert into integration_learning values(?,?,?,?,?)',(receipt,actor,tick,v,h)); return True


def run(profile,source,dest,restore,NAc,Valence):
    backup(source,dest)
    with closing(sqlite3.connect(dest)) as c, c:
        if profile=='purchase':
            c.execute('create table integration_learning(receipt text primary key references integration_receipts(event_key),actor integer references actors(id),source_tick integer,expectation real,memory_hash text)'); c.commit()
            key='scarcity-purchase:15034'
        else:
            c.execute('pragma foreign_keys=on'); key='access-roundtrip:15042'
        before=digest(c); c.execute('begin immediate'); assert learn(c,key,profile,NAc,Valence); trial=digest(c); c.rollback(); assert digest(c)==before
        c.execute('begin immediate'); assert learn(c,key,profile,NAc,Valence); assert digest(c)==trial; c.commit()
        after=digest(c); assert not learn(c,key,profile,NAc,Valence); assert digest(c)==after
        if profile=='exploration':
            try: learn(c,'missing',profile,NAc,Valence)
            except ValueError: pass
            else: raise AssertionError('accepted missing receipt')
            assert digest(c)==after; print('clock',c.execute('select * from integration_clock').fetchall())
        print('learning',c.execute('select * from integration_learning').fetchall()); assert c.execute('pragma integrity_check').fetchone()[0]=='ok'; assert not c.execute('pragma foreign_key_check').fetchall()
    subprocess.run([sys.executable,str(restore),str(dest)],check=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('profile',choices=['exploration','purchase']); p.add_argument('source',type=Path); p.add_argument('destination',type=Path); p.add_argument('--maxim-src',required=True,type=Path); p.add_argument('--restore',required=True,type=Path); a=p.parse_args()
    sys.path.insert(0,str(a.maxim_src)); from maxim.decisions.nac import NAc,Valence
    run(a.profile,a.source,a.destination,a.restore,NAc,Valence)
