"""Information diffusion on the shared regional economy and story scheduler."""
from __future__ import annotations
from .upstream import source
from .economy import RegionalSupplyOperations
from .story import StoryScheduler

def witness_inference(api,content,tick,identity_verified=False):
    """Recovered witness inference rules; anonymous testimony is not identification."""
    world=api.build_demo_world()
    facts={'report':content,'unidentified':'Witness did not establish identity','followup':'Identity verification required','identified':'Identity verified','culprit':'Responsibility established'}
    world.facts={k:api.Fact(id=k,proposition=v,source='campaign') for k,v in facts.items()}
    world.inference_rules={'verify':api.FactInferenceRule(id='verify',premises={'report','unidentified'},conclusion='followup')}
    # Do not equate identification with responsibility, even though the old probe had that rule.
    world.player_known_facts={'report','identified' if identity_verified else 'unidentified'}
    return [e.fact_id for e in api.MysteryGraph.infer_events(world,world.player_id,tick)]


class EvidenceOperations:
    """Native Caerness claims and evidence; no separate objective truth store."""

    def publish_evidence(self,c,claim,evidence,actor,observation):
        eid=self.api.belief.add_claim_evidence(c,claim,**evidence)
        belief=self.api.belief.observe_claim(c,actor,claim,eid,**observation)
        return eid,belief

    def create_claim(self,c,key,statement,**metadata):
        return self.api.belief.ensure_claim(c,key,statement,**metadata)

    def record_reply(self,c,interaction,statement,source,participants,proof,status,day):
        B=self.api.belief
        cid=self.create_claim(c,f'story:reply:{interaction}',statement,subject_kind='actor',subject_id=source,created_day=day,source_kind='direct_interaction')
        eid=B.add_claim_evidence(c,cid,evidence_kind='direct_reply',summary=statement,source_id=proof,source_actor_id=source,polarity='supports',reliability=1,salience=.7,domain_key='social',available_from_day=day,metadata={'interaction':interaction,'outcome':status,'not_private_attitude':True})
        for person in participants:
            B.grant_evidence(c,person,eid,received_day=day,access_kind='direct_reply',weight=1)
            assert B.recompute_actor_belief(c,person,cid,day=day,reason='direct interaction reply').stance=='accepts'
        return cid,eid

class SupplyScheduler(RegionalSupplyOperations, StoryScheduler):
    """Preserve the original cooperative scheduler method order."""

import argparse,json,sys,tempfile
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
from .state import backup,connect,data,digest,dump,row,val,sha
from .story import attitude
PARENT='66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c'
KIND='completed_paid_work'
SCHEMA='''
create table news_config(id integer primary key check(id=1),parent text not null,installed_tick integer not null);
create table news_origins(contract text primary key references work_contracts(id),claim integer unique references information_claims(id),actor integer references actors(id),action text unique references sched_actions(id),origin_tick integer not null,transfer integer unique references commercial_cash_transfers(id),evidence integer unique references claim_evidence(id));
create table news_contacts(interaction integer primary key references interactions(id),action text unique references sched_actions(id),actor integer references actors(id),target integer references actors(id),invitation_tick integer not null,reply_tick integer,proof integer references interaction_actions(id),learning real);
create table news_access(claim integer references news_origins(claim),holder integer references actors(id),evidence integer unique references claim_evidence(id),source integer references actors(id),parent_evidence integer references news_access(evidence),hop integer not null check(hop>=0),tick integer not null,interaction integer references news_contacts(interaction),primary key(claim,holder));
create table news_deliveries(actor integer references actors(id),claim integer references news_origins(claim),action text references sched_actions(id),primary key(actor,claim));
'''
class NewsScheduler(SupplyScheduler):
    def __init__(self,sources):
        super().__init__(sources)
        sys.path.insert(0,str(source(self.sources,'The-Playing-God-*')/'src'))
        from playing_god.core import information,perception
        self.info=information;self.perception=perception
    def installed_news(self,c):return row(c,"select 1 from sqlite_master where name='news_config'") is not None
    def install_news(self,c):
        if self.installed_news(c):self.verify_full(c);return
        super().verify_full(c);h=digest(c);assert h==PARENT,'Unexpected parent'
        c.executescript('begin immediate;'+SCHEMA)
        c.execute('insert into news_config values(1,?,?)',(h,self.clock(c)))
        self.origins(c);self.verify_full(c);c.commit()
    def origins(self,c):
        day=self.sim.current_day(c);B=self.api.belief
        for j in c.execute("""select j.*,k.payload,o.completed_day,a.id delivery_action,a.result,a.tick_before
          from work_jobs j join work_contracts k on k.id=j.contract
          join craft_production_orders o on o.id=j.order_id
          join sched_actions a on json_extract(a.result,'$.outcome.contract')=j.contract
            and json_extract(a.result,'$.selected')='work:deliver:'||j.contract
            and json_extract(a.result,'$.outcome.status')='completed'
          where j.status='fulfilled' and not exists(select 1 from news_origins n where n.contract=j.contract)
          order by a.tick_before""").fetchall():
            a=j['actor'];k=json.loads(j['payload']);r=json.loads(j['result']);paid=r['outcome']['wages_paid'];when=k['closed_tick'];t=j['tick_before']
            x=row(c,"select * from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(j['contract'],))
            assert k['status']=='fulfilled' and x and x['amount']==paid==k['reward'] and x['day']==when==t//48 and j['completed_day']<=when
            assert x['to_enterprise_id']==self.accounts(c)[a]['enterprise'] and r['actor']==a
            name=val(c,'select name from actors where id=?',(a,));em=val(c,'select name from civilian_enterprises where id=?',(self.cfg(c)['employer'],))
            statement=f"{name} completed a grain-processing contract for {em} and received {paid:g} coins on campaign day {when}."
            cid=B.ensure_claim(c,'work_info:'+j['contract'],statement,subject_kind='actor',subject_id=a,source_kind='firsthand_paid_work',created_day=day)
            eid=B.add_claim_evidence(c,cid,evidence_kind='firsthand_paid_work',summary=statement,source_id=x['id'],source_actor_id=a,reliability=1,salience=.7,domain_key='work',location_id=self.cfg(c)['location'],available_from_day=day,metadata={'contract':j['contract'],'actual_delivery_action':j['delivery_action'],'actual_origin_tick':t,'historical_receipt':True})
            B.observe_claim(c,a,cid,eid,received_day=day,access_kind='own_completed_work',reason='own documented delivery and payment')
            c.execute('insert into news_origins values(?,?,?,?,?,?,?)',(j['contract'],cid,a,j['delivery_action'],t,x['id'],eid))
            c.execute('insert into news_access values(?,?,?,?,null,0,?,null)',(cid,a,eid,a,self.clock(c)))
    def known(self,c,a):
        return c.execute("""select n.*,o.contract,o.actor origin,o.origin_tick,b.confidence,b.updated_day,e.reliability,k.proposition_text
          from news_access n join news_origins o on o.claim=n.claim join claim_evidence e on e.id=n.evidence
          join actor_evidence_access x on x.evidence_id=n.evidence and x.actor_id=n.holder
          join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim
          join information_claims k on k.id=n.claim
          where n.holder=? and b.stance='accepts' and x.received_day<=?
          order by o.origin_tick desc,n.hop,n.claim""",(a,self.clock(c)//48)).fetchall()
    def news_candidates(self,c,a):
        day=self.clock(c)//48
        if not any(0<=day-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS for r in self.known(c,a)):return {}
        if row(c,"select 1 from news_contacts n join interactions i on i.id=n.interaction where n.actor=? and i.status='pending'",(a,)):return {}
        loc=val(c,'select current_location_id from actors where id=?',(a,));out={}
        if not loc or val(c,'select status from actors where id=?',(a,))!='active':return out
        for r in c.execute("""select r.*,b.name from relationships r join actors b on b.id=r.actor_b_id
          where r.actor_a_id=? and b.status='active' and b.actor_type='character' and b.current_location_id=?
          and exists(select 1 from story_contacts s join interactions i on i.id=s.interaction where s.actor=r.actor_a_id and s.target=r.actor_b_id and i.status='accepted')
          order by r.actor_b_id""",(a,loc)):
            b=r['actor_b_id'];n,last=row(c,'select count(*),max(invitation_tick) from news_contacts where actor=? and target=?',(a,b))
            if attitude(r)!='favorable' or r['familiarity']<20 or n>=2 or (last is not None and self.clock(c)-last<144):continue
            out[b]={'target':b,'name':r['name'],'own_stance':r['stance'],'own_trust':r['trust'],'prior_contacts':n}
        return out
    def exchange_bias(self,c,a):
        return self.memory_bias(c,a,'news:exchange',40)

    def decide(self,c,a):
        d=super().decide(c,a);t=self.clock(c);ch=data(c,'select payload from explore_minds where actor=?',(a,))
        info=[r for r in self.known(c,a) if r['hop']>0 and r['origin']!=a and 0<=t//48-r['origin_tick']//48<=7]
        # Evidence of historic work motivates only already eligible, funded work; not a new offer.
        bias=self.exchange_bias(c,a);d['news_context']={'learned_exchange_bias':bias,'candidates':{},'work_reports':[{'claim':r['claim'],'evidence':r['evidence'],'confidence':r['confidence']} for r in info],'work_bonus':0}
        if info:
            for k in d['scores']:
                if k.startswith('work:start:'):
                    bonus=round(8*max(r['confidence'] for r in info),3);d['scores'][k]+=bonus;d['news_context']['work_bonus']=bonus
        if ch['needs']['social']>=10:
            for b,v in self.news_candidates(c,a).items():
                k=f'news:exchange:{b}';score=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':k,'action_type':'social','satisfies':{'social':30}})
                # Personal willingness, avoid persistent solicitation of the same contact.
                d['scores'][k]=score+(v['own_stance']+v['own_trust'])/20-12*v['prior_contacts']+bias
                d['news_context']['candidates'][k]=v
        d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k));return d
    def news_action(self,c,action,a,d):
        b=int(d['selected'].split(':')[-1]);v=self.news_candidates(c,a).get(b)
        assert v and v==d['news_context']['candidates'][d['selected']]
        t=self.clock(c);day=t//48
        i=self.interactions.create_interaction(c,a,b,'conversation',day,urgency=2,stakes=1,terms={'purpose':'voluntary exchange of shareable local paid-work experiences','news_exchange':True},rationale='Own contact relationship and desire to exchange local news',response_due_day=day+1)
        c.execute('insert into news_contacts(interaction,action,actor,target,invitation_tick) values(?,?,?,?,?)',(i,action,a,b,t))
        self.advance(c,1);return {'status':'invited','interaction':i,'target':b,'due_day':day+1,'duration':1,'physical_meeting':False}
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        if not self.installed_news(c):return super().advance(c,n,sleep_actor,skip_actor)
        original=self.interactions._social_response
        def response(conn,interaction,day):
            q=row(conn,'select * from news_contacts where interaction=?',(interaction['id'],))
            if not q:return original(conn,interaction,day)
            locs=[tuple(row(conn,'select current_location_id,status from actors where id=?',(a,))) for a in (q['actor'],q['target'])]
            if locs[0]!=locs[1] or locs[0][1]!='active' or locs[0][0] is None:
                msg='Local news exchange could not be delivered.'
                conn.execute("update interactions set status='cancelled',resolved_day=?,resolution_summary=? where id=?",(day,msg,q['interaction']))
                return self.interactions.InteractionResult(q['interaction'],'cancelled','undelivered',msg)
            with patch.object(self.interactions,'relationship_view',lambda conn,x,y:self.relationships.relationship_view(conn,y,x)):
                return original(conn,interaction,day)
        with patch.object(self.interactions,'_social_response',response):
            super().advance(c,n,sleep_actor,skip_actor)
        self.collect_news(c)
    def candidate_report(self,c,source,target):
        # Only share if sender's OWN relationship warrants it. Receiver can refuse a stable ID already seen.
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(source,target))
        if attitude(rel)!='favorable' or rel['familiarity']<20:return None
        day=self.clock(c)//48
        for r in self.known(c,source):
            if not 0<=day-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS or r['origin']==target:continue
            if row(c,'select 1 from news_access where claim=? and holder=?',(r['claim'],target)):continue
            return r
        return None
    def transmit(self,c,source,target,report,interaction,proof):
        if report is None:return None
        claim=report['claim']
        if row(c,'select 1 from news_access where claim=? and holder=?',(claim,target)):return None
        # Validate actual sender access and belief; canonical history cannot simply be replayed as fresh testimony.
        assert any(r['claim']==claim and r['evidence']==report['evidence'] for r in self.known(c,source))
        assert 0<=self.clock(c)//48-report['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS
        q=row(c,"select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction where n.interaction=?",(interaction,))
        assert q['status']=='accepted' and {source,target}=={q['actor'],q['target']}
        assert row(c,"select 1 from interaction_actions where id=? and interaction_id=? and action_type='accept' and actor_id=?",(proof,interaction,q['target']))
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(target,source))
        normalized={k:max(0,min(1,rel[k]/100)) for k in ('trust','familiarity')} if rel else None
        reliability=self.info._testimony_reliability(report['confidence'],report['reliability'],normalized)
        if reliability<=0:return None
        B=self.api.belief;day=self.clock(c)//48;hop=report['hop']+1
        meta={'information_id':'work_info:'+report['contract'],'origin_actor':report['origin'],'origin_tick':report['origin_tick'],'parent_evidence':report['evidence'],'hop_count':hop,'source_confidence':report['confidence'],'relationship':normalized,'interaction':interaction}
        eid=B.add_claim_evidence(c,claim,evidence_kind='provenance_testimony',summary=report['proposition_text'],source_id=proof,source_actor_id=source,reliability=reliability,salience=.7,domain_key='work',location_id=val(c,'select current_location_id from actors where id=?',(target,)),available_from_day=day,metadata=meta)
        B.observe_claim(c,target,claim,eid,received_day=day,access_kind='local_testimony',reason='accepted local exchange; original provenance retained')
        c.execute('insert into news_access values(?,?,?,?,?,?,?,?)',(claim,target,eid,source,report['evidence'],hop,self.clock(c),interaction))
        return eid
    def collect_news(self,c):
        for q in c.execute("""select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction where n.reply_tick is null and i.status!='pending' order by i.resolved_day,i.id""").fetchall():
            i,a,b=q['interaction'],q['actor'],q['target'];proof=None;learning=None
            if q['status'] in ('accepted','rejected'):
                proof=val(c,'select id from interaction_actions where interaction_id=? and actor_id=? and action_type=? order by id desc limit 1',(i,b,'accept' if q['status']=='accepted' else 'reject'))
                if q['status']=='accepted':
                    # Plan both disclosures before either can receive new evidence.
                    first,second=self.candidate_report(c,a,b),self.candidate_report(c,b,a)
                    self.transmit(c,a,b,first,i,proof);self.transmit(c,b,a,second,i,proof)
                    self.reward_need(c,a,'social',8,'social');learning=self.learn(c,q['action'],a,'news:exchange')
            c.execute('update news_contacts set reply_tick=?,proof=?,learning=? where interaction=?',(self.clock(c),proof,learning,i))
    def scene(self,c,a):
        s=super().scene(c,a);s['visible_work_reports']=[]
        for r in self.known(c,a):
            if not r['hop']:continue
            source=val(c,'select name from actors where id=?',(r['source'],))
            s['visible_work_reports'].append({'claim':r['claim'],'evidence':r['evidence'],'source':r['source'],'hop':r['hop'],'type':'reported_work','confidence':r['confidence'],'text':f"{source} reported: {r['proposition_text']} This is historical testimony, not a guarantee of available work."})
        return s
    def pending_news_cues(self,c,a,limit):
        out=[v for v in self.scene(c,a)['visible_work_reports'] if not row(c,'select 1 from news_deliveries where actor=? and claim=?',(a,v['claim']))]
        return out[:limit]
    def step(self,c,action,actor=None,dc=12):
        if self.action_exists(c,action):return super().step(c,action,actor,dc)
        self.origins(c);out=super().step(c,action,actor,dc);self.origins(c);self.check(c);return out
    def check(self,c):
        super().check(c)
        if not self.installed_news(c):return
        for r in c.execute("""select n.*,o.actor origin,o.evidence root,o.origin_tick,e.reliability,e.source_actor_id,e.claim_id,
          p.hop parent_hop,p.claim parent_claim,p.holder parent_holder,p.tick parent_tick,pe.reliability parent_rel,e.metadata_json
          from news_access n join news_origins o on o.claim=n.claim join claim_evidence e on e.id=n.evidence
          left join news_access p on p.evidence=n.parent_evidence left join claim_evidence pe on pe.id=p.evidence"""):
            assert r['claim']==r['claim_id'] and r['source']==r['source_actor_id'] and r['tick']<=self.clock(c)
            if r['hop']==0:assert r['holder']==r['origin']==r['source'] and r['root']==r['evidence'] and r['interaction'] is None
            else:
                assert r['claim']==r['parent_claim'] and r['hop']==r['parent_hop']+1 and r['parent_holder']==r['source'] and r['parent_tick']<=r['tick'] and r['reliability']<=self.info.TESTIMONY_DECAY*r['parent_rel']+1e-6
                assert r['tick']//48-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS
                assert row(c,"select 1 from interactions where id=? and status='accepted'",(r['interaction'],))
        assert not c.execute("""select 1 from news_origins n join work_jobs j on j.contract=n.contract
          join commercial_cash_transfers x on x.id=n.transfer where j.status!='fulfilled' or j.actor!=n.actor or x.transfer_kind!='delivery_and_wage'""").fetchall()
        assert not c.execute("""select 1 from news_contacts n join interactions i on i.id=n.interaction
          where n.actor!=i.proposer_actor_id or n.target!=i.recipient_actor_id or (n.reply_tick is null)!=(i.status='pending')""").fetchall()
        assert not c.execute("""select 1 from news_deliveries d left join news_access n on n.holder=d.actor and n.claim=d.claim
          where n.hop is null or n.hop=0""").fetchall()
    def snapshot(self,c,origin):
        p=self.perception;key='work_info:'+origin['contract'];agents=[]
        for r in c.execute("""select n.*,e.reliability,b.stance,b.confidence,b.updated_day,x.received_day
          from news_access n join claim_evidence e on e.id=n.evidence
          left join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim
          left join actor_evidence_access x on x.actor_id=n.holder and x.evidence_id=n.evidence where n.claim=?""",(origin['claim'],)):
            ob=p.Observation(r['tick']//48,KIND,origin['contract'],'completed',str(r['source']),r['reliability'],information_id=key,origin_agent_id=str(origin['actor']),origin_day=origin['origin_tick']//48,hop_count=r['hop'])
            beliefs={}
            if r['stance']=='accepts' and r['received_day'] is not None:beliefs[p.belief_key(KIND,origin['contract'])]=p.Belief(KIND,origin['contract'],'completed',r['confidence'],r['updated_day'],1)
            agents.append(N(id=str(r['holder']),observations=[ob],beliefs=beliefs))
        return asdict(self.info.diffusion_snapshot(agents,key))
    def summary_news(self,c):
        out=self.summary_supply(c);out['news_parent']=val(c,'select parent from news_config')
        out['news_contacts']=[dict(r) for r in c.execute('select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction order by n.interaction')]
        out['diffusion']=[self.snapshot(c,r) for r in c.execute('select * from news_origins order by origin_tick')]
        out['news_access']=[dict(r) for r in c.execute('select n.*,e.reliability,b.confidence,b.stance from news_access n join claim_evidence e on e.id=n.evidence left join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim order by n.tick,n.claim,n.holder')]
        out['news_delivered']=val(c,'select count(*) from news_deliveries');return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('install');i.add_argument('--base',required=True);r=s.add_parser('run');r.add_argument('--count',type=int,default=10);r.add_argument('--prefix',required=True)
    a=s.add_parser('step');a.add_argument('id');a.add_argument('--actor',type=int);v=s.add_parser('view');v.add_argument('--actor',type=int,required=True);s.add_parser('verify');a=p.parse_args();w=NewsScheduler(a.sources)
    if a.cmd=='install':
        backup(a.base,a.db)
        with connect(a.db) as c:w.install_news(c);print(dump(w.summary_news(c)))
    elif a.cmd=='verify':
        with connect(a.db) as c:w.verify_full(c);print(dump(w.summary_news(c)))
    elif a.cmd=='view':
        with connect(a.db) as c:print(dump(w.scene(c,a.actor)))
    elif a.cmd=='step':
        with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,a.id,a.actor)))
    else:
        for i in range(a.count):
            with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,f'{a.prefix}:{i}')),flush=True)
if __name__=='__main__':main()


def transmit_policy_report(runtime,c,rumor,claim,sender,recipient,elapsed_days,mutation_chance=0):
    """Recover native rumor transmission and recipient-specific testimony.

    The caller supplies the existing rumor, claim and elapsed authoritative time.
    No world advancement or objective policy mutation occurs here.
    """
    if not c.in_transaction:raise ValueError('Report transmission requires an active transaction')
    carried=rumor.spread(str(sender),str(recipient),mutation_chance=mutation_chance)
    carried.decay(elapsed_days)
    evidence=dict(evidence_kind='testimony',summary=carried.content,reliability=carried.confidence_level,source_actor_id=sender)
    eid,belief=EvidenceOperations.publish_evidence(runtime,c,claim,evidence,recipient,{})
    return carried,dict(sender=sender,recipient=recipient,evidence=eid,confidence=carried.confidence_level,belief=str(belief))


def advance_espionage(c,worker,tick,seed,assignment=None):
    """Persist native Aeon missions and RNG in the shared transaction.

    Caller supplies the authoritative tick and handles action receipt deduplication.
    """
    if not c.in_transaction:raise ValueError('Espionage requires an active transaction')
    c.execute('create table if not exists espionage_state(id integer primary key check(id=1),tick integer not null,payload text not null,sha256 text not null)')
    prior=row(c,'select tick,payload,sha256 from espionage_state where id=1')
    request=dict(tick=tick,seed=seed)
    if prior:
        if tick<prior[0]:raise ValueError('Espionage cannot reverse time')
        assert sha(prior[1])==prior[2]
        saved=json.loads(prior[1])
        request.update(snapshot=saved['snapshot'],rng=saved['rng'])
    if assignment is not None:request['assignment']=assignment
    result=worker('espionage_progress',request)
    payload=dump(dict(snapshot=result['snapshot'],rng=result['rng']))
    c.execute('insert into espionage_state values(1,?,?,?) on conflict(id) do update set tick=excluded.tick,payload=excluded.payload,sha256=excluded.sha256',(tick,payload,sha(payload)))
    return result


def publish_correction(runtime,c,claim,recipient,corrections):
    """Apply later contradictory evidence to an existing recipient belief.

    Each correction must originate from an independently validated source.
    The caller owns action receipts and subsequent learning consequences.
    """
    if not c.in_transaction:raise ValueError('Correction requires an active transaction')
    results=[]
    for correction in corrections:
        evidence={**correction,'polarity':'contradicts'}
        eid,belief=EvidenceOperations.publish_evidence(runtime,c,claim,evidence,recipient,{})
        results.append(dict(evidence=eid,belief=belief.as_dict()))
    return results


def transmit_map_report(runtime,c,rumor_type,map_id,recorded,room,sender,recipient,tick):
    """Recover map testimony without granting direct observation of a room."""
    from datetime import datetime,timedelta
    if not c.in_transaction:raise ValueError('Map report requires an active transaction')
    locations=dict(c.execute('select id,current_location_id from actors where id in (?,?)',(sender,recipient)))
    if sender==recipient or len(locations)!=2 or locations[sender] is None or locations[sender]!=locations[recipient]:
        raise ValueError('Map report requires co-located distinct actors')
    key=sha(f'{map_id}:{sender}:{recipient}')[:32]
    content=f'Actor {sender} reports room {room} at local coordinates {recorded}'
    rumor=rumor_type(content,str(sender),tuple(recorded),rumor_id=map_id,confidence_level=.9,timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
    with patch('uuid.uuid4',return_value=key):
        received=rumor.spread(str(sender),str(recipient),mutation_chance=0)
    cid=EvidenceOperations.create_claim(runtime,c,'map-report:'+str(map_id),content)
    eid,belief=EvidenceOperations.publish_evidence(runtime,c,cid,dict(evidence_kind='testimony',summary=received.content,reliability=received.confidence_level,source_actor_id=sender),recipient,{})
    return dict(id=key,map=map_id,sender=sender,recipient=recipient,tick=tick,content=received.content,confidence=received.confidence_level,heard_by=sorted(received.heard_by),depth=received.spread_count,claim=cid,evidence=eid,belief=belief.as_dict(),direct_observation=False)


def search_replan(runtime,c,actor,character,world,expectation,local_sources):
    """Recover return/stop/ask-local choices after a failed search.

    Only currently co-located sources supplied by the caller are considered.
    """
    location=val(c,'select current_location_id from actors where id=?',(actor,))
    candidates=[('return',expectation,None),('stop',.5,None)]
    for source in sorted(set(local_sources)):
        if source!=actor and location is not None and val(c,'select current_location_id from actors where id=?',(source,))==location:
            candidates.append(('ask_local',.5,source))
    results=[]
    for label,pref,target in candidates:
        ch={**character,'activity_preferences':{**character['activity_preferences'],'socialize':100*pref}}
        action={'name':label,'action_type':'family_duty' if label=='stop' else 'socialize','satisfies':{'family_responsibility' if label=='stop' else 'connection':40}}
        results.append(dict(choice=label,target=target,score=runtime.score_action(ch,world,action)))
    return dict(candidates=results,selected=max(results,key=lambda r:r['score']))


def map_verification_objective(api,c,actor,report,tick,room_verified=False):
    """Infer a verification objective from accepted second-hand map testimony."""
    belief=row(c,'select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,report['claim']))
    if not belief or belief[0]!='accepts' or room_verified:return None
    world=api.build_demo_world()
    facts={'report':f"Received map {report['map']}: {report['recorded']}",'secondhand':'Map is secondhand','verify':'Verify reported room coordinates'}
    world.facts={k:api.Fact(id=k,proposition=v,source='campaign') for k,v in facts.items()}
    world.inference_rules={'verify':api.FactInferenceRule(id='verify',premises={'report','secondhand'},conclusion='verify')}
    world.player_known_facts={'report','secondhand'}
    if 'verify' not in [e.fact_id for e in api.MysteryGraph.infer_events(world,world.player_id,tick)]:return None
    return dict(actor=actor,map=report['map'],room=report['room'],coordinates=report['recorded'],claim=report['claim'],tick=tick,status='pending',confidence=belief[1])


def verification_check(runtime,c,actor,key,bonus,dc):
    """Recover deterministic native Loom verification preview on the shared clock."""
    tick=runtime.clock(c)
    location=row(c,'select current_location_id from actors where id=?',(actor,))
    if location is None:raise ValueError('Unknown actor')
    request=dict(actor=actor,key=key,bonus=bonus,dc=dc,day=tick//48,tick=tick,location=location[0])
    seed=int(sha(json.dumps(request,sort_keys=True))[:8],16)
    state={'epoch':tick,'worldSeed':seed,'entities':{str(actor):{'properties':{},'tags':[]}}}
    check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonus}'},'dc':{'type':'literal','value':dc},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
    result=runtime.api.evaluate_action(state,check,runtime.api.make_context(state,str(actor),seed))
    return dict(request=request,seed=seed,roll=result['roll'],degree=result['degree'],effect='preview only')


def objective_decision(runtime,c,actor,character,objectives):
    """Recover native Aevum competition between daily needs and investigations."""
    tick=runtime.clock(c)
    actions=[dict(name='family',action_type='family_duty',satisfies={'family_responsibility':40}),dict(name='meal',action_type='prepare',satisfies={'hunger':23}),dict(name='rest',action_type='sleep',satisfies={'fatigue':40})]
    for objective in sorted(objectives,key=lambda o:str(o['map'])):
        if objective['actor']!=actor or objective['status']!='pending':continue
        belief=row(c,'select stance from actor_beliefs where actor_id=? and claim_id=?',(actor,objective['claim']))
        if belief and belief[0]=='accepts':
            actions.append(dict(name='verify:'+str(objective['map']),action_type='train',satisfies={'training_drive':40}))
    scores={a['name']:runtime.score_action(character,{'day':tick//48,'hour':tick%48/2},a) for a in actions}
    return dict(actor=actor,tick=tick,scores=scores,selected=max(scores,key=scores.get))


def reconstruct_received_map(runtime,c,actor,report,skill=100):
    """Recover Adventure cartography from testimony, never objective coordinates."""
    import re
    if report['recipient']!=actor:return None
    belief=row(c,'select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,report['claim']))
    if not belief or belief[0]!='accepts':return None
    match=re.fullmatch(r'.+ reports room ([\d:]+) at local coordinates (\[\d+,\s*\d+\])',report['content'])
    if not match:raise ValueError('Unsupported map testimony')
    room=match[1];xy=json.loads(match[2])
    mid,recorded=runtime.map(report['id'],actor,room,xy,skill,'received')
    return dict(map=mid,actor=actor,room=room,recorded=recorded,confidence=belief[1],direct_observation=False,claim=report['claim'],source_report=report['id'],skill=skill)


def register_map_objective(c,objective):
    """Persist a derived objective once, without resetting completed objectives."""
    if not c.in_transaction:raise ValueError('Objective registration requires an active transaction')
    if objective is None:return None
    c.execute('create table if not exists map_verification_objectives(actor integer references actors(id),map_id text,payload text not null,primary key(actor,map_id))')
    key=(objective['actor'],str(objective['map']))
    old=row(c,'select payload from map_verification_objectives where actor=? and map_id=?',key)
    if old:return json.loads(old[0])
    c.execute('insert into map_verification_objectives values(?,?,?)',(*key,dump(objective)))
    return objective


def pending_map_objectives(c,actor):
    """Read only pending objectives still supported by the actor's beliefs."""
    if not row(c,"select 1 from sqlite_master where type='table' and name='map_verification_objectives'"):return []
    return [json.loads(raw) for raw, in c.execute("""select o.payload from map_verification_objectives o join actor_beliefs b on b.actor_id=o.actor and b.claim_id=json_extract(o.payload,'$.claim') where o.actor=? and b.stance='accepts' and json_extract(o.payload,'$.status')='pending' order by o.map_id""",(actor,))]


def complete_map_objective(c,actor,map_id,observation):
    """Close an objective only with caller-validated direct observation of its room."""
    if not c.in_transaction:raise ValueError('Verification requires an active transaction')
    key=(actor,str(map_id))
    saved=row(c,'select payload from map_verification_objectives where actor=? and map_id=?',key)
    if not saved:raise ValueError('Unknown objective')
    objective=json.loads(saved[0])
    if objective['status']!='pending':return objective
    if observation['actor']!=actor or observation['room']!=objective['room'] or observation.get('direct_observation') is not True:
        raise ValueError('Direct room observation required')
    objective.update(status='verified' if observation['coordinates']==objective['coordinates'] else 'disconfirmed',verification=observation)
    c.execute('update map_verification_objectives set payload=? where actor=? and map_id=?',(dump(objective),*key))
    return objective


def verify_map_with_evidence(runtime,c,actor,map_id,observation):
    """Close a pending objective and publish its observed evidence atomically.

    Caller validates physical observation provenance before invoking this operation.
    """
    if not c.in_transaction:raise ValueError('Verification requires an active transaction')
    saved=row(c,'select payload from map_verification_objectives where actor=? and map_id=?',(actor,str(map_id)))
    if not saved:raise ValueError('Unknown objective')
    prior=json.loads(saved[0])
    if prior['status']!='pending':return prior
    objective=complete_map_objective(c,actor,map_id,observation)
    evidence,belief=runtime.publish_evidence(c,objective['claim'],dict(evidence_kind='direct_observation',summary='Observed room coordinates: '+dump(observation['coordinates']),source_actor_id=actor,polarity='supports' if objective['status']=='verified' else 'contradicts',reliability=1),actor,{})
    objective.update(evidence=evidence,belief=belief.as_dict())
    c.execute('update map_verification_objectives set payload=? where actor=? and map_id=?',(dump(objective),actor,str(map_id)))
    return objective
