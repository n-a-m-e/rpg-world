"""Character projections extracted from migration/recovered/story.py."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from .state import data, dump, row, sha, val

def attitude(r):
    """Projection, not an assertion of friendship or inner state beyond Caerness."""
    if r is None:return 'unknown'
    if r['stance']<=-15 or r['trust']<=-15 or r['resentment']>=35:return 'adverse'
    if r['stance']>=20 or r['trust']>=25:return 'favorable'
    return 'neutral'

class Person:
    def __init__(self,id,name):
        self.id=id;self.name=name;self.relationships={};self.siblings=[]
        self.is_captivated_by=[];self.spouse=None;self.love_interest=None
    @property
    def friends(self):return [p for p,a in self.relationships.items() if a=='favorable']
    def dislikes(self,p):return self.relationships.get(p)=='adverse'
    def likes(self,p):return p is self or self.relationships.get(p)=='favorable'

class Town:
    def __init__(self,people,companies=()):
        self.residents=list(people);self.companies=list(companies)
    def businesses_of_type(self,business_type):
        return [v for v in self.companies if type(v).__name__==business_type]

class CharacterOperations:
    def partners(self,c,actor):
        loc=val(c,'select current_location_id from actors where id=?',(actor,))
        return [r[0] for r in c.execute("""select distinct a.id from kinship_links k join actors a on a.id=k.actor_b_id where k.actor_a_id=? and k.ended_day is null and a.current_location_id=? and a.status='active' order by a.id""",(actor,loc))]

    def learn(self,c,action,actor,signature):
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mem.json'
            n=self.load_memory(prior,p)
            clock=self.clock(c)*1800
            v=self.observe_outcome(n,p,clock,event_type='action',signature=signature,outcome='completed',positive=True,delay=0).predicted_value
            blob=p.read_bytes()
        h=self.store_memory(c,actor,blob)
        c.execute('insert into sched_learning values(?,?,?,?,?)',(action,actor,signature,v,h));return v

    def reward_need(self,c,actor,need,amount,activity,duration=0.5):
        ch=data(c,'select payload from explore_minds where actor=?',(actor,))
        ch['needs'][need]=round(max(0,ch['needs'][need]-amount),2)
        t=self.clock(c);self.recent(ch,{'day':t//48,'hour':t%48/2},activity,duration)
        c.execute('update explore_minds set payload=? where actor=?',(dump(ch),actor))

    def memory(self,c,actor,source,correct=None):
        key=f'information-source:{source}'
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'memory.json'
            n=self.load_memory(prior,p)
            links=n.get_links_for_event(key);previous=links[0].predicted_value if links else None
            if correct is None:return previous
            clock=self.clock(c)*1800
            v=self.observe_outcome(n,p,clock,event_type='tool',signature=key,outcome='report_accuracy',positive=correct,delay=0.).predicted_value
            blob=p.read_bytes();self.store_memory(c,actor,blob)
        return v

    def memory_bias(self,c,actor,signature,scale):
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        if prior is None:return 0.0
        with tempfile.TemporaryDirectory() as d:
            n=self.load_memory(prior,Path(d)/'mem.json')
        links=n.get_links_for_event(signature)
        return round(scale*(sum(x.predicted_value for x in links)/len(links)-0.5),5) if links else 0.0

    def score_action(self,character,world,action):
        return self.api.score_self_directed_action(character,world,action)['score']

    def planning_person(self,c,actor):
        ch=data(c,'select payload from explore_minds where actor=?',(actor,))
        person=self.new_person(str(actor))
        person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue'])
        return person

    def load_memory(self,prior,path):
        n=self.api.NAc()
        if prior:
            assert sha(prior[0])==prior[1]
            path.write_bytes(prior[0]);n.load(str(path),apply_decay=False)
        return n

    def store_memory(self,c,actor,blob):
        h=sha(blob)
        c.execute('insert into explore_memory values(?,?,?) on conflict(actor) do update set memory=excluded.memory,sha256=excluded.sha256',(actor,blob,h))
        return h

    def observe_outcome(self,n,path,clock,*,event_type,signature,outcome,positive,delay,first_link=True):
        with patch('time.time',return_value=clock):
            link=n.observe(event_type=event_type,event_signature=signature,outcome_type='result',outcome_signature=outcome,outcome_valence=self.api.Valence.POSITIVE if positive else self.api.Valence.NEGATIVE,delta_seconds=delay)
            target=n.get_links_for_event(signature)[0] if first_link else link
            target.last_observed=clock
            n.save(str(path),overwrite=True)
        return link


def health_capacity(health,c,actor):
    """Project native Caerness functional capacity into the historical Loom modifier."""
    packet=health.build_health_packet(c,actor)
    return packet,round(8*packet['functional_capacity']/100)


def health_adjusted_preferences(preferences,capacity,activities):
    """Apply the recovered health-adaptation policy only to selected activities."""
    return {name:value*capacity/100 if name in activities else value for name,value in preferences.items()}


def capacity_check(api,actor,bonus,dc,seed):
    """Execute the recovered native Loom challenge without advancing world time."""
    actor=str(actor)
    state={'epoch':0,'worldSeed':0,'entities':{actor:{'properties':{},'tags':[]}}}
    check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonus}'},'dc':{'type':'literal','value':dc},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
    return api.evaluate_action(state,check,api.make_context(state,actor,seed))


def record_expedition_injury(c,health,psych,actor,label='Expedition injury'):
    """Recovered native injury and trauma transition; caller owns the transaction."""
    if not c.in_transaction:raise ValueError('Injury requires an active transaction')
    cid=health.add_condition(c,actor,'injury',label,severity=80,capacity_impact=50,pain_impact=40,recovery_rate_per_30=30,next_review_days=14,metadata={'can_leave_disability':True})
    psych.record_psychological_stressor(c,actor,'trauma',burden=80,source_kind='expedition',source_ref_kind='health_condition',source_ref_id=cid)
    return cid


def health_consequences(c,actor):
    """Read the native physical, psychological and disability consequences."""
    return {'conditions':[dict(x) for x in c.execute('select label,severity,status from health_conditions where actor_id=?',(actor,))],
            'psych':[dict(x) for x in c.execute('select condition_family,severity,status from psychological_conditions where actor_id=?',(actor,))],
            'disabilities':[dict(x) for x in c.execute('select label,status from disabilities where actor_id=?',(actor,))]}


def learned_activity_preferences(preferences,activity,prediction):
    """Recovered political/cooperation learning projection for Aevum."""
    return {**preferences,activity:100*prediction}


def expedition_action_values(solo_probability,team_probability,reliability,reward,cost):
    """Recovered party-value policy: companion participation with solo fallback."""
    if not all(0<=p<=1 for p in (solo_probability,team_probability,reliability)):
        raise ValueError('Invalid probability')
    team_p=reliability*team_probability+(1-reliability)*solo_probability
    solo_ev=solo_probability*reward
    team_ev=team_p*reward/2-cost
    actions=[{'name':k,'action_type':'train','satisfies':{'hunger':max(0,min(100,ev/3))}} for k,ev in [('solo',solo_ev),('team',team_ev)]]
    actions.append({'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}})
    return dict(solo_ev=solo_ev,team_ev=team_ev,actions=actions)


def weighted_expectation(memory,signature):
    """Recover delayed-correction weighting of direct outcomes over reports."""
    links=memory.get_links_for_event(signature)
    weights=[link.observation_count*(2 if link.outcome_type=='result' else 1) for link in links]
    total=sum(weights)
    return sum(link.predicted_value*w for link,w in zip(links,weights))/total if total else .5


def partner_expectation(memory,target):
    """Recover observation-count weighted partner reliability for trade choices."""
    links=memory.get_links_for_event(f'partner:{target}')
    total=sum(x.observation_count for x in links)
    return sum(x.predicted_value*x.observation_count for x in links)/total if total else .5


def procurement_candidates(runtime,world,candidates):
    """Recover competitive procurement choice from native Aevum scores.

    Candidates are eligible actors with current character projections and
    learned work expectations. No contract is awarded by this read-only step.
    """
    results=[]
    for actor,character,prediction in candidates:
        projected=learned_activity_preferences(character['activity_preferences'],'work',prediction)
        ch={**character,'activity_preferences':projected}
        actions=[{'name':'quest','action_type':'work','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'connection':40}}]
        scores={a['name']:runtime.score_action(ch,world,a) for a in actions}
        results.append(dict(actor=actor,scores=scores,choice=max(scores,key=scores.get)))
    eligible=[r for r in results if r['choice']=='quest']
    winner=max(eligible,key=lambda r:(r['scores']['quest']-r['scores']['family'],-r['actor']))['actor'] if eligible else None
    return dict(candidates=results,winner=winner)


def disclosure_decision(runtime,character,world,known_lead,alternative_lead):
    """Recover motivated disclosure versus misdirection from character knowledge."""
    actions=[{'name':'disclose','action_type':'socialize','satisfies':{'connection':40}},{'name':'misdirect','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores={a['name']:runtime.score_action(character,world,a) for a in actions}
    choice=max(scores,key=scores.get)
    return dict(choice=choice,lead=known_lead if choice=='disclose' else alternative_lead,scores=scores)


def learn_search_outcome(runtime,c,actor,source,found):
    """Record an observed search outcome in the existing actor memory.

    Caller must establish the outcome by actual observation and deduplicate it.
    """
    if not c.in_transaction:raise ValueError('Learning requires an active transaction')
    if not isinstance(found,bool):raise ValueError('Verified boolean outcome required')
    prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        memory=runtime.load_memory(prior,path)
        link=runtime.observe_outcome(memory,path,runtime.clock(c)*1800,event_type='social',signature=f'lead:{source}',outcome='search_found',positive=found,delay=1.)
        runtime.store_memory(c,actor,path.read_bytes())
        return link.predicted_value


def learn_mediation_outcome(runtime,c,mediator,success):
    """Record observed mediation results in the existing Maxim actor memory."""
    if not c.in_transaction:raise ValueError('Learning requires an active transaction')
    if not isinstance(success,bool):raise ValueError('Observed boolean outcome required')
    prior=row(c,'select memory,sha256 from explore_memory where actor=?',(mediator,))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        memory=runtime.load_memory(prior,path)
        link=runtime.observe_outcome(memory,path,runtime.clock(c)*1800,event_type='social',signature='manor_mediation',outcome='settlement',positive=success,delay=1.)
        runtime.store_memory(c,mediator,path.read_bytes())
        return link.predicted_value
