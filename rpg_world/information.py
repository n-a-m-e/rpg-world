"""Information diffusion on the shared regional economy and story scheduler."""
from __future__ import annotations
from .upstream import source
from .supply import SupplyScheduler as _SupplyScheduler

class EvidenceOperations:
    """Native Caerness claims and evidence; no separate objective truth store."""

    def publish_evidence(self,c,claim,evidence,actor,observation):
        return record_claim_evidence(c,self.api.belief,claim,actor,evidence,observation)

    def create_claim(self,c,key,statement,**metadata):
        return self.api.belief.ensure_claim(c,key,statement,**metadata)

    def record_reply(self,c,interaction,statement,source,participants,proof,status,day):
        B=self.api.belief
        cid=self.create_claim(c,f'story:reply:{interaction}',statement,subject_kind='actor',subject_id=source,created_day=day,source_kind='direct_interaction')
        eid=B.add_claim_evidence(c,cid,evidence_kind='direct_reply',summary=statement,source_id=proof,source_actor_id=source,polarity='supports',reliability=1,salience=.7,domain_key='social',available_from_day=day,metadata={'interaction':interaction,'outcome':status,'not_private_attitude':True})
        for person in participants:
            belief=B.observe_claim(c,person,cid,eid,received_day=day,access_kind='direct_reply',weight=1,reason='direct interaction reply')
            assert belief.stance=='accepts'
        return cid,eid

import json,sys
from dataclasses import asdict
from types import SimpleNamespace as N
from unittest.mock import patch
from .state import dump,row,val,sha, actor_location, actor_mind, schema_installed, begin_layer_install, wake_subday_reviews
from .characters import attitude
from .characters import local_contact_responses, best_scored_action, SOCIAL_NEED_GATE
KIND='completed_paid_work'
SCHEMA='''
create table news_config(id integer primary key check(id=1),parent text not null,installed_tick integer not null);
create table news_origins(contract text primary key references work_contracts(id),claim integer unique references information_claims(id),actor integer references actors(id),action text unique references sched_actions(id),origin_tick integer not null,transfer integer unique references commercial_cash_transfers(id),evidence integer unique references claim_evidence(id));
create table news_contacts(interaction integer primary key references interactions(id),action text unique references sched_actions(id),actor integer references actors(id),target integer references actors(id),invitation_tick integer not null,reply_tick integer,proof integer references interaction_actions(id),learning real);
create table news_access(claim integer references news_origins(claim),holder integer references actors(id),evidence integer unique references claim_evidence(id),source integer references actors(id),parent_evidence integer references news_access(evidence),hop integer not null check(hop>=0),tick integer not null,interaction integer references news_contacts(interaction),primary key(claim,holder));
create table news_deliveries(actor integer references actors(id),claim integer references news_origins(claim),action text references sched_actions(id),primary key(actor,claim));
'''
class NewsScheduler(_SupplyScheduler):
    def __init__(self,sources):
        super().__init__(sources)
        sys.path.insert(0,str(source(self.sources,'The-Playing-God-*')/'src'))
        from playing_god.core import information,perception
        self.info=information;self.perception=perception
    def installed_news(self,c):return schema_installed(c,'news_config')
    def install_news(self,c):
        if self.installed_news(c):self.verify_full(c);return
        h=begin_layer_install(c,SCHEMA,super().verify_full)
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
            a=j['actor'];k=json.loads(j['payload']);r=json.loads(j['result']);paid=r['outcome']['wages_paid'];when=k['closed_tick'];t=r['tick_after']
            x=row(c,"select * from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(j['contract'],))
            assert k['status']=='fulfilled' and x and x['amount']==paid==k['reward'] and x['day']==when==t//48 and j['completed_day']<=when
            assert x['to_enterprise_id']==self.accounts(c)[a]['enterprise'] and r['actor']==a
            name=val(c,'select name from actors where id=?',(a,));em=val(c,'select name from civilian_enterprises where id=?',(self.cfg(c)['employer'],))
            statement=f"{name} completed a grain-processing contract for {em} and received {paid:g} coins on campaign day {when}."
            cid=B.ensure_claim(c,'work_info:'+j['contract'],statement,subject_kind='actor',subject_id=a,source_kind='firsthand_paid_work',created_day=day)
            eid,_=self.publish_evidence(c,cid,dict(evidence_kind='firsthand_paid_work',summary=statement,source_id=x['id'],source_actor_id=a,reliability=1,salience=.7,domain_key='work',location_id=self.cfg(c)['location'],available_from_day=day,metadata={'contract':j['contract'],'actual_delivery_action':j['delivery_action'],'actual_origin_tick':t,'historical_receipt':True}),a,
                dict(received_day=day,access_kind='own_completed_work',reason='own documented delivery and payment'))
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
    def fresh_reports(self,c,a):
        day=self.clock(c)//48
        return [r for r in self.known(c,a) if 0<=day-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS]
    def news_candidates(self,c,a):
        if not self.fresh_reports(c,a):return {}
        if row(c,"select 1 from news_contacts n join interactions i on i.id=n.interaction where n.actor=? and i.status='pending'",(a,)):return {}
        loc=actor_location(c,a);out={}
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
        d=super().decide(c,a);t=self.clock(c);ch=actor_mind(c,a)
        info=[r for r in self.known(c,a) if r['hop']>0 and r['origin']!=a and 0<=t//48-r['origin_tick']//48<=7]
        # Evidence of historic work motivates only already eligible, funded work; not a new offer.
        bias=self.exchange_bias(c,a);d['news_context']={'learned_exchange_bias':bias,'candidates':{},'work_reports':[{'claim':r['claim'],'evidence':r['evidence'],'confidence':r['confidence']} for r in info],'work_bonus':0}
        if info:
            for k in d['scores']:
                if k.startswith('work:start:'):
                    bonus=round(8*max(r['confidence'] for r in info),3);d['scores'][k]+=bonus;d['news_context']['work_bonus']=bonus
        if ch['needs']['social']>=SOCIAL_NEED_GATE:
            for b,v in self.news_candidates(c,a).items():
                k=f'news:exchange:{b}';score=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':k,'action_type':'social','satisfies':{'social':30}})
                # Personal willingness, avoid persistent solicitation of the same contact.
                d['scores'][k]=score+(v['own_stance']+v['own_trust'])/20-12*v['prior_contacts']+bias
                d['news_context']['candidates'][k]=v
        d['selected']=best_scored_action(d['scores']);return d
    def news_action(self,c,action,a,d,*,advance_clock=True):
        b=int(d['selected'].split(':')[-1]);v=self.news_candidates(c,a).get(b)
        assert v and v==d['news_context']['candidates'][d['selected']]
        t=self.clock(c);day=t//48
        i=self.interactions.create_interaction(c,a,b,'conversation',day,urgency=2,stakes=1,terms={'purpose':'voluntary exchange of shareable local paid-work experiences','news_exchange':True},rationale='Own contact relationship and desire to exchange local news',response_due_day=day+1)
        c.execute('insert into news_contacts(interaction,action,actor,target,invitation_tick) values(?,?,?,?,?)',(i,action,a,b,t))
        if advance_clock:self.advance(c,1)
        return {'status':'invited','interaction':i,'target':b,'due_day':day+1,'duration':1,'physical_meeting':False}
    def advance(self,c,n,sleep_actor=None,skip_actor=None,*,settle_actors=False):
        if not self.installed_news(c):return super().advance(c,n,sleep_actor,skip_actor,settle_actors=settle_actors)
        with local_contact_responses(self.interactions,self.relationships,'news_contacts',
                'Local news exchange could not be delivered.'):
            super().advance(c,n,sleep_actor,skip_actor,settle_actors=settle_actors)
        self.collect_news(c)
    def candidate_report(self,c,source,target):
        # Only share if sender's OWN relationship warrants it. Receiver can refuse a stable ID already seen.
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(source,target))
        if attitude(rel)!='favorable' or rel['familiarity']<20:return None
        for r in self.fresh_reports(c,source):
            if r['origin']==target:continue
            if row(c,'select 1 from news_access where claim=? and holder=?',(r['claim'],target)):continue
            return r
        return None
    def transmit(self,c,source,target,report,interaction,proof):
        if report is None:return None
        claim=report['claim']
        if row(c,'select 1 from news_access where claim=? and holder=?',(claim,target)):return None
        # Validate actual sender access and belief; canonical history cannot simply be replayed as fresh testimony.
        # Revalidate every field, not just the identifiers: callers cannot inflate
        # confidence, change the proposition, origin time or ancestry.
        current=next((r for r in self.fresh_reports(c,source) if r['claim']==claim and r['evidence']==report['evidence']),None)
        assert current is not None and dict(current)==dict(report),'Stale or altered sender report'
        report=current
        q=row(c,"select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction where n.interaction=?",(interaction,))
        assert q['status']=='accepted' and {source,target}=={q['actor'],q['target']}
        assert row(c,"select 1 from interaction_actions where id=? and interaction_id=? and action_type='accept' and actor_id=?",(proof,interaction,q['target']))
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(target,source))
        normalized={k:max(0,min(1,rel[k]/100)) for k in ('trust','familiarity')} if rel else None
        reliability=self.info._testimony_reliability(report['confidence'],report['reliability'],normalized)
        if reliability<=0:return None
        day=self.clock(c)//48;hop=report['hop']+1
        meta={'information_id':'work_info:'+report['contract'],'origin_actor':report['origin'],'origin_tick':report['origin_tick'],'parent_evidence':report['evidence'],'hop_count':hop,'source_confidence':report['confidence'],'relationship':normalized,'interaction':interaction}
        eid,_=self.publish_evidence(c,claim,dict(evidence_kind='provenance_testimony',summary=report['proposition_text'],source_id=proof,source_actor_id=source,reliability=reliability,salience=.7,domain_key='work',location_id=actor_location(c,target),available_from_day=day,metadata=meta),target,
            dict(received_day=day,access_kind='local_testimony',reason='accepted local exchange; original provenance retained'))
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
    def prepare_frontier(self,c):
        self.origins(c);super().prepare_frontier(c)
    def close_frontier(self,c):
        self.origins(c);super().close_frontier(c)
    def step(self,c,action,actor=None,dc=12,*,choice=None):
        if self.action_exists(c,action):return super().step(c,action,actor,dc,choice=choice)
        self.origins(c);out=super().step(c,action,actor,dc,choice=choice);self.origins(c);self.check(c);return out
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

def main(argv=None):
    from .runtime import scheduler_cli
    return scheduler_cli(argv,{'supply':_SupplyScheduler,'news':NewsScheduler},default_layer='news')


def transmit_policy_report(runtime,c,rumor,claim,sender,recipient,elapsed_days,mutation_chance=0):
    """Recover native rumor transmission and recipient-specific testimony.

    The caller supplies the existing rumor, claim and elapsed authoritative time.
    No world advancement or objective policy mutation occurs here.
    """
    if not c.in_transaction:raise ValueError('Report transmission requires an active transaction')
    carried=carry_rumor(rumor,sender,recipient,elapsed_days,mutation_chance=mutation_chance)
    evidence=dict(evidence_kind='testimony',summary=carried.content,reliability=carried.confidence_level,source_actor_id=sender)
    eid,belief=EvidenceOperations.publish_evidence(runtime,c,claim,evidence,recipient,{})
    return carried,dict(sender=sender,recipient=recipient,evidence=eid,confidence=carried.confidence_level,belief=str(belief))


def read_espionage_state(c, *, expected_tick=None, required=True):
    """Read the mission and RNG as one integrity-checked checkpoint."""
    prior=row(c,'select tick,payload,sha256 from espionage_state where id=1') if schema_installed(c,'espionage_state') else None
    if prior is None:
        if required:raise ValueError('Missing espionage checkpoint')
        return None
    tick,raw,checksum=prior
    if expected_tick is not None and tick!=expected_tick:
        raise ValueError('Espionage clock mismatch')
    from .state import verified_json
    saved=verified_json(raw,checksum)
    return tick,saved['snapshot'],saved['rng']


def advance_espionage(c,worker,tick,seed,assignment=None):
    """Persist native Aeon missions and RNG in the shared transaction.

    Caller supplies the authoritative tick and handles action receipt deduplication.
    """
    if not c.in_transaction:raise ValueError('Espionage requires an active transaction')
    if type(tick) is not int or tick<0:raise ValueError('Invalid mission clock')
    if schema_installed(c,'explore_clock') and tick!=val(c,'select tick from explore_clock'):
        raise ValueError('Espionage clock mismatch')
    prior=read_espionage_state(c,required=False)
    request=dict(tick=tick,seed=seed)
    if prior:
        if tick<prior[0]:raise ValueError('Espionage cannot reverse time')
        request.update(snapshot=prior[1],rng=prior[2])
    if assignment is not None:request['assignment']=assignment
    result=worker('espionage_progress',request)
    payload=dump(dict(snapshot=result['snapshot'],rng=result['rng']))
    c.execute('create table if not exists espionage_state(id integer primary key check(id=1),tick integer not null,payload text not null,sha256 text not null)')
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


def transmit_map_report(runtime,c,run,map_id,sender,recipient):
    """Transmit an owned map through the canonical report and belief stores."""
    from datetime import datetime,timedelta
    if not c.in_transaction:raise ValueError('Map report requires an active transaction')
    from .environment import actors_colocated
    if sender==recipient or not actors_colocated(c,sender,recipient):
        raise ValueError('Map report requires co-located distinct actors')
    owned=row(c,'select site,room,coords from explore_maps where id=? and actor=?',(map_id,sender))
    if not owned:raise ValueError('Sender does not own map')
    site,room,raw=owned;xy=json.loads(raw)
    tick=runtime.clock(c);day=tick//48
    prev=runtime.memory(c,recipient,sender)
    confidence=max(.1,min(.95,.25+.7*(.5 if prev is None else prev)))
    content=f'Room {site}:{room} at local coordinates {xy}'
    rid=sha(f'{run}:{map_id}:{recipient}')[:32]
    rumor=runtime.api.Rumor(content,str(sender),tuple(xy),rumor_id=map_id,confidence_level=confidence,timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
    with patch('uuid.uuid4',return_value=rid),patch('random.random',return_value=1.):
        got=carry_rumor(rumor,sender,recipient,None)
    claim=runtime.create_claim(c,'explore:report:'+rid,got.content,created_day=day)
    e,belief=runtime.publish_evidence(c,claim,dict(evidence_kind='testimony',summary=got.content,reliability=got.confidence_level,source_actor_id=sender,available_from_day=day),recipient,dict(received_day=day,access_kind='testimony',weight=.6))
    c.execute('insert into explore_reports values(?,?,?,?,?,?,?)',(rid,run,map_id,sender,recipient,claim,dump(dict(content=got.content,confidence=got.confidence_level,coords=xy,heard_by=sorted(got.heard_by)))))
    return rid,claim,belief.as_dict(),got.confidence_level,prev


def search_replan(runtime,c,actor,character,world,expectation,local_sources,*,return_target=None,ask_character=None):
    """Recover return/stop/ask-local choices after a failed search.

    Only currently co-located sources supplied by the caller are considered.
    """
    from .environment import current_actor_location,actor_present_at
    location=current_actor_location(c,actor)
    candidates=[('return',expectation,return_target),('stop',.5,None)]
    candidates.extend(('ask_local',.5,source) for source in sorted(set(local_sources))
                      if source!=actor and actor_present_at(c,source,location))
    results=[]
    for label,pref,target in candidates:
        ch={**character,'activity_preferences':{**character['activity_preferences'],'socialize':100*pref}}
        if label=='ask_local' and ask_character is not None:ch=ask_character
        action={'name':label,'action_type':'family_duty' if label=='stop' else 'socialize','satisfies':{'family_responsibility' if label=='stop' else 'connection':40}}
        results.append(dict(choice=label,target=target,score=runtime.score_action(ch,world() if callable(world) else world,action)))
    return dict(candidates=results,selected=max(results,key=lambda r:r['score']))


def map_verification_objective(runtime,c,run,actor,map_id):
    """Infer and register an objective from an accepted secondhand map."""
    m=row(c,"select site,room,coords,report from explore_maps where id=? and actor=? and kind='secondhand'",(map_id,actor))
    if not m:raise ValueError('Expected owned secondhand map')
    site,room,coords,rid=m
    r=row(c,'select r.claim,r.payload,m.site,m.room from explore_reports r join explore_maps m on m.id=r.map_id and m.actor=r.source where r.id=? and r.recipient=?',(rid,actor))
    if not r or tuple(r[2:])!=(site,room):raise ValueError('Missing or mismatched received report')
    claim,raw=r[:2]
    if not accepts_claim(c,actor,claim):return None
    if not infer_map_verification(runtime.api,json.loads(raw)['content'],runtime.clock(c),secondhand='Unverified map'):return None
    objective=dict(report=rid,room=room,coords=json.loads(coords),site=site,claim=claim)
    return register_map_objective(c,run,map_id,actor,claim,objective),objective


def verification_check(runtime,c,actor,key,bonus,dc):
    """Recover deterministic native Loom verification preview on the shared clock."""
    tick=runtime.clock(c)
    result=loom_verification_preview(c,actor,key,bonus,dc,day=tick//48,tick=tick,api=runtime.api)
    return {**result,'effect':'preview only'}


def loom_verification_preview(c,actor,key,bonus,dc,*,day,tick,api):
    """Derive deterministic Loom preview from current actor location and supplied clock."""
    location=row(c,'select current_location_id from actors where id=?',(actor,))
    if location is None:raise ValueError('Unknown actor')
    request=dict(actor=actor,key=key,bonus=bonus,dc=dc,day=day,tick=tick,location=location[0])
    seed=int(sha(json.dumps(request,sort_keys=True))[:8],16)
    from .characters import capacity_check
    result=capacity_check(api,actor,bonus,dc,seed,epoch=tick,world_seed=seed)
    return dict(request=request,seed=seed,roll=result['roll'],degree=result['degree'])


def objective_decision(runtime,c,actor,character,objectives,*,name=lambda o:'verify:'+str(o['map'])):
    """Recover native Aevum competition between daily needs and investigations."""
    tick=runtime.clock(c)
    actions=objective_actions(c,actor,objectives,name=name)
    scores={a['name']:runtime.score_action(character,{'day':tick//48,'hour':tick%48/2},a) for a in actions}
    from .characters import best_scored_action
    return dict(actor=actor,tick=tick,scores=scores,selected=best_scored_action(scores))


def reconstruct_received_map(runtime,c,run,actor,report_id,skill=100):
    """Reconstruct only the recipient's accepted report, not objective coordinates."""
    if not c.in_transaction:raise ValueError('Cartography requires an active transaction')
    report=row(c,'select r.claim,r.payload,m.site,m.room from explore_reports r join explore_maps m on m.id=r.map_id and m.actor=r.source where r.id=? and r.recipient=?',(report_id,actor))
    if not report:raise ValueError('Unknown received report')
    claim,raw,site,room=report
    if not accepts_claim(c,actor,claim):raise ValueError('Report not accepted')
    xy=json.loads(raw)['coords']
    mid,coords=runtime.map(run,actor,room,xy,skill,'secondhand')
    c.execute('insert into explore_maps values(?,?,?,?,?,?,?,?,?)',(mid,run,actor,site,room,'secondhand',dump(coords),skill,report_id))
    return mid,coords


def register_map_objective(c,run,map_id,actor,claim,payload):
    """Register once in the original exploration objective store."""
    if not c.in_transaction:raise ValueError('Objective registration requires an active transaction')
    oid='verify:'+str(map_id)
    old=row(c,'select run,map_id,actor,claim,payload from explore_objectives where id=?',(oid,))
    expected=(run,map_id,actor,claim,dump(payload))
    if old:
        if tuple(old)!=expected:raise ValueError('Objective identity reused')
    else:
        c.execute('insert into explore_objectives values(?,?,?,?,?,?,?)',(oid,run,map_id,actor,claim,'pending',dump(payload)))
        wake_subday_reviews(c,(actor,))
    return oid


def pending_map_objectives(c,actor):
    """Return original objective rows with currently accepted beliefs."""
    return c.execute("""select o.id,o.payload,o.claim from explore_objectives o join actor_beliefs b on b.actor_id=o.actor and b.claim_id=o.claim where o.actor=? and o.status='pending' and b.stance='accepts' order by o.id""",(actor,)).fetchall()


def verify_map_with_evidence(runtime,c,run,actor,oid):
    """Publish verification only from the existing persisted physical visit."""
    if not c.in_transaction:raise ValueError('Verification requires an active transaction')
    saved=row(c,'select actor,claim,status,payload from explore_objectives where id=?',(oid,))
    if not saved or saved[0]!=actor or saved[2]!='pending':raise ValueError('Expected pending actor objective')
    objective=json.loads(saved[3])
    from .environment import actor_present_at
    tick=runtime.clock(c)
    if objective['claim']!=saved[1] or not accepts_claim(c,actor,saved[1]) or not actor_present_at(c,actor,objective['site']):
        raise ValueError('Verification requires current accepted belief and investigator presence')
    visit=row(c,"select tick,observed from explore_visits where run=? and actor=? and site=? and room=? and kind='verification'",(run,actor,objective['site'],objective['room']))
    if not visit or visit[0]!=tick:raise ValueError('Verification requires a fresh direct observation')
    actual=json.loads(visit[1])['coords'];correct=actual==objective['coords'];day=tick//48
    eid,belief=runtime.publish_evidence(c,saved[1],dict(evidence_kind='direct_observation',summary=f"Observed room {objective['site']}:{objective['room']} at {actual}",polarity='supports' if correct else 'contradicts',reliability=1.,source_actor_id=actor,location_id=objective['site'],available_from_day=day),actor,dict(received_day=day,access_kind='observed',reason='on_site_verification'))
    c.execute('update explore_objectives set status=? where id=?',('confirmed' if correct else 'contradicted',oid))
    return eid,belief,actual,correct


def infer_map_verification(api,content,tick,*,secondhand='Map is secondhand'):
    """Infer only a verification objective from explicitly secondhand evidence."""
    facts={'report':content,'secondhand':secondhand,'verify':'Verify reported room coordinates'}
    inferred=infer_known_facts(api,facts,{'verify':({'report','secondhand'},'verify')},{'report','secondhand'},tick)
    return [e.fact_id for e in inferred]==['verify']


def accepts_claim(c,actor,claim):
    return bool(row(c,"select 1 from actor_beliefs where actor_id=? and claim_id=? and stance='accepts'",(actor,claim)))


def objective_actions(c,actor,objectives,*,name):
    """Combine routine needs with actor-owned, pending, accepted objectives."""
    actions=[dict(name='family',action_type='family_duty',satisfies={'family_responsibility':40}),
             dict(name='meal',action_type='prepare',satisfies={'hunger':23}),
             dict(name='rest',action_type='sleep',satisfies={'fatigue':40})]
    verification=[dict(name=name(o),action_type='train',satisfies={'training_drive':40})
                  for o in sorted(objectives,key=lambda o:str(o['map']))
                  if o['actor']==actor and o['status']=='pending' and accepts_claim(c,actor,o['claim'])]
    return actions+verification


def carry_rumor(rumor,sender,recipient,elapsed_days,*,mutation_chance=0):
    """Delegate transmission and decay to the specialist rumor."""
    if elapsed_days is not None and elapsed_days<0:raise ValueError('Negative elapsed report time')
    carried=rumor.spread(str(sender),str(recipient),mutation_chance=mutation_chance)
    if elapsed_days is not None:carried.decay(elapsed_days)
    return carried


def record_claim_evidence(c,belief,claim,recipient,evidence,observation=None):
    eid=belief.add_claim_evidence(c,claim,**evidence)
    return eid,belief.observe_claim(c,recipient,claim,eid,**(observation or {}))


def observe_testimony(c,belief,claim,recipient,*,evidence_kind,summary,reliability,source_actor=None,polarity=None,metadata=None):
    """Add recipient-specific evidence without treating a report as objective truth."""
    evidence=dict(evidence_kind=evidence_kind,summary=summary,reliability=reliability)
    if source_actor is not None:evidence['source_actor_id']=source_actor
    if polarity is not None:evidence['polarity']=polarity
    if metadata is not None:evidence['metadata']=metadata
    return record_claim_evidence(c,belief,claim,recipient,evidence)


def publish_rumor_claim(c,belief,rumor,key,recipient,*,evidence_kind,source_actor=None,statement=None):
    """Publish rumor as evidence, not authoritative target location."""
    claim=belief.ensure_claim(c,key,rumor.content if statement is None else statement)
    eid,observed=observe_testimony(c,belief,claim,recipient,evidence_kind=evidence_kind,
        summary=rumor.content,reliability=rumor.confidence_level,source_actor=source_actor)
    return claim,eid,observed

def publish_location_lead(c,belief,rumor_type,source,recipient,lead,statement,*,claim_key,confidence=.9,elapsed_days=1):
    """Publish an authored location report from a present source, never remote omniscience."""
    from .environment import actors_colocated
    if lead is None:raise ValueError('Missing authored destination')
    if not actors_colocated(c,source,recipient):raise ValueError('Informant is not co-located')
    rumor=rumor_type(statement,str(source),(0,0),confidence_level=confidence)
    rumor=carry_rumor(rumor,source,recipient,elapsed_days)
    claim,_,observed=publish_rumor_claim(c,belief,rumor,claim_key,recipient,
        evidence_kind='testimony',source_actor=source)
    return rumor,claim,observed.as_dict()


def observed_injury_inference(c,observer,subject,build_demo_world,Fact,FactInferenceRule,MysteryGraph,*,tick,presence_statement,title='Injury documented; responsibility unresolved'):
    """Infer a documented medical condition only after actual local presence."""
    from .environment import current_actor_location,actor_present_at
    if not actor_present_at(c,subject,current_actor_location(c,observer)):
        raise ValueError('Subject not locally observed')
    injury=row(c,'select id,onset_day,severity from health_conditions where actor_id=?',(subject,))
    assert injury
    facts={'record':f'Condition {injury[0]} onset {injury[1]}','presence':presence_statement,'confirmed':title}
    api=N(build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph)
    inferred=[e.fact_id for e in infer_known_facts(api,facts,{'verify':({'record','presence'},'confirmed')},
                                               {'record','presence'},tick)]
    assert 'confirmed' in inferred
    return injury,inferred,facts['record']


def assign_pending_investigation(c,worker,*,tick,actor,name,claim,gate,duration,seed=7):
    """Assign an anonymous investigation only after a rejected unverified policy."""
    if gate['native_tally']!='rejected' or gate['identity_verified'] or gate['claim']!=claim:
        raise AssertionError('Expected unverified rejected policy')
    def assign(mode,request):
        result=worker(mode,request)
        assert not result['results']
        verify_pending_mission(worker,result['snapshot'],tick,rng=result['rng'],seed=seed)
        return result
    return advance_espionage(c,assign,tick,seed,assignment=dict(actor=actor,name=name,claim=claim,duration=duration))


def verify_pending_mission(worker,snapshot,tick,*,rng,seed=7):
    """Check that a pending mission does not silently execute or alter its state."""
    from copy import deepcopy
    request=dict(snapshot=deepcopy(snapshot),tick=tick,rng=deepcopy(rng),seed=seed)
    x=worker('espionage_progress',request)
    assert not x['results'] and x['snapshot']==snapshot and x['rng']==rng
    return x


def synchronize_pending_mission(c,worker,tick,seed=7):
    """Restore and validate a pending mission at the shared world tick."""
    def verify(mode,request):
        if 'snapshot' not in request:raise ValueError('Missing espionage checkpoint')
        return verify_pending_mission(worker,request['snapshot'],tick,rng=request['rng'],seed=seed)
    return advance_espionage(c,verify,tick,seed)


def infer_known_facts(api,facts,rules,known,tick,*,source='campaign'):
    """Invoke the native mystery graph against an explicit actor-known fact set."""
    known=set(known)
    if not known<=set(facts):raise ValueError('Unknown premise in actor knowledge')
    normalized={key:(set(premises),conclusion) for key,(premises,conclusion) in rules.items()}
    if any(not premises<=set(facts) or conclusion not in facts for premises,conclusion in normalized.values()):
        raise ValueError('Rule references undeclared fact')
    world=api.build_demo_world()
    world.facts={k:api.Fact(id=k,proposition=v,source=source(k) if callable(source) else source) for k,v in facts.items()}
    world.inference_rules={key:api.FactInferenceRule(id=key,premises=premises,conclusion=conclusion)
        for key,(premises,conclusion) in normalized.items()}
    world.player_known_facts=set(known)
    # Bound permissible conclusions to the transitive closure of supplied evidence.
    # A native graph can decline a derivable fact, but cannot assert an unrelated one.
    reachable=set(known);eligible=set()
    while True:
        derived={conclusion for premises,conclusion in normalized.values() if premises<=reachable}
        eligible.update(derived)
        if derived<=reachable:break
        reachable.update(derived)
    results=list(api.MysteryGraph.infer_events(world,world.player_id,tick))
    assert all(e.fact_id in eligible for e in results),'Inference exceeds actor-known evidence'
    return results


def anonymous_native_account(c,observer,subject,tick,build_account,CreatureIdentity,*,seed):
    """Native physical fallback without invented coordinates, lighting or recognition history."""
    from .environment import actors_colocated,current_actor_location
    assert observer!=subject and actors_colocated(c,observer,subject)
    actors={i:N(personal_name=name,common_name='human',creature_type='human')
            for i,name in c.execute('select id,name from actors where id in (?,?)',(observer,subject))}
    assert set(actors)=={observer,subject}
    sim=N(ecs=N(get=lambda k:{CreatureIdentity:actors}.get(k,{})),tick=tick,seed=seed)
    account=build_account(sim,observer,subject)
    assert account['suspect_eid'] is None and account['identity_confidence']==0
    return account,current_actor_location(c,observer)


def note_anonymous_observation(c,note_perception,memory,observer,subject,location,tick,day,account):
    """Store descriptive observations independently of any previously named subject."""
    from copy import deepcopy
    from .environment import actor_present_at
    assert account['suspect_eid'] is None and account['identity_confidence']==0
    assert observer!=subject and actor_present_at(c,observer,location) and actor_present_at(c,subject,location)
    old=deepcopy(memory.get(str(subject)))
    key=f'unknown:{observer}:{tick}'
    name=val(c,'select name from locations where id=?',(location,))
    note_perception(memory,key,'Unidentified person',str(location),name,'unknown',
        json.dumps(account['description'],sort_keys=True),tick,day)
    assert memory.get(str(subject))==old
    return key,name


def identity_reliability(account):
    """A named testimony requires positive bounded identity confidence."""
    value=account['identity_confidence']
    assert isinstance(value,(int,float)) and not isinstance(value,bool) and 0<value<=1, 'Positive bounded identity confidence required'
    return value


def publish_identity_allegation(c,belief,claim,actor,account,alleged_subject,*,evidence_kind='witness_report',summary='Reported identity allegation',polarity='supports',source_actor=None):
    """Record attributed testimony or contradiction, never objective identity."""
    suspect=account['suspect_eid']
    assert suspect is not None
    assert polarity in ('supports','contradicts')
    if polarity=='supports':assert suspect==alleged_subject, 'Misattributed identity allegation'
    else:assert suspect!=alleged_subject, 'Contradiction identifies the alleged subject'
    return observe_testimony(c,belief,claim,actor,evidence_kind=evidence_kind,summary=summary,polarity=polarity,
                            reliability=identity_reliability(account),source_actor=source_actor,metadata=account)


def claim_belief_envelopes(c,belief,claim,actors,*,limit=1000):
    return {str(actor):[x for x in belief.actor_belief_envelope(c,actor,limit=limit) if x['claim_id']==claim]
            for actor in actors}


def unverified_policy_vote(c,vote_worker,members,votes,identity_verified):
    """Reject any sanction authorized only by unverified identity evidence."""
    assert not identity_verified
    assert len(members)==len(set(members))==len(votes) and members
    assert val(c,'select count(*) from actors where id in ('+','.join('?' for _ in members)+')',tuple(members))==len(members)
    tally=vote_worker(members,votes)
    assert tally!='adopted'
    return tally


def completed_anonymous_mission(saved,mission_id,claim,identity_verified):
    """Read a completed investigation without granting an absent identity."""
    import re
    m=saved['missions'][str(mission_id)]
    assert not m['is_active'] and m['rewards']['intel_gathered'] and m['target_entity_id'] is None
    assert not identity_verified and re.search(r'(?<!\w)'+re.escape(str(claim))+r'(?!\w)',m['description'])
    return m


def mission_identity_review(api,tick):
    """A completed anonymous mission requires independent identity evidence."""
    facts={'report':'Anonymous testimony','mission':'Intelligence mission completed','unknown':'Identity unverified',
           'review':'Further identity evidence required','identified':'Identity verified','sanction':'Sanction eligible'}
    rules={'review':({'report','mission','unknown'},'review'),'sanction':({'identified'},'sanction')}
    inferred=[e.fact_id for e in infer_known_facts(api,facts,rules,{'report','mission','unknown'},tick)]
    assert inferred==['review']
    return inferred


def anonymous_report_inference(api,content,tick,*,identity_verified=False):
    """Infer a verification need without assigning responsibility."""
    facts={'report':content,'unidentified':'Witness did not establish identity','followup':'Identity verification required',
           'identified':'Identity verified'}
    rules={'verify':({'report','unidentified'},'followup')}
    inferred=[e.fact_id for e in infer_known_facts(api,facts,rules,{'report','identified' if identity_verified else 'unidentified'},tick)]
    assert inferred==([] if identity_verified else ['followup'])
    return inferred


def observed_anonymous_report(c,belief,Rumor,observer,key,name,quality,tick):
    """Publish already-transmitted testimony once; do not spread it again."""
    from datetime import datetime,timedelta
    assert isinstance(quality,(int,float)) and not isinstance(quality,bool) and 0<=quality<=1
    content=f'Unidentified person observed at {name}; identity unverified'
    rumor=Rumor(content,str(observer),(0,0),rumor_id=key,confidence_level=quality,
                timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
    claim,_,observed=publish_rumor_claim(c,belief,rumor,key,observer,evidence_kind='testimony',source_actor=observer,statement=content)
    return rumor,claim,observed.as_dict()


if __name__=='__main__':main()
