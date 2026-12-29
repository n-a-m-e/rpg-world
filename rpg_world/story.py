"""Story recognition, evidence-bounded narrative cues and emotional learning.
Only Caerness SQLite state is authoritative; Talktown and One Sim use projections.
"""
from __future__ import annotations
import json
from collections import Counter
from types import SimpleNamespace as N
from .upstream import source,load_story_recognizer
from .state import data,digest,dump,row,sha,val
from .economy import WorkScheduler

PARENT='d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47'
SCHEMA="""
create table story_config(id integer primary key check(id=1),parent text not null,installed_tick integer not null);
create table story_patterns(id text primary key,kind text not null,subjects text not null,status text not null check(status in ('active','resolved')),first_tick integer not null,changed_tick integer not null,basis text not null);
create table story_pattern_changes(id integer primary key,pattern text references story_patterns(id),tick integer not null,transition text not null,basis text not null);
create table story_contacts(interaction integer primary key references interactions(id),action text unique references sched_actions(id),actor integer references actors(id),target integer references actors(id),invitation_tick integer not null,reply_tick integer,claim integer references information_claims(id),evidence integer references claim_evidence(id),unique(actor,target));
create table story_appraisals(interaction integer primary key references story_contacts(interaction),actor integer references actors(id),tick integer not null,personality text not null,appraisal text not null,moodlet text not null,learning text not null,memory_hash text not null);
create table story_packets(action text primary key references sched_actions(id),actor integer references actors(id),tick integer not null,packet text not null);
create table story_deliveries(actor integer references actors(id),interaction integer references story_contacts(interaction),action text references sched_actions(id),primary key(actor,interaction));
"""

from .characters import attitude, Person, Town, record_actor_outcome, local_contact_responses

class StoryScheduler(WorkScheduler):
    def __init__(self,sources):
        super().__init__(sources)
        from engine import interactions,relationships,turns
        from onesim import emotion
        self.interactions=interactions;self.relationships=relationships;self.turns=turns;self.emotion=emotion
        # Talktown is Python 2. Convert only print-statement syntax, do not replace
        # recognition predicates. The original archive and hashes stay untouched.
        root=source(self.sources,'talktown-*')
        recognizer=load_story_recognizer(root/'drama.py')
        conf={};exec(compile((root/'config/story_recognition_config.py').read_text(),str(root/'config/story_recognition_config.py'),'exec'),conf)
        self.Recognizer=recognizer;self.story_conf=conf['StoryRecognitionConfig']()
    def story_installed(self,c):return row(c,"select 1 from sqlite_master where name='story_config'") is not None
    def install_story(self,c):
        if self.story_installed(c):self.verify_full(c);return
        super().check(c);parent=digest(c);assert parent==PARENT,'Unexpected parent checkpoint'
        c.executescript('begin immediate;'+SCHEMA)
        c.execute('insert into story_config values(1,?,?)',(parent,self.clock(c)))
        self.refresh_patterns(c);self.verify_full(c);c.commit()
    def recognizer(self,people,companies=()):
        return self.Recognizer(N(town=Town(people,companies),config=self.story_conf))
    def world_projection(self,c):
        people={a:Person(a,n) for a,n in c.execute("select id,name from actors where actor_type='character' and status='active' order by id")}
        edges={}
        for r in c.execute("select * from relationships order by actor_a_id,actor_b_id"):
            a,b=r['actor_a_id'],r['actor_b_id']
            if a not in people or b not in people:continue
            people[a].relationships[people[b]]=attitude(r)
            edges[a,b]={k:r[k] for k in ('id','actor_a_id','actor_b_id','stance','trust','resentment','updated_day')}
        kin={}
        for r in c.execute("select id,actor_a_id,actor_b_id from kinship_links where kin_kind='sibling' and ended_day is null order by id"):
            i,a,b=r
            if a in people and b in people:people[a].siblings.append(people[b]);kin.setdefault(tuple(sorted((a,b))),[]).append(i)
        # Competitors share a live commodity/location, not just a broad industry label.
        # Integration calibration enterprises are not fictional story rival businesses.
        markets={}
        for e,a,loc,g in c.execute("""select distinct e.id,e.owner_actor_id,e.location_id,s.good_id from civilian_enterprises e
          join commercial_stock s on s.enterprise_id=e.id and s.location_id=e.location_id
          where e.status in ('active','strained') and s.quantity>0 and e.owner_actor_id is not null
          and e.id not in (select enterprise from sched_accounts union select enterprise from work_sites union select escrow from work_config)
          order by e.location_id,s.good_id,e.id"""):
            if a in people:markets.setdefault((loc,g),[]).append((e,a))
        companies=[];types={}
        for (loc,g),participants in markets.items():
            ty=types.setdefault((loc,g),type(f'Market_{loc}_{g}',(),{}))
            for e,a in participants:
                co=ty();co.owner=N(person=people[a]);co.id=e;companies.append(co)
                # Legacy result objects expect an occupation.company for formatting.
                # Supply an actual owned company; authoritative rival-market provenance
                # below is built from live stock/owner pairs, not this display field.
                if not hasattr(people[a],'occupation'):people[a].occupation=N(company=co)
        return people,edges,kin,markets,companies
    def patterns(self,c):
        people,edges,kin,markets,companies=self.world_projection(c)
        rec=self.recognizer(people.values(),companies)
        output={}
        tests=[('asymmetric_attitudes',rec._excavate_asymmetric_friendships),
               ('mutual_animosity',rec._excavate_rivalries),
               ('sibling_animosity',rec._excavate_sibling_rivalries),
               ('many_adverse_relationships',rec._excavate_misanthropes),
               ('market_rivalry',rec._excavate_business_owner_rivalries)]
        for kind,method in tests:
            for found in method():
                ids=[p.id for p in found.subjects]
                if kind!='asymmetric_attitudes':ids=sorted(set(ids))
                if kind=='market_rivalry' and (len(ids)!=2 or not all(people[a].dislikes(people[b]) for a,b in (ids,ids[::-1]))):continue
                basis={}
                if kind=='many_adverse_relationships':
                    a=ids[0];basis['relationships']=[edges[a,p.id] for p in people[a].relationships if people[a].dislikes(p)]
                else:
                    a,b=ids;basis['relationships']=[edges[x,y] for x,y in ((a,b),(b,a)) if (x,y) in edges]
                if kind=='sibling_animosity':basis['kinship_ids']=kin[tuple(ids)]
                if kind=='market_rivalry':
                    basis['markets']=[{'location':loc,'good':g,'enterprises':[[e,a] for e,a in part if a in ids]} for (loc,g),part in markets.items() if set(ids)<=set(a for _,a in part)]
                key=kind+':'+':'.join(map(str,ids))
                output[key]={'kind':kind,'subjects':ids,'basis':basis}
        return dict(sorted(output.items()))
    def refresh_patterns(self,c):
        tick=self.clock(c);new=self.patterns(c);old={r['id']:r for r in c.execute('select * from story_patterns')}
        counts=Counter()
        for key,v in new.items():
            basis=dump(v['basis']);r=old.get(key)
            if r is None:
                c.execute("insert into story_patterns values(?,?,?,'active',?,?,?)",(key,v['kind'],dump(v['subjects']),tick,tick,basis));transition='recognized'
            elif r['status']=='resolved' or r['basis']!=basis:
                transition='reopened' if r['status']=='resolved' else 'updated'
                c.execute("update story_patterns set status='active',changed_tick=?,basis=? where id=?",(tick,basis,key))
            else:continue
            counts[transition]+=1;c.execute('insert into story_pattern_changes(pattern,tick,transition,basis) values(?,?,?,?)',(key,tick,transition,basis))
        for key,r in old.items():
            if key not in new and r['status']=='active':
                c.execute("update story_patterns set status='resolved',changed_tick=? where id=?",(tick,key))
                c.execute("insert into story_pattern_changes(pattern,tick,transition,basis) values(?,?,'resolved',?)",(key,tick,r['basis']));counts['resolved']+=1
        return dict(counts)
    def mood(self,c,a):
        # Caerness does not supply calibrated Big Five scores for these actors.
        # Use One Sim's documented neutral defaults rather than infer them from biography.
        base=self.emotion.baseline({})
        entries=[json.loads(p) for p, in c.execute('select moodlet from story_appraisals where actor=? order by tick,interaction',(a,))]
        live=self.emotion.prune(entries,self.clock(c));pad=self.emotion.fold(live,base,self.clock(c))
        return {'pad':[round(x,5) for x in pad],'moodlets':live,'personality_source':'One Sim neutral defaults; no native Big Five scores'}
    def learning_bias(self,c,a):
        return self.memory_bias(c,a,'social:invitation',100)

    def candidates(self,c,a):
        if row(c,"select 1 from story_contacts x join interactions i on i.id=x.interaction where x.actor=? and i.status='pending'",(a,)):return {}
        loc=val(c,'select current_location_id from actors where id=?',(a,))
        if loc is None or val(c,'select status from actors where id=?',(a,))!='active':return {}
        out={}
        for r in c.execute("""select r.*,b.name target_name from relationships r join actors b on b.id=r.actor_b_id
             where actor_a_id=? and b.status='active' and b.actor_type='character' and b.current_location_id=?
             and not exists(select 1 from story_contacts x where x.actor=r.actor_a_id and x.target=r.actor_b_id)
             order by actor_b_id""",(a,loc)):
            if attitude(r)=='favorable' and r['familiarity']>=20:
                out[r['actor_b_id']]={'target':r['actor_b_id'],'name':r['target_name'],'relationship':r['id'],'own_stance':r['stance'],'own_trust':r['trust'],'own_familiarity':r['familiarity']}
        return out
    def decide(self,c,a):
        d=super().decide(c,a)
        ch=data(c,'select payload from explore_minds where actor=?',(a,))
        # Use own experiences and mood, not Talktown's omniscient index.
        mood=self.mood(c,a);learned=self.learning_bias(c,a);ch.setdefault('activity_preferences',{})['social']=learned+10*mood['pad'][0]
        d['social_context']={'learned_preference':learned,'own_pad':mood['pad'],'candidates':{}}
        if ch['needs']['social']>=10:
            for target,v in self.candidates(c,a).items():
                name=f'social:invite:{target}';t=self.clock(c)
                score=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':name,'action_type':'social','satisfies':{'social':30}})
                # Personal preference among familiar, favorably regarded contacts.
                d['scores'][name]=score+(v['own_stance']+v['own_trust'])/20
                d['social_context']['candidates'][name]=v
            d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        return d
    def social_action(self,c,action,a,d):
        target=int(d['selected'].split(':')[-1]);v=self.candidates(c,a).get(target)
        assert v==d['social_context']['candidates'][d['selected']]
        tick=self.clock(c);day=tick//48
        # A local invitation/response, not a purported physical meeting.
        # Explicit one-day local message-response calibration, no artificial time jump.
        i=self.interactions.create_interaction(c,a,target,'conversation',day,urgency=2,stakes=1,terms={'purpose':'a voluntary social check-in','story_local_invitation':True},rationale='Own favorable familiar relationship plus current social motivation',response_due_day=day+1)
        assert val(c,'select status from interactions where id=?',(i,))=='pending'
        c.execute('insert into story_contacts(interaction,action,actor,target,invitation_tick) values(?,?,?,?,?)',(i,action,a,target,tick))
        self.advance(c,1)
        return {'status':'invited','interaction':i,'target':target,'due_day':day+1,'duration':1,'physical_meeting':False}
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        if self.story_installed(c):
            with local_contact_responses(self.interactions,self.relationships,'story_contacts',
                    'Local invitation could not be delivered to the intended recipient.'):
                super().advance(c,n,sleep_actor,skip_actor)
            self.collect_replies(c)
        else:super().advance(c,n,sleep_actor,skip_actor)
    def collect_replies(self,c):
        tick=self.clock(c);day=tick//48
        for j in c.execute("""select x.*,i.status,i.resolved_day,i.recipient_actor_id from story_contacts x
               join interactions i on i.id=x.interaction where x.reply_tick is null and i.status!='pending' order by i.resolved_day,i.id""").fetchall():
            i,a,b,status=j['interaction'],j['actor'],j['target'],j['status']
            if status=='cancelled':
                c.execute('update story_contacts set reply_tick=? where interaction=?',(tick,i));continue
            assert status in ('accepted','rejected') and j['resolved_day']<=day
            # Native response action is direct evidence of the answer, not of the recipient's private motives.
            proof=row(c,"select id,action_type from interaction_actions where interaction_id=? and actor_id=? and action_type in ('accept','reject') order by id desc limit 1",(i,b))
            assert proof and proof[1]==('accept' if status=='accepted' else 'reject')
            an,bn=[val(c,'select name from actors where id=?',(x,)) for x in (a,b)]
            statement=f"{bn} {'accepted' if status=='accepted' else 'declined'} {an}'s invitation to talk."
            from .information import EvidenceOperations
            cid,eid=EvidenceOperations.record_reply(self,c,i,statement,b,(a,b),proof[0],status,day)
            c.execute('update story_contacts set reply_tick=?,claim=?,evidence=? where interaction=?',(tick,cid,eid,i))
            # Distinguish felt response from objective event; never turn a refusal into proof of hostility.
            emotion=self.emotion;personality={};app=emotion.appraise({'event':True,'event_valence':.35 if status=='accepted' else -.35,'event_agency':'other'},personality)
            label=emotion.label_emotion(app);dp=app['desirability'];deltas=emotion.pad_deltas(label,dp)
            moodlet=emotion.moodlet(label,statement,*deltas,tick,48)
            link,h=record_actor_outcome(self,c,a,clock=tick*1800,event_type='action',signature='social:invitation',
                outcome=status,positive=status=='accepted',delay=(tick-j['invitation_tick'])*1800,first_link=False)
            c.execute('insert into story_appraisals values(?,?,?,?,?,?,?,?)',(i,a,tick,dump(personality),dump(app),dump(moodlet),dump({'signature':'social:invitation','outcome':status,'prediction':link.predicted_value}),h))
            # The reply is social contact but is not evidence of a physical meeting.
            # Acceptance gives a modest benefit; rejection gives no fictitious social fulfillment.
            if status=='accepted':self.reward_need(c,a,'social',10,'social',.5)
    def visible_cues(self,c,observer):
        """Independent subjective projection. Never consult global pattern membership."""
        out=[]
        witnesses=c.execute("""select x.*,i.status,k.proposition_text,b.confidence,b.stance
            from story_contacts x join interactions i on i.id=x.interaction
            join information_claims k on k.id=x.claim
            join actor_evidence_access a on a.evidence_id=x.evidence and a.actor_id=?
            join actor_beliefs b on b.actor_id=a.actor_id and b.claim_id=x.claim
            where b.stance='accepts' and a.received_day<=? order by x.reply_tick,x.interaction""",(observer,self.clock(c)//48)).fetchall()
        for r in witnesses:
            if observer not in (r['actor'],r['target']):continue # direct participants only; transmission is a later milestone
            cu={'interaction':r['interaction'],'claim':r['claim'],'evidence':r['evidence'],'type':'observed_reply','confidence':r['confidence'],'text':r['proposition_text']}
            # The participant's own favorable attitude and actual declined response can
            # be recognized by the SAME Talktown asymmetry predicate, but the adverse
            # edge here is a *behavioral signal*, not access to the other person's feelings.
            if observer==r['actor'] and r['status']=='rejected':
                own=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(observer,r['target']))
                if attitude(own)=='favorable':
                    p=Person(observer,'observer');q=Person(r['target'],'recipient')
                    p.relationships[q]='favorable';q.relationships[p]='adverse'
                    recognizer=self.recognizer([p,q])
                    if recognizer._excavate_asymmetric_friendships():
                        cu['type']='possible_asymmetric_attitude'
                        cu['text']+=' The reply may indicate a mismatch in attitudes, but does not establish how the other person feels.'
            out.append(cu)
        return out
    def scene(self,c,a):
        return {'actor':a,'tick':self.clock(c),'day':self.sim.current_day(c),'location':val(c,'select current_location_id from actors where id=?',(a,)),'mood':self.mood(c,a),'visible_story_cues':self.visible_cues(c,a)}
    def packet(self,c,action,a,out):
        scene=self.scene(c,a);loc=scene['location'];new=[v for v in scene['visible_story_cues'] if not row(c,'select 1 from story_deliveries where actor=? and interaction=?',(a,v['interaction']))]
        new=new[:2] # The native template displays at most two cues; retain others for subsequent delivery.
        for v in new:c.execute('insert into story_deliveries values(?,?,?)',(a,v['interaction'],action))
        news=[]
        if hasattr(self,'pending_news_cues'):
            news=self.pending_news_cues(c,a,2-len(new))
            for v in news:c.execute('insert into news_deliveries values(?,?,?)',(a,v['claim'],action))
        # Native narration contract, no irreversible camera transfer and no private NPC state.
        post={'location':{'name':val(c,'select name from locations where id=?',(loc,)) if loc else 'an unknown location'},'attention_cues':[{'cue_type':'reminder','text':v['text']} for v in new+news],'known_rumours':[],'embodiment':{'subjective_mood':scene['mood']},'story_evidence':new+news}
        summary='A local invitation was sent.' if out['selected'].startswith('social:') and out['outcome']['status']=='invited' else 'The day continues.'
        if out['selected']=='aid:collect' and out['outcome']['status']=='completed':summary='A ration of existing grain was received from the local employer. No meal has been eaten yet.'
        elif out['selected']=='meal' and out['outcome']['status']=='completed':summary='A meal was prepared and eaten.'
        elif out['selected']=='market:delivery' and out['outcome']['status']=='completed':summary='A local seller delivered paid grain to the hungry character; it has not yet been eaten.'
        elif out['selected'].startswith('work:deliver:') and out['outcome']['status']=='completed':summary='The completed work was delivered and the funded wages were paid.'
        if out['selected'].startswith('news:exchange:') and out['outcome']['status']=='invited':summary='A local request to exchange news was sent.'
        envelope=self.turns.build_narration_envelope('',{}, {'summary':summary},post)
        narration=self.turns.TemplateNarratorProvider().narrate(envelope)
        payload={'scene':scene,'new_cues':new,'news_cues':news,'narration_envelope':envelope,'narration':narration}
        c.execute('insert into story_packets values(?,?,?,?)',(action,a,self.clock(c),dump(payload)))
        return {'new_cues':new,'news_cues':news,'mood':scene['mood']['pad'],'narration':narration}
    def step(self,c,action,actor=None,dc=12):
        if self.action_exists(c,action):return super().step(c,action,actor,dc)
        out=super().step(c,action,actor,dc)
        self.refresh_patterns(c);out['story']=self.packet(c,action,out['actor'],out)
        self.complete_action(c,action,out)
        self.check(c)
        return json.loads(dump(out))
    def check(self,c):
        super().check(c)
        if not self.story_installed(c):return
        for r in c.execute('select x.*,i.status,i.proposer_actor_id,i.recipient_actor_id from story_contacts x join interactions i on i.id=x.interaction'):
            assert (r['actor'],r['target'])==(r['proposer_actor_id'],r['recipient_actor_id'])
            if r['reply_tick'] is None:assert r['status']=='pending' and r['claim'] is None and r['evidence'] is None
            elif r['status']=='cancelled':assert r['claim'] is None and r['evidence'] is None
            else:
                assert r['status'] in ('accepted','rejected') and r['reply_tick']<=self.clock(c)
                assert row(c,'select 1 from story_appraisals where interaction=?',(r['interaction'],))
                assert all(row(c,'select 1 from actor_evidence_access where actor_id=? and evidence_id=?',(a,r['evidence'])) for a in (r['actor'],r['target']))
        assert not c.execute('select p.action from story_packets p join sched_actions a on a.id=p.action where p.actor!=a.actor or p.tick!=json_extract(a.result,\'$.tick_after\')').fetchall()
    def verify_full(self,c):
        self.check(c);live={r['id']:{'kind':r['kind'],'subjects':json.loads(r['subjects']),'basis':json.loads(r['basis'])} for r in c.execute("select * from story_patterns where status='active'")}
        assert live==self.patterns(c),'Stale derived story index'
    def summary_story(self,c):
        out=super().summary(c);out['story_parent']=val(c,'select parent from story_config')
        out['patterns']={k:n for k,n in c.execute("select kind,count(*) from story_patterns where status='active' group by kind order by kind")}
        out['pattern_transitions']={k:n for k,n in c.execute('select transition,count(*) from story_pattern_changes group by transition')}
        out['contacts']=[dict(r) for r in c.execute('select x.*,i.status,i.resolved_day from story_contacts x join interactions i on i.id=x.interaction order by x.interaction')]
        out['packets']=val(c,'select count(*) from story_packets');return out

def main(argv=None):
    from .runtime import scheduler_cli
    return scheduler_cli(argv,{'story':StoryScheduler},default_layer='story')


def register_ritual_obligation(c,religion,actor,day,tradition,label,*,practice_intensity=60,due_after=5,reputation_stakes=None):
    """Apply native affiliation and obligation; caller selects the ritual."""
    religion.set_affiliation(c,actor,tradition,practice_intensity=practice_intensity)
    options={} if reputation_stakes is None else {'reputation_stakes':reputation_stakes}
    return religion.add_obligation(c,label,obligation_kind='ritual',due_day=day+due_after,actor_id=actor,tradition=tradition,**options)


def register_ritual(c,religion,actor,location,day,tradition,label,*,practice_intensity=60,due_after=5,recurrence_days=7,reputation_stakes=20,observance_label=None):
    """Recovered native religious obligation and recurring observance transition."""
    if not c.in_transaction:raise ValueError('Ritual registration requires an active transaction')
    obligation=register_ritual_obligation(c,religion,actor,day,tradition,label,practice_intensity=practice_intensity,
                                        due_after=due_after,reputation_stakes=reputation_stakes)
    observance=religion.add_observance(c,tradition,label if observance_label is None else observance_label,
                                    due_day=day+due_after,recurrence_days=recurrence_days,location_id=location)
    return obligation,observance


def ritual_consequences(c,actor,obligation,observance):
    record=row(c,'select status,fulfilled_day from religious_obligations where id=?',(obligation,))
    reputation=row(c,"select value from social_reputation where subject_kind='actor' and subject_id=? and domain='religious_reliability'",(actor,))
    return {'obligation':dict(record) if record else None,
            'observance_days':[x[0] for x in c.execute('select day from religious_observance_instances where observance_id=? order by day',(observance,))],
            'reputation':reputation[0] if reputation else None}


def mediation_consequences(runtime,c,relationships,actor,partner,day,event_id,resolution):
    """Apply a completed mediation to existing relationships and Maxim memory.

    Caller validates the event, action receipt and participant access.
    """
    if not c.in_transaction:raise ValueError('Mediation requires an active transaction')
    success=resolution[0]=='full_success'
    results={}
    for a,b in ((actor,partner),(partner,actor)):
        link,checksum=record_actor_outcome(runtime,c,a,event_type='social',signature=f'cooperate:{b}',
            outcome='settlement',positive=success,delay=1.)
        if success:relationships.record_relationship_effect(c,a,b,day,source_kind='mediation',source_id=event_id,summary='Full settlement',stance_delta=8,trust_delta=5)
        results[a]={'prediction':link.predicted_value,'memory_hash':checksum}
    return results


def discovery_encounters(check_encounters,location,known_facts,encounters):
    """Evaluate recovered native knowledge-gated story triggers.

    Only facts actually available to the acting character may be supplied.
    """
    state={'player':{'location':location,'knowledge':[{'id':fact} for fact in known_facts]},'encounters':encounters}
    return [encounter['id'] for encounter in check_encounters(state)]


def rivalry_mediation_decision(runtime,c,mediator,character,memory,pair):
    """Recover learned mediation choice against competing family duties."""
    from .characters import weighted_expectation,learned_activity_preferences
    key='mutual_animosity:'+':'.join(map(str,sorted(pair)))
    if key not in runtime.patterns(c):return None
    prediction=weighted_expectation(memory,'manor_mediation')
    projected={**character,'activity_preferences':learned_activity_preferences(character['activity_preferences'],'socialize',prediction)}
    tick=runtime.clock(c)
    actions=[{'name':'mediate','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores={a['name']:runtime.score_action(projected,{'day':tick//48,'hour':tick%48/2},a) for a in actions}
    return dict(mediator=mediator,subjects=sorted(pair),prediction=prediction,scores=scores,choice=max(scores,key=scores.get))


def resolve_rivalry(runtime,c,relationships,pair,day,event_id,resolution):
    """Recover native relationship effects and re-evaluate existing story patterns."""
    if not c.in_transaction:raise ValueError('Mediation requires an active transaction')
    a,b=sorted(pair)
    if a==b:raise ValueError('Distinct participants required')
    key=f'mutual_animosity:{a}:{b}'
    before=runtime.patterns(c)
    if key not in before:raise ValueError('No current rivalry')
    apply_mediation_relationship_effects(c,relationships,(a,b),day,event_id,resolution)
    changes=runtime.refresh_patterns(c)
    after=runtime.patterns(c)
    return dict(resolved=sorted(set(before)-set(after)),new=sorted(set(after)-set(before)),rivalry_remaining=key in after,changes=changes)


def mediation_feedback(runtime,c,relationships,mediator,pair,day,event_id,resolution):
    """Apply rivalry consequences and mediator learning in the same transaction.

    Caller validates and deduplicates the native mediation event.
    """
    from .characters import learn_mediation_outcome
    result=resolve_rivalry(runtime,c,relationships,pair,day,event_id,resolution)
    result['prediction']=learn_mediation_outcome(runtime,c,mediator,resolution[0]=='full_success')
    return result



def apply_mediation_relationship_effects(c,relationships,pair,day,event_id,resolution):
    """Apply native reciprocal relationship effects only on a successful result."""
    a,b=pair
    if a==b:raise ValueError('Distinct participants required')
    if resolution[0]!='full_success':return False
    for source,target in ((a,b),(b,a)):
        relationships.record_relationship_effect(c,source,target,day,source_kind='mediation',source_id=event_id,
            summary=resolution[1],stance_delta=8,trust_delta=5)
    return True

def manor_report_projection(world):
    """Read the specialist manor report, not remote objective NPC knowledge."""
    households=world.active_households()
    return households,sum(x.unrest for x in households)/len(households),world.manor.reeve_report


def manor_policy_snapshot(world):
    households=world.active_households()
    return dict(unrest=sum(x.unrest for x in households)/len(households),
        rent=world.manor.rent_level,grievances=sum(world.grievance_weight(x) for x in households),month=world.t)


def apply_manor_policy(world,lord_options,resolve_lord,action):
    """Apply a selected native option; selection policy remains caller-owned."""
    option=next(x for x in lord_options(world) if x['action']==action)
    resolve_lord(world,[option])
    return option


def present_joint_invitation(c,opportunity,actor,partner,*,quantity,good,reward_share,metadata=None):
    if actor==partner or quantity<=0 or not 0<=reward_share<=1:raise ValueError('Invalid invitation')
    meta=dict(metadata or {},reward_share=reward_share)
    pid=opportunity.create_proposal(c,actor,'commission','trade','Joint expedition invitation',target_actor_id=partner,metadata=meta)
    opportunity.add_term(c,pid,'supply_commitment',value={'quantity':quantity,'good':good})
    return pid,opportunity.present_proposal(c,pid)




def historical_social_projection(c,recognizer):
    """Read the historical all-actor relationship view, with directed asymmetry."""
    from .characters import legacy_relationship_projection
    from .environment import colocated_pairs
    people,rows=legacy_relationship_projection(c,all_actors=True,ordered=True)
    rec=recognizer(N(town=N(residents=list(people.values()))))
    pairs=sorted({tuple(sorted(x.id for x in e.subjects)) for e in rec._excavate_rivalries()})
    asym=sorted({tuple(x.id for x in e.subjects) for e in rec._excavate_asymmetric_friendships()})
    return dict(rivalries=pairs,asymmetric_friendships=asym,
                local_rivalries=colocated_pairs(c,pairs),
                relationship_hash=sha(json.dumps(rows)))


def social_interaction_candidates(c,projection,tick):
    """Only co-located actors can receive proposed social interactions."""
    from .environment import colocated_pairs,current_actor_location
    out=[]
    for kind,pairs in [('mediation',projection['local_rivalries']),('friendship_conversation',projection['asymmetric_friendships'])]:
        for a,b in colocated_pairs(c,pairs):
            for x,y in ((a,b),(b,a)):
                out.append(dict(key=f'{kind}:{x}:{y}',actor=x,target=y,location=current_actor_location(c,x),
                                kind=kind,tick=tick,source=projection['relationship_hash']))
    return sorted(out,key=lambda x:x['key'])




def resolve_dream_projection(world,target,theme,strength,day,*,explicit_previous=False):
    """Resolve an external dream on a disposable specialist view, not the Caerness clock."""
    if explicit_previous:world.day=day-1
    world.create_intervention(kind='dream',target_id=target,theme=theme,suggested_action='train',strength=strength)
    world.day=day
    return world.resolve_interventions()[0]


def knowledge_gated_encounters(check_encounters,location,facts,definitions):
    """Construct knowledge-gated trigger definitions and evaluate only known facts."""
    return discovery_encounters(check_encounters,location,facts,
        [{'id':key,'location':location,'conditions':[{'type':'knows_fact','fact_id':fact}]} for key,fact in definitions])


def match_discovery(graph,materials,known,*,enabled=True):
    """A specialist material match is a candidate, not discovery proof."""
    return graph.match(materials,known) if enabled else None


def observed_discovery_claim(c,belief,actor,key,event,statement,summary):
    """Publish a discovery only with a caller-verified successful native event."""
    from .information import observe_testimony
    cid=belief.ensure_claim(c,key,statement,authoritative_event_id=event)
    _,observed=observe_testimony(c,belief,cid,actor,evidence_kind='observation',summary=summary,reliability=1.)
    return observed


if __name__=='__main__':main()
