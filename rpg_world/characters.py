"""Character projections extracted from migration/recovered/story.py."""
import tempfile
from contextlib import contextmanager, ExitStack
from pathlib import Path
from unittest.mock import patch
from .state import data, dump, row, sha, val

@contextmanager
def learning_clock(clock, *, nanoseconds=False):
    """Scope historical Maxim clock overrides; None preserves wall time.

    Process-global patches require serialized execution, as before.
    """
    with ExitStack() as stack:
        if clock is not None:
            stack.enter_context(patch('time.time', return_value=clock))
            if nanoseconds:
                stack.enter_context(patch('time.time_ns', return_value=int(clock * 1e9)))
        yield

def restore_memory(factory, prior, path):
    """Restore verified specialist memory without applying elapsed-time decay."""
    n = factory()
    if prior:
        blob, checksum = prior
        assert sha(blob) == checksum
        path.write_bytes(blob)
        n.load(str(path), apply_decay=False)
    return n

def persist_memory(c, actor, blob, *, historical=False, mode='upsert'):
    """Persist exact memory bytes and checksum; caller owns the transaction.

    Historical schemas retain their original insert/replace/update semantics.
    """
    h = sha(blob)
    if not historical and mode == 'upsert':
        sql = 'insert into explore_memory values(?,?,?) on conflict(actor) do update set memory=excluded.memory,sha256=excluded.sha256'
    elif historical and mode == 'upsert':
        sql = 'insert into integration_actor_memory values(?,?,?) on conflict(actor_id) do update set memory=excluded.memory,sha256=excluded.sha256'
    elif historical and mode == 'insert':
        sql = 'insert into integration_actor_memory values(?,?,?)'
    elif historical and mode == 'replace':
        sql = 'insert or replace into integration_actor_memory values(?,?,?)'
    elif historical and mode == 'update':
        c.execute('update integration_actor_memory set memory=?,sha256=? where actor_id=?', (blob,h,actor))
        return h
    else:
        raise ValueError('Unsupported memory persistence mode')
    c.execute(sql, (actor,blob,h))
    return h

def observe_memory_snapshot(memory,path,clock,*,event_type,signature,outcome,valence,delay,
                            first_link=True):
    """Record an observed result and persist exact specialist memory bytes."""
    with learning_clock(clock):
        link=observe_result(memory,signature,outcome,valence,delay=delay,event_type=event_type)
        target=memory.get_links_for_event(signature)[0] if first_link else link
        target.last_observed=clock
        memory.save(str(path),overwrite=True)
    return link


def supplier_allocation_feedback(memory,valence,supplier,actual,expected):
    """Learn from the measured quantity delivered by a supplier."""
    key=f'supplier:{supplier}'
    memory.observe(event_type='trade',event_signature=key,outcome_type='allocation',
                   outcome_signature='received',outcome_valence=valence.POSITIVE if actual>=expected else valence.NEGATIVE,
                   delta_seconds=1.)
    return memory.get_links_for_event(key)[0].predicted_value


def score_named_actions(score, character, world_factory, actions):
    """Score named actions in input order with a fresh world context per action."""
    return {action['name']: score(character, world_factory(), action)['score'] for action in actions}


def historical_procurement_scores(score, day):
    """Evaluate the recovered procurement-versus-family decision using Aevum."""
    character = {"needs": {"hunger": 80, "family_responsibility": 50},
                 "traits": {"rule_obedience": 0},
                 "activity_preferences": {"train": 57, "family_duty": 50},
                 "recent_actions": []}
    actions = [{"name": "contract", "action_type": "train", "satisfies": {"hunger": 40}},
               {"name": "family", "action_type": "family_duty", "satisfies": {"family_responsibility": 40}}]
    scores = score_named_actions(score, character, lambda: {"day": day, "hour": 10}, actions)
    assert max(scores, key=scores.get) == "contract"
    return scores

def legacy_relationship_projection(c,*,all_actors=False,ordered=False):
    """Project the original stance thresholds, retaining optional actor/order policies."""
    class LegacyPerson:
        def __init__(self,id):
            self.id=id;self.relationships={};self.friends=[]
        def dislikes(self,other):
            return self.relationships.get(other,0)<-10
        def __str__(self):
            return str(self.id)
    people={i:LegacyPerson(i) for i, in c.execute('select id from actors')} if all_actors else {}
    rows=[tuple(r) for r in c.execute('select actor_a_id,actor_b_id,stance from relationships'+(' order by 1,2' if ordered else ''))]
    for a,b,v in rows:
        for i in (a,b):
            if i not in people:
                if all_actors:raise KeyError(i)
                people[i]=LegacyPerson(i)
        people[a].relationships[people[b]]=v
    for x in people.values():
        x.friends=[y for y,v in x.relationships.items() if v>20]
    return people,rows


def historical_drama_recognition(c, recognizer, methods=('_excavate_rivalries','_excavate_asymmetric_friendships')):
    """Historical stance-only projection; preserve recognizer ordering and duplicates."""
    from types import SimpleNamespace as N
    people,_=legacy_relationship_projection(c)
    r=recognizer(N(town=N(residents=list(people.values()))))
    return {k:[sorted(x.id for x in e.subjects) for e in getattr(r,k)()] for k in methods}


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
        return [r[0] for r in colocated_kin(c,actor,active_only=True)]


    def learn(self,c,action,actor,signature):
        link,h=record_actor_outcome(self,c,actor,event_type='action',signature=signature,outcome='completed',positive=True,delay=0)
        v=link.predicted_value
        c.execute('insert into sched_learning values(?,?,?,?,?)',(action,actor,signature,v,h));return v

    def reward_need(self,c,actor,need,amount,activity,duration=0.5):
        ch=data(c,'select payload from explore_minds where actor=?',(actor,))
        ch['needs'][need]=round(max(0,ch['needs'][need]-amount),2)
        t=self.clock(c);self.recent(ch,{'day':t//48,'hour':t%48/2},activity,duration)
        c.execute('update explore_minds set payload=? where actor=?',(dump(ch),actor))

    def memory(self,c,actor,source,correct=None):
        key=f'information-source:{source}'
        if correct is not None:
            link,_=record_actor_outcome(self,c,actor,event_type='tool',signature=key,outcome='report_accuracy',positive=correct,delay=0.)
            return link.predicted_value
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        with tempfile.TemporaryDirectory() as d:
            n=self.load_memory(prior,Path(d)/'memory.json')
            links=n.get_links_for_event(key)
            return links[0].predicted_value if links else None

    def memory_bias(self,c,actor,signature,scale):
        n=read_actor_memory(self,c,actor)
        if n is None:return 0.0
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
        return restore_memory(self.api.NAc, prior, path)

    def store_memory(self,c,actor,blob):
        return persist_memory(c,actor,blob)

    def observe_outcome(self,n,path,clock,*,event_type,signature,outcome,positive,delay,first_link=True):
        return observe_memory_snapshot(n,path,clock,event_type=event_type,signature=signature,
            outcome=outcome,valence=self.api.Valence.POSITIVE if positive else self.api.Valence.NEGATIVE,
            delay=delay,first_link=first_link)


@contextmanager
def local_contact_responses(interactions,relationships,table,undeliverable):
    """Correct recipient perspective only for recorded local contact types.

    Nested layer handlers forward unowned requests to the previously installed
    handler. The native response and relationship functions are restored even
    when a day transition fails.
    """
    if table not in ('story_contacts','news_contacts'):
        raise ValueError('Unknown local contact table')
    original=interactions._social_response
    def response(c,interaction,day):
        contact=row(c,f'select * from {table} where interaction=?',(interaction['id'],))
        if contact is None:return original(c,interaction,day)
        locations=[tuple(row(c,'select current_location_id,status from actors where id=?',(a,)))
                   for a in (contact['actor'],contact['target'])]
        if locations[0]!=locations[1] or locations[0][1]!='active' or locations[0][0] is None:
            c.execute("update interactions set status='cancelled',resolved_day=?,resolution_summary=? where id=?",
                      (day,undeliverable,interaction['id']))
            return interactions.InteractionResult(interaction['id'],'cancelled','undelivered',undeliverable)
        with patch.object(interactions,'relationship_view',lambda conn,x,y:relationships.relationship_view(conn,y,x)):
            return original(c,interaction,day)
    with patch.object(interactions,'_social_response',response):
        yield


def health_capacity(health,c,actor):
    """Project native Caerness functional capacity into the historical Loom modifier."""
    packet=health.build_health_packet(c,actor)
    return packet,round(8*packet['functional_capacity']/100)


def health_adjusted_preferences(preferences,capacity,activities):
    """Apply the recovered health-adaptation policy only to selected activities."""
    return {name:value*capacity/100 if name in activities else value for name,value in preferences.items()}


def loom_state(actors,*,epoch=0,world_seed=0):
    """Create the explicit specialist rule context, not an independent clock."""
    return {'epoch':epoch,'worldSeed':world_seed,'entities':{str(a):{'properties':{},'tags':[]} for a in actors}}


def loom_check_spec(bonus,dc,*,unmodified_equation=False):
    """Keep original Loom expression semantics for no-modifier checks."""
    return {'type':'check','roll':{'type':'dice','equation':'1d20' if unmodified_equation else f'1d20+{bonus}'},
           'dc':{'type':'literal','value':dc},
           'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}


def roll_in_state(state,actor,bonus,dc,seed,evaluate_action,make_context,*,unmodified_equation=False):
    """Native Loom rule, preserving the complete supplied entity context."""
    check=loom_check_spec(bonus,dc,unmodified_equation=unmodified_equation)
    return evaluate_action(state,check,make_context(state,str(actor),seed))


def capacity_check(api,actor,bonus,dc,seed,*,epoch=0,world_seed=0):
    """Execute the recovered native Loom challenge without advancing world time."""
    return roll_in_state(loom_state([actor],epoch=epoch,world_seed=world_seed),actor,bonus,dc,seed,
                         api.evaluate_action,api.make_context)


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


def expedition_action_values(solo_probability,team_probability,reliability,reward,cost,*,model="historical"):
    """Party-value policies: historical formula or corrected solo fallback payoff."""
    if not all(0<=p<=1 for p in (solo_probability,team_probability,reliability)):
        raise ValueError('Invalid probability')
    team_p=reliability*team_probability+(1-reliability)*solo_probability
    solo_ev=solo_probability*reward
    if model=="corrected":
        team_ev=reliability*(team_probability*reward/2-cost)+(1-reliability)*solo_ev
    elif model=="historical":
        team_ev=team_p*reward/2-cost
    else:
        raise ValueError("Invalid expedition value model")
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


def procurement_candidates(runtime,world,candidates,*,historical=False):
    """Recover competitive procurement choice from native Aevum scores.

    Candidates are eligible actors with current character projections and
    learned work expectations. Historical replay uses a fresh context per score,
    reports the prior memory value and preserves input-order ties. No contract
    is awarded by this read-only step.
    """
    results=[]
    for actor,character,prediction in candidates:
        projected=learned_activity_preferences(character['activity_preferences'],'work',prediction)
        ch={**character,'activity_preferences':projected}
        actions=[{'name':'quest','action_type':'work','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'connection':40}}]
        scores={a['name']:runtime.score_action(ch,dict(world) if historical else world,a) for a in actions}
        result=dict(actor=actor,scores=scores,choice=max(scores,key=scores.get))
        # The legacy JSON report lists memory before the scores.
        results.append(dict(actor=actor,memory=prediction,scores=scores,choice=result['choice']) if historical else result)
    eligible=[r for r in results if r['choice']=='quest']
    def rank(r):
        margin=r['scores']['quest']-r['scores']['family']
        return margin if historical else (margin,-r['actor'])
    winner=max(eligible,key=rank)['actor'] if eligible else None
    return dict(candidates=results,winner=winner)


def disclosure_scores(score,character,world,known_lead,alternative_lead):
    """Recover motivated disclosure versus misdirection from character knowledge."""
    actions=[{'name':'disclose','action_type':'socialize','satisfies':{'connection':40}},{'name':'misdirect','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores={a['name']:score(character,world,a) for a in actions}
    choice=max(scores,key=scores.get)
    return dict(choice=choice,lead=known_lead if choice=='disclose' else alternative_lead,scores=scores)


def disclosure_decision(runtime,character,world,known_lead,alternative_lead):
    return disclosure_scores(runtime.score_action,character,world,known_lead,alternative_lead)


def read_actor_memory(runtime,c,actor):
    """Load the actor's existing verified memory without decay or writes."""
    prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
    if prior is None:return None
    with tempfile.TemporaryDirectory() as tmp:
        return runtime.load_memory(prior,Path(tmp)/'memory.json')


def record_actor_outcome(runtime,c,actor,*,event_type,signature,outcome,positive,delay,clock=None,first_link=True):
    """Restore, observe, and persist one actor's memory in the caller's transaction."""
    prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        memory=runtime.load_memory(prior,path)
        timestamp=runtime.clock(c)*1800 if clock is None else clock
        options={} if first_link else {'first_link':False}
        link=runtime.observe_outcome(memory,path,timestamp,event_type=event_type,signature=signature,
            outcome=outcome,positive=positive,delay=delay,**options)
        checksum=runtime.store_memory(c,actor,path.read_bytes())
    return link,checksum


def learn_observed_outcome(runtime,c,actor,signature,outcome,success):
    """Update existing actor memory using the authoritative clock and native Maxim."""
    if not c.in_transaction:raise ValueError('Learning requires an active transaction')
    if not isinstance(success,bool):raise ValueError('Observed boolean outcome required')
    link,_=record_actor_outcome(runtime,c,actor,event_type='social',signature=signature,
        outcome=outcome,positive=success,delay=1.)
    return link.predicted_value


def learn_search_outcome(runtime,c,actor,source,found):
    return learn_observed_outcome(runtime,c,actor,f'lead:{source}','search_found',found)


def learn_mediation_outcome(runtime,c,mediator,success):
    return learn_observed_outcome(runtime,c,mediator,'manor_mediation','settlement',success)


def historical_social_character(health):
    return {'needs':{'fatigue':100-health['stamina_capacity'],'connection':50,'safety':100-health['functional_capacity']},
            'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]}


def historical_social_action(option):
    kind=option['action_kind']
    satisfies={'fatigue':40} if kind=='hold_position' else ({'safety':40,'connection':20} if kind=='social_request' else {'connection':40})
    return {'name':option['candidate_key'],'action_type':'rest' if kind=='hold_position' else 'socialize','satisfies':satisfies}


def historical_health_scores(score,world_factory,options,health):
    """Health-only precursor to social learning; keep the empty preferences policy."""
    character=historical_social_character(health)
    results=[{'key':o['candidate_key'],'score':score(character,world_factory(),historical_social_action(o))['score'],
              'native_utility':o['utility_hint']} for o in options]
    assert results,'No native decision candidates'
    return results,max(results,key=lambda x:(x['score'],x['native_utility']))


def historical_social_scores(score, world_factory, options, health, memory, *, recipient, learned, include_expectation, lexical_ties=False, allow_empty=False):
    """Score historical social options without changing native tie ordering."""
    character=historical_social_character(health)
    results=[]
    for option in options:
        action=historical_social_action(option)
        key='socialize:'+str(option['target_actor_id']) if recipient else 'socialize'
        links=memory.get_links_for_event(key)
        pref=links[0].predicted_value if links else .5
        character['activity_preferences']={'socialize':100*pref if learned else 50}
        result={'key':option['candidate_key'],'score':score(character,world_factory(),action)['score'],'native_utility':option['utility_hint']}
        if include_expectation: result['recipient_expectation']=pref
        results.append(result)
    if allow_empty and not results:return results,None
    return results,max(results,key=lambda x:(x['score'],x['native_utility'],x['key']) if lexical_ties else (x['score'],x['native_utility']))


def observe_historical_social_response(memory, valence, status, target, *, recipient=True):
    """Record a resolved historical interaction, preserving its memory signature."""
    if status not in ('accepted', 'rejected', 'declined', 'refused'):
        raise ValueError('Interaction is not resolved')
    signature = 'socialize:' + str(target) if recipient else 'socialize'
    return memory.observe('action', signature, 'result', 'response',
                          valence.POSITIVE if status == 'accepted' else valence.NEGATIVE, 1.)


def observe_historical_search(memory, source, found, valence):
    """Record a verified historical search outcome without advancing time."""
    return observe_result(memory,f'lead:{source}','search_found',valence.POSITIVE if found else valence.NEGATIVE).predicted_value


def learn_checkpoint_memory(factory,blob,*,clock,signature,outcome,valence,verify_reload=False,stamp_link=False):
    """Learn from an explicit, verified legacy checkpoint without imposing a new clock.

    Legacy Maxim profiles patch both clock functions during load/save and do not
    overwrite link timestamps after observation unless explicitly requested.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        if blob is not None:path.write_bytes(blob)
        with learning_clock(clock,nanoseconds=True):
            memory=factory()
            if blob is not None:memory.load(str(path),apply_decay=False)
            value=observe_result(memory,signature,outcome,valence).predicted_value
            if stamp_link:memory.get_links_for_event(signature)[0].last_observed=clock
            memory.save(str(path),overwrite=True)
            result=path.read_bytes()
            if verify_reload:
                restored=factory()
                restored.load(str(path),apply_decay=False)
                assert restored.get_links_for_event(signature)[0].predicted_value==value
    return value,result


def apply_native_decision(c,gateway,request_id,candidate_key,rationale):
    """Submit a scored choice to the native gateway; application remains native."""
    import json
    gateway.import_response(c,request_id,json.dumps({'task_type':'npc_decision','request_id':request_id,
                                    'proposal':{'candidate_key':candidate_key,'rationale':rationale}}))
    return gateway.apply_model_request(c,request_id)


def resolved_social_outcomes(c,actor,seen):
    """Read newly resolved native interactions, without inventing outcomes."""
    return [dict(record) for record in c.execute(
        "select id,status,recipient_actor_id from interactions where proposer_actor_id=? and status in ('accepted','rejected','declined','refused')",
        (actor,)) if record['id'] not in seen]



def native_decision_options(c,gateway,actor):
    """Read native candidate options for the actor."""
    import json
    rid=gateway.create_decision_request(c,actor,'ACTIVE','chatgpt')['request_id']
    options=json.loads(val(c,'select input_json from model_requests where id=?',(rid,)))['candidate_options']
    return rid,options


def native_social_request(c,gateway,health,actor):
    """Read native decision candidates and health; do not invent options."""
    rid,options=native_decision_options(c,gateway,actor)
    return rid,options,health.build_health_packet(c,actor)


def apply_tracked_decision(c,gateway,actor,request_id,key,rationale,tracked):
    """Track only interactions newly created by this native decision."""
    before=val(c,'select coalesce(max(id),0) from interactions')
    result=apply_native_decision(c,gateway,request_id,key,rationale)
    for interaction,target in c.execute('select id,recipient_actor_id from interactions where id>? and proposer_actor_id=?',(before,actor)):
        tracked[interaction]=(actor,target)
    return result


def tracked_social_outcomes(c,seen,tracked,*,recipient_column=False):
    """Yield terminal native outcomes once for a caller-owned tracking projection.

    The caller must persist tracking/learning together for durable runtime use.
    """
    cols='id,status,recipient_actor_id' if recipient_column else 'id,status'
    for outcome in c.execute(f"select {cols} from interactions where status in ('accepted','rejected','declined','refused')"):
        if outcome['id'] in seen or outcome['id'] not in tracked:continue
        seen.add(outcome['id'])
        actor,target=tracked[outcome['id']]
        yield outcome,actor,target


def select_active_actors(c,preferred=(),*,additional=0):
    """Deterministic roster expansion; preferred actor IDs are caller supplied."""
    ids=list(dict.fromkeys(preferred))
    if additional<0:raise ValueError('Invalid actor limit')
    ids.extend([r[0] for r in c.execute("select id from actors where actor_type='character' and status='active' order by id") if r[0] not in ids][:additional])
    return ids


def observe_result(memory,signature,outcome,valence,*,delay=1.,event_type='social'):
    """Record observed outcome without overriding historical specialist clocks."""
    return memory.observe(event_type=event_type,event_signature=signature,outcome_type='result',
                          outcome_signature=outcome,outcome_valence=valence,delta_seconds=delay)


def advance_actor_minds(c,ticks,awake,*,sleep=None,sleep_actor=None,skip_actor=None):
    """Advance integrated actors' need projections once for elapsed native ticks."""
    import json
    for actor,raw in c.execute('select actor,payload from explore_minds').fetchall():
        if actor==skip_actor:continue
        character=json.loads(raw)
        (sleep if sleep is not None and actor==sleep_actor else awake)(character,ticks/2)
        c.execute('update explore_minds set payload=? where actor=?',(dump(character),actor))


def apply_daily_need_cycle(character,awake,sleep,*,awake_hours,sleep_hours):
    """Apply elapsed awake and sleep intervals to a character projection."""
    if awake_hours<0 or sleep_hours<0:raise ValueError('Negative elapsed interval')
    awake(character,awake_hours)
    sleep(character,sleep_hours)
    return character



def report_preference_scores(score,world_factory,options,expectation,*,character):
    """Score native social/rest options using recipient-specific report expectations."""
    import copy
    out=[]
    for option in options:
        target=option['target_actor_id']
        projected=copy.deepcopy(character)
        projected['activity_preferences']['socialize']=100*expectation(target)
        action={'name':option['candidate_key'],'action_type':'rest' if target is None else 'socialize',
                'satisfies':{'fatigue':40} if target is None else {'connection':40}}
        out.append(dict(key=option['candidate_key'],score=score(projected,world_factory(),action)['score'],utility=option['utility_hint']))
    return out

def social_character(connection,family,value):
    """Project social and family pressures using a caller-supplied expectation."""
    ch={'needs':{'connection':connection},'traits':{'rule_obedience':0},
        'activity_preferences':{'socialize':100*value},'recent_actions':[]}
    if family is not None:
        ch['needs']['family_responsibility']=family
        ch['activity_preferences']['family_duty']=50
    return ch


def social_tradeoff(score,day,character,action='mediate',fallback='family',*,hour=10):
    acts=[{'name':action,'action_type':'socialize','satisfies':{'connection':40}},
          {'name':fallback,'action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    return score_named_actions(score,character,lambda:{'day':day,'hour':hour},acts)


def social_option_scores(score,world_factory,options,*,connection,family=None):
    """Score per-option learned preferences; each option has independent context."""
    scores={}
    for name,prediction,is_family in options:
        char=social_character(connection,family,prediction)
        action={'name':name,'action_type':'family_duty' if is_family else 'socialize',
                'satisfies':{'family_responsibility' if is_family else 'connection':40}}
        scores[name]=score(char,world_factory(),action)['score']
    return scores

def local_informant_scores(c,score,world_factory,observer,sources,memory,*,connection,action_name=str):
    """Rank only present informants using the observer's own prior experience."""
    from .environment import current_actor_location,actor_present_at
    loc=current_actor_location(c,observer)
    results={};priors={}
    for source in sources:
        if source==observer or not actor_present_at(c,source,loc):continue
        links=memory.get_links_for_event(f'lead:{source}')
        prediction=links[0].predicted_value if links else .5
        priors[source]=prediction
        name=action_name(source)
        results[source]=social_option_scores(score,world_factory,[(name,prediction,False)],connection=connection)[name]
    return results,priors

def colocated_kin(c,actor,*,active_only=True,include_names=False):
    """Return only extant kinship links physically present with the actor."""
    loc=val(c,'select current_location_id from actors where id=?',(actor,))
    columns='a.id,a.name' if include_names else 'a.id'
    restriction=" and a.status='active' order by a.id" if active_only else ''
    return c.execute(f"""select distinct {columns} from kinship_links k join actors a on a.id=k.actor_b_id
        where k.actor_a_id=? and k.ended_day is null and a.current_location_id=?{restriction}""",(actor,loc)).fetchall()


def resolve_family_activity(resolve,recent,character,day,tick,*,require_same_day=False,quantized_duration=True):
    """Resolve native family activity; caller owns clock persistence and receipts."""
    world={'day':day,'hour':tick%48//2}
    outcome=resolve(world,character,{'action':'family','action_type':'family_duty',
                                    'action_data':{'satisfies':{'family_responsibility':40}}})
    duration=outcome['duration_hours'];n=int(duration*2)
    if n<=0:raise ValueError('Family activity must advance time')
    if require_same_day:assert world['day']==day and world['hour']==(tick+n)%48/2
    recent(character,{'day':day,'hour':tick%48/2},'family_duty',n/2 if quantized_duration else duration)
    return outcome,n


def preparation_scores(score,character,day,hour,*,names=('prepare',)):
    return score_named_actions(score,character,lambda:{'day':day,'hour':hour},
        [{'name':name,'action_type':name,'satisfies':{'hunger':23}} for name in names])


def learn_historical_activity(memory,path,*,signature,outcome,valence,clock=None,delay=1.,stamp_link=False):
    """Save observed outcome in legacy time policy without altering load semantics."""
    from contextlib import nullcontext
    with learning_clock(clock) if clock is not None else nullcontext():
        link=observe_result(memory,signature,outcome,valence,delay=delay)
        if stamp_link:memory.get_links_for_event(signature)[0].last_observed=clock
        memory.save(str(path),overwrite=True)
    return link.predicted_value

def validate_legacy_memories(factory,records):
    """Read and verify each actor's separately owned memory without decay."""
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        actors=[]
        for actor,blob,checksum in records:
            restore_memory(factory,(blob,checksum),path)
            actors.append(actor)
        return actors


def resave_memory_at_clock(factory,blob,checksum,clock):
    """Reload without decay and save at an explicitly supplied historical clock."""
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'memory.json'
        with learning_clock(clock,nanoseconds=True):
            n=restore_memory(factory,(blob,checksum),path)
            n.save(str(path),overwrite=True)
        return path.read_bytes()

def experiment_action_scores(score,day,hunger,preference,enabled=True,action_name='experiment',fallback_name='family'):
    """Compete a risky experiment against family responsibilities using native Aevum."""
    char={'needs':{'hunger':hunger,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},
          'activity_preferences':{'train':preference},'recent_actions':[]}
    acts=[{'name':fallback_name,'action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    if enabled:acts.append({'name':action_name,'action_type':'train','satisfies':{'hunger':40},'tags':['risk']})
    return [(a['name'],score(char,{'day':day,'hour':10},a)) for a in acts]


def start_native_care(c,health,actor,condition,*,kind,day,rest_options=None,clinic=None):
    """Delegate fictional treatment or clinical request to native health rules."""
    if kind=='control':return None
    if kind=='rest':
        return health.add_treatment(c,actor,'rest',condition_id=condition,**rest_options)
    if kind=='clinic':
        loc=health._care_location(c,actor)
        assert loc is not None
        key,label,options=clinic
        site=health.create_care_site(c,key,label,location_id=loc,**options)
        return health.request_care(c,actor,condition,site_id=site)
    raise ValueError('Unknown care option')


def health_social_tradeoff(score,day,capacity,value,*,action='expedition',fallback='stay',preference=None):
    char=social_character(57,50,value)
    if preference is not None:char['activity_preferences']['socialize']=preference
    char['activity_preferences']=health_adjusted_preferences(char['activity_preferences'],capacity,['socialize'])
    return social_tradeoff(score,day,char,action,fallback)
