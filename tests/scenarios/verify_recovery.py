"""Shared historical recovery verification; only use trusted runners and fixtures."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.state import backup, sha, checkpoint_snapshot, record_integration_receipt, persist_checkpoint_payload, verify_checkpoint, database_digest
from rpg_world.characters import restore_memory,observe_result
from rpg_world.economy import dispatch_trade
from contextlib import closing
import os
import time
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys


def digest(path, trailing_newline=False):
    return database_digest(path,trailing_newline=trailing_newline)


def copy_db(source, target):
    backup(source, target)


def verify(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    db = out / 'recovered.db'
    legacy_init = args.profile in ('feed', 'feedback')
    reserve = args.profile == 'reserve'
    def hash_db(path):
        return digest(path, reserve)
    def run(path, *extra, expected=0):
        result = subprocess.run([sys.executable, str(args.runner.resolve()), str(path), *extra], cwd=out)
        if result.returncode != expected:
            raise RuntimeError(f'Expected exit {expected}, got {result.returncode}')
    reference = args.reference
    if args.profile == 'feedback':
        reference = out / 'continuous.db'
        run(reference, 'init')
    if reference is None:
        raise ValueError('Reference database required for this profile')
    before = hash_db(args.base)
    if not legacy_init:
        copy_db(args.base, db)
    run(db, *(['init', 'crash'] if legacy_init else ['crash']), expected=76 if reserve else 77)
    rollback = hash_db(db) == before
    assert rollback, 'rollback differs from base'
    run(db)
    after = hash_db(db)
    same = after == hash_db(reference)
    run(db)
    duplicate = hash_db(db) == after
    result = dict(rollback=rollback, full_sql_equal=same, duplicate=duplicate, hash_a=hash_db(reference), hash_b=after)
    if args.profile in ('306', '307'):
        assert same and duplicate
        if args.restore is None:
            raise ValueError('Restore runner required')
        subprocess.run([sys.executable, str(args.restore.resolve()), str(db)], cwd=out, check=True)
        result['restoration'] = json.loads(args.restore_json.read_text())
    if reserve:
        assert duplicate
    (out / 'verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    # Older probes merely reported some mismatches; never qualify those as passes.
    return 0 if same and duplicate else 1


def checkpoint_write(c,mode):
    c.execute('begin immediate')
    record_integration_receipt(c,'test:294',294,'validated checkpoint')
    if mode=='crash1':os._exit(71)
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    s['receipt']='test:294'
    persist_checkpoint_payload(c,s,checkpoint_id=1)
    if mode=='crash2':os._exit(72)
    c.commit()


def setup_trade(c,civilian,agriculture,merchant):
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    s=json.loads(raw);loc=s['location']
    seller=civilian.create_enterprise(c,'Integration grain supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=645)
    buyer=civilian.create_enterprise(c,'Integration grain buyer','merchant_house',location_id=loc,cash=16,owner_actor_id=142)
    stock=agriculture._stock_upsert(c,seller,loc,2,20,d)
    offer=merchant.create_trade_offer(c,seller,stock,20,2)
    s['trade_fixture']=[seller,buyer,offer]
    persist_checkpoint_payload(c,s,checkpoint_id=1)


def trade_write(c,mode,simulation,merchant,NAc,Valence,out):
    c.execute('begin immediate')
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    _,buyer,offer=s['trade_fixture']
    record_integration_receipt(c,'purchase:294',d,'purchase')
    cid=dispatch_trade(c,merchant,buyer,offer,2,require_fulfilled=False)
    if mode=='trade':os._exit(71)
    n=restore_memory(NAc,(blob,sha(blob)),out/'input.json')
    v=observe_result(n,'purchase:294','fulfilled',Valence.POSITIVE).predicted_value
    n.save(str(out/'output.json'),overwrite=True)
    blob=(out/'output.json').read_bytes()
    s['purchase']={'contract':cid,'expectation':v}
    persist_checkpoint_payload(c,s,memory=blob,checkpoint_id=1)
    if mode=='memory':os._exit(72)
    c.commit()


def trade_snapshot(c,simulation):
    d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone()
    assert d==simulation.current_day(c) and sha(blob)==h
    a,b,o=json.loads(raw)['trade_fixture']
    # Historical snapshot used coalesce on empty stock rows.
    stock=[c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0] for x in (a,b)]
    return dict(day=d,cash=[c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0] for x in (a,b)],stock=stock,
        contracts=c.execute('select count(*) from merchant_trade_contracts where offer_id=?',(o,)).fetchone()[0],
        receipts=c.execute("select count(*) from integration_receipts where event_key='purchase:294'").fetchone()[0],
        payload_hash=sha(raw),memory_hash=h,integrity=c.execute('pragma integrity_check').fetchone()[0],
        fk=len(c.execute('pragma foreign_key_check').fetchall()))


def verify_atomic(args):
    """Historical two-stage process-crash and duplicate-key probes."""
    out=args.output.resolve();dest=out/'world.db';native=args.profile=='native-atomic'
    previous=os.environ.get('CAERNESS_DB_PATH')
    if native:
        sys.path[:0]=[str(x.resolve(strict=True)) for x in args.source]
        from engine import db,simulation,merchant,civilian,agriculture
        from maxim.decisions.nac import NAc,Valence
        os.environ['CAERNESS_DB_PATH']=str(dest)
    try:
        if args.child_mode:
            assert dest.is_file()
            if native:
                with closing(db.connect()) as c:trade_write(c,args.child_mode,simulation,merchant,NAc,Valence,out)
            else:
                with closing(sqlite3.connect(dest)) as c:checkpoint_write(c,args.child_mode)
            return 0
        started=time.monotonic()
        out.mkdir(parents=True,exist_ok=False);backup(args.base,dest)
        if native:
            with closing(db.connect()) as c,c:
                c.execute('begin immediate');setup_trade(c,civilian,agriculture,merchant)
            def snapshot():
                with closing(db.connect()) as c:return trade_snapshot(c,simulation)
            modes=('trade','memory','commit','commit')
        else:
            with closing(sqlite3.connect(dest)) as c,c:
                c.execute('create table integration_receipts(event_key text primary key, day integer not null, result text not null)')
            def snapshot():
                with closing(sqlite3.connect(dest.resolve().as_uri()+'?mode=ro',uri=True)) as c:return checkpoint_snapshot(c,142)
            modes=('crash1','crash2','commit','commit')
        base=snapshot();cases=[]
        common=[sys.executable,__file__,args.profile,'--base',str(args.base.resolve()),'--output',str(out)]
        for source in args.source:common.extend(['--source',str(source.resolve())])
        for mode in modes:
            ret=subprocess.run([*common,'--child-mode',mode],capture_output=True,text=True)
            state=snapshot()
            case=dict(mode=mode,exit=ret.returncode,state=state)
            if native:case['stderr']=ret.stderr
            cases.append(case);print(mode,ret.returncode,state,flush=True)
        assert [x['exit'] for x in cases[:3]]==[71,72,0]
        assert cases[0]['state']==cases[1]['state']==base
        committed=cases[2]['state']
        if native:
            assert committed['cash']==[4,12] and committed['stock']==[18,2]
            assert committed['contracts']==1 and committed['receipts']==1
        else:assert committed['receipt']==1
        assert cases[3]['exit']!=0 and cases[3]['state']==committed
        assert all(x['state']['integrity']=='ok' and x['state']['fk']==0 for x in cases)
        result=dict(baseline=base,cases=cases)
        if native:
            with closing(db.connect()) as c:
                _,_,blob=verify_checkpoint(c,simulation.current_day(c))
                n=restore_memory(NAc,(blob,sha(blob)),out/'restored.json')
                assert abs(n.get_links_for_event('purchase:294')[0].predicted_value-.57)<1e-9
            result['reload']=True
        else:
            import resource
            result.update(seconds=time.monotonic()-started,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        (out/'results.json').write_text(json.dumps(result,indent=2))
        return 0
    finally:
        if native:
            if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
            else:os.environ['CAERNESS_DB_PATH']=previous


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile', choices=['feed', 'feedback', '306', '307', 'reserve', 'checkpoint-atomic', 'native-atomic'])
    for name in ('base', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('reference', 'restore', 'restore-json', 'runner'):
        p.add_argument('--' + name, type=Path)
    p.add_argument('--source',type=Path,action='append',default=[],help='Trusted upstream import directory')
    p.add_argument('--child-mode',choices=['crash1','crash2','trade','memory','commit'],help=argparse.SUPPRESS)
    args = p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if args.profile in ('checkpoint-atomic','native-atomic'):
        if args.profile=='native-atomic' and not args.source:p.error('--source required')
        allowed=('trade','memory','commit') if args.profile=='native-atomic' else ('crash1','crash2','commit')
        if args.child_mode and args.child_mode not in allowed:p.error('Wrong child mode for profile')
        return verify_atomic(args)
    if args.child_mode:p.error('Atomic profile required')
    if args.runner is None:p.error('--runner required')
    if args.profile in ('306', '307') and (args.restore is None or args.restore_json is None):
        p.error('restore and restore-json required')
    return verify(args)


if __name__ == '__main__':
    sys.exit(main())
