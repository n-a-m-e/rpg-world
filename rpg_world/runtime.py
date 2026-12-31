"""One durable scheduler on the saved exploration campaign.
Caerness owns calendar/location/commerce; the sole subday clock is explore_clock.
Aevum owns integrated actors' need snapshots; PopSim/Questless are transient projections.
"""
from __future__ import annotations
import argparse,contextlib,copy,importlib,io,json,sys
from pathlib import Path
from unittest.mock import patch
from .characters import (CharacterOperations, advance_actor_minds, read_actor_memory, best_scored_action,
                         new_activity_mind,project_need_quantities,reward_activity_mind,
                         observed_outcome_snapshot,read_memory_snapshot,project_learned_preferences,
                         FOOD_NEED_GATE,FAMILY_NEED_GATE,SOCIAL_NEED_GATE,MIN_SLEEP_NEED_GATE,sleep_need_gate)
from .environment import Loop, SCHEMA as ENVIRONMENT_SCHEMA
from .upstream import source
from .population import GROUP_SCHEMA,create_group,group_view,resolve_group_member,advance_groups,advance_group_needs
from .state import branch_world_tick,rollback_world_tick,commit_world_tick,checkpointed_tick,install_world_clock,advance_native_day,backup,connect,digest,dump,integrity,row,sha,val, actor_location, actor_mind, actor_mind_payload, persist_actor_mind, schema_installed, begin_layer_install, DETAIL_SCHEMA, actor_detail, transition_detail, detail_record, validate_detail_storage, intern_needs, wake_subday_reviews

SCHEMA="""
create table if not exists sched_biology(
    id text primary key, awake_scale real not null check(awake_scale>0),
    sleep_scale real not null check(sleep_scale>0), sleep_duration_scale real not null check(sleep_duration_scale>0), sleep_threshold real not null default 10 check(sleep_threshold between 0 and 100));
create table if not exists sched_biology_capabilities(
    model text references sched_biology(id), activity text not null, primary key(model,activity));
create table if not exists sched_biology_needs(
    model text references sched_biology(id), need text not null, initial_value real check(initial_value between 0 and 100), primary key(model,need));
create table if not exists sched_biology_subtypes(
    subtype text primary key, model text not null references sched_biology(id));
create table if not exists sched_actor_biology(
    actor integer primary key references actors(id), model text not null references sched_biology(id));
create table if not exists sched_roster(actor integer primary key references actors(id),observed_tick integer not null);
create table if not exists sched_reconsider(actor integer primary key references actors(id),due_tick integer);
create table if not exists sched_native_role_reviews(
    actor integer primary key references actors(id) on delete cascade,
    last_resolved_day integer not null);
create table if not exists sched_config(id integer primary key check(id=1),next_actor integer references actors(id),parent_checksum text not null);
create table if not exists sched_accounts(actor integer primary key references actors(id),enterprise integer unique references civilian_enterprises(id),food_good integer references market_goods(id));
create table if not exists sched_actions(id text primary key,actor integer references actors(id),tick_before integer,decision text not null,result text);
create index if not exists sched_pending_actions on sched_actions(actor) where result is null;
create table if not exists sched_instructions(
    id text primary key, actor integer references actors(id), cohort integer references cohorts(id),
    choice text not null, kind text not null check(kind in ('once','prefer','avoid','stay','goal')),
    native_goal integer unique references goals(id),
    target_location integer references locations(id),
    window_start integer check(window_start between 0 and 47),window_end integer check(window_end between 0 and 47),
    priority integer not null, issued_tick integer not null, activates_tick integer not null,
    expires_tick integer, cancelled_tick integer, interrupted_tick integer, interruption_reason text,
    consumed_action text references sched_actions(id), consumed_decision integer references decisions(id),
    check((window_start is null and window_end is null) or (window_start is not null and window_end is not null and window_start<>window_end and kind in ('once','prefer','avoid'))),
    check((actor is null) <> (cohort is null)),
    check(activates_tick>=issued_tick),
    check(expires_tick is null or expires_tick>activates_tick),
    check(cancelled_tick is null or cancelled_tick>=issued_tick),
    check(consumed_action is null or consumed_decision is null),
    check((kind='stay' and target_location is not null and expires_tick is not null) or (kind<>'stay' and target_location is null)),
    check((interrupted_tick is null and interruption_reason is null) or (interrupted_tick>=issued_tick and interruption_reason is not null)));
create table if not exists sched_native_execution(
    decision integer primary key references decisions(id) on delete cascade,
    instruction text references sched_instructions(id),
    status text not null check(status in ('verified','blocked','unverified')),
    effect_kind text, effect_id integer,
    check(status<>'verified' or effect_kind is not null));
create table if not exists sched_collective_outcomes(
    instruction text references sched_instructions(id), tick integer not null,
    status text not null, anonymous_count integer not null check(anonymous_count>=0),
    location integer references locations(id), primary key(instruction,tick));
create table if not exists sched_collective_members(
    instruction text references sched_instructions(id),
    actor integer references actors(id), execution text unique references sched_instructions(id),
    primary key(instruction,actor));
create table if not exists sched_constraint_events(
    instruction text not null references sched_instructions(id), tick integer not null,
    travel_plan integer not null references travel_plans(id),
    primary key(instruction,tick,travel_plan));
create index if not exists sched_instruction_actor on sched_instructions(actor,priority desc,issued_tick,id);
create table if not exists sched_collective_food_access(
    cohort integer not null references cohorts(id),
    item integer not null references possessions(id),
    owner integer not null references actors(id),
    primary key(cohort,item,owner)
);
create table if not exists sched_activities(
    action text primary key, actor integer not null references actors(id),
    kind text not null,
    started_tick integer not null, due_tick integer not null,
    start_location integer, status text not null check(status in ('running','completed','interrupted','invalidated')),
    finished_tick integer, unique(actor,started_tick),
    check(due_tick>started_tick),
    check((status='running' and finished_tick is null) or (status<>'running' and finished_tick>=started_tick)));
create unique index if not exists sched_one_running_activity on sched_activities(actor) where status='running';
create index if not exists sched_activity_due on sched_activities(status,due_tick,actor);
create table if not exists sched_clock_events(tick integer primary key,day integer,native_events integer);
create table if not exists sched_economy_journal(action text references sched_actions(id),seq integer,payload text,primary key(action,seq));
create table if not exists sched_learning(action text primary key references sched_actions(id),actor integer references actors(id),signature text,prediction real,memory_hash text);
create table if not exists sched_perceptions(actor integer references actors(id),subject integer references actors(id),tick integer,payload text,primary key(actor,subject,tick));
"""+DETAIL_SCHEMA
def allowed_activity(c,actor,activity):
    """Only an explicit capability can limit a configured biology model.

    Unconfigured native actors retain their native candidate providers. Safe
    hold/idle are always available; capability entries may name an exact
    candidate or its activity family (the prefix before the first colon).
    """
    if activity in ('idle','native:hold:current_commitments','travel:cancel'):return True
    if not schema_installed(c,'sched_actor_biology'):return True
    model=row(c,'select model from sched_actor_biology where actor=?',(actor,))
    if model is None:return True
    return model_allows_activity(c,model[0],activity)


def model_allows_activity(c,model,activity):
    """Apply identical biology capability rules to any population size."""
    if activity in ('idle','native:hold:current_commitments','travel:cancel'):return True
    return row(c,"select 1 from sched_biology_capabilities where model=? and activity in (?,?,'*')",
               (model,activity,activity.split(':',1)[0])) is not None


def capability_decision(c,actor,decision):
    if 'scores' not in decision:return decision
    traveling=active_native_travel(c,actor)
    scores={key:score for key,score in decision['scores'].items() if allowed_activity(c,actor,key)
        and (not traveling or key in ('idle','travel:cancel'))}
    if not scores:raise ValueError('No feasible activity, including the safe fallback')
    selected=decision.get('selected') if decision.get('selected') in scores else best_scored_action(scores)
    return {**decision,'scores':scores,'selected':selected}


def active_native_travel(c,actor):
    """Native travel is already a persistent activity, not a second clock."""
    if not schema_installed(c,'travel_plans'):return None
    return row(c,"""select id from travel_plans where subject_kind='actor'
        and subject_id=? and status='active' order by id limit 1""",(actor,))


def same_meal_intention(start, current):
    """Compare executable recipe steps, not forecasts of changing conditions.

    Replanning at completion must preserve the intended steps and, if buying,
    the supplier identity. The fresh projection validates current balances;
    changing quantities or scores alone do not invalidate a feasible meal.
    """
    old,new=start.get('meal'),current.get('meal')
    if old is None or new is None or old['steps']!=new['steps']:
        return False
    if not any(step['recipe']=='purchase' for step in old['steps']):
        return True
    old_seller,new_seller=start.get('meal_seller'),current.get('meal_seller')
    if old_seller is None or new_seller is None:
        return False
    return all(old_seller.get(k)==new_seller.get(k) for k in ('actor','enterprise','stock_id','good','location'))


def urgent_choice(decision):
    """At the physical hunger floor, prefer an actually feasible food action.

    This rule applies to every mind that reports this need, and never creates
    access to food or money. Other species/needs require their own parameters.
    """
    if decision.get('needs',{}).get('hunger',0)<100:return None
    owned=sorted(k for k in decision['scores'] if k.startswith(('eat:','eat-stock:')))
    return next(iter(owned),None) or next((k for k in ('meal','market:delivery','aid:collect') if k in decision['scores']),None)


def choose_frontier_activity(decision, allowed, request):
    """One priority policy for every execution representation."""
    urgent=urgent_choice(decision)
    if urgent:return urgent,None,True
    if request:return request[1],request,False
    selected=decision.get('selected')
    if selected not in allowed:
        selected=best_scored_action({key:decision['scores'][key] for key in allowed})
    return selected,None,False


def permanent_execution_key(actor,identity=None):
    """Order by permanent origin, never the order of materialisation."""
    return tuple(identity) if identity is not None and identity[0] is not None else ('native',0,actor)


def basic_frontier_activity(key):
    """Activities with the shared compressed settlement kernel."""
    return key in ('sleep','idle') or key.startswith('eat:')


def captured_basic_activity(activity):
    """A representation-neutral opening decision, not an inferred historical plan."""
    decision=activity.get('decision',{})
    return (basic_frontier_activity(activity['kind']) and 'actor' in decision
        and decision['actor'] is None and decision.get('selected')==activity['kind'])


def supported_frontier_activity(key):
    return (key in ('idle','sleep','meal','family','market:bid','market:delivery','aid:collect','travel:cancel')
            or key.startswith(('eat:','eat-stock:','verify:','survey:','work:','social:','news:exchange:')))


def frontier_activity(kind,tick,duration,instruction=None,instruction_kind=None,*,start_location=None,decision=None):
    """Canonical running activity fields, independent of storage representation."""
    if type(tick) is not int or type(duration) is not int or duration<=0:
        raise ValueError('Activity requires a positive whole-tick duration')
    result=dict(kind=kind,started_tick=tick,due_tick=tick+duration,
                instruction=instruction,instruction_kind=instruction_kind,start_location=start_location)
    if decision is not None:result['decision']=copy.deepcopy(decision)
    return result


def frontier_decision_record(actor,tick,location,needs,mind_hash,selected,scores,*,family=(),meal=None,meal_seller=None,surveys=None,verification_journeys=None):
    """Opening decision facts; only the permanent actor key is bound on extraction."""
    return dict(actor=actor,tick=tick,location=location,needs=needs,mind_hash=mind_hash,
        selected=selected,scores=scores,family=list(family),meal=meal,meal_seller=meal_seller,
        surveys=surveys or {},verification_journeys=verification_journeys or {})


def instruction_cancelled(c,instruction,tick):
    return instruction is not None and row(c,"""select 1 from sched_instructions
        where id=? and (cancelled_tick<=? or interrupted_tick<=?)""",
        (instruction,tick,tick)) is not None


def activity_earns_receipt(status):
    """Only explicit successful activity effects earn a one-shot instruction receipt."""
    return status in ('completed','cancelled','invited','in_progress','confirmed','contradicted','objective_created')


def frontier_completion_status(kind,start,due,now,*,alive=True,location_unchanged=True,travel=False):
    """Shared temporal completion gate, before resource settlement."""
    if not alive or not location_unchanged or (kind!='travel:cancel' and travel):
        return 'interrupted'
    if now<due:return 'running'
    if kind in ('sleep','idle'):return 'completed'
    return 'settle'


def activity_receipt_status(outcome):
    return outcome['status'] if outcome['status'] in ('interrupted','invalidated') else 'completed'


def record_subset_receipt(state,activity,tick,outcome,*,learning=None):
    """Keep actual per-identity facts; counts never enter an individual's receipt."""
    result=copy.deepcopy(outcome)
    result['duration']=tick-activity['started_tick']
    receipt=dict(activity=copy.deepcopy(activity),finished_tick=tick,outcome=result,needs=copy.deepcopy(state['needs']))
    if learning is not None:receipt['learning']=learning
    state.setdefault('activity_receipts',[]).append(receipt)
    return state


def completed_subset_instructions(state):
    return {r['activity']['instruction'] for r in state.get('activity_receipts',[])
            if r['activity'].get('instruction_kind')=='once' and activity_earns_receipt(r['outcome']['status'])}


def frontier_physiology_kernels(awake,sleep):
    """Share pure physiological results for one frontier only."""
    cache={}
    def wrap(kernel,mode):
        def apply(character,hours):
            key=(mode,hours,dump(character['needs']))
            if key not in cache:
                cache[key]=dump(project_need_quantities(json.loads(key[2]),hours,kernel,configured=False))
            character['needs']=json.loads(cache[key])
        return apply
    return wrap(awake,'awake'),wrap(sleep,'sleep')


def activity_interruption(kind,*,alive=True,cancelled=False,travel=False,hunger=0,food_feasible=lambda:False):
    """Shared interruption policy; feasibility remains representation-specific."""
    if not alive:return 'character no longer alive'
    if cancelled:return 'originating instruction cancelled'
    if kind!='travel:cancel' and travel:return 'native travel occupied character'
    if kind=='sleep' and hunger>=100 and food_feasible():return 'urgent feasible food action'
    return None


# Use the original request identity, not the generated per-member receipt ID.
# This is the same tie-break for directly addressed and collective requests.
INSTRUCTION_ORDER = """priority desc,issued_tick,
    coalesce((select m.instruction from sched_collective_members m
              where m.execution=sched_instructions.id),sched_instructions.id),sched_instructions.id"""


def validate_instruction_terms(id,choice,ticks,*,kind,priority,delay,location,window):
    """Normalize and validate a request before applying target-specific access."""
    if not isinstance(id,str) or not id:raise ValueError('Instruction ID required')
    if kind not in ('once','prefer','avoid','stay','goal'):
        raise ValueError('Unknown instruction kind')
    if kind=='stay':
        if choice not in (None,'stay') or ticks is None:raise ValueError('Stay requires a finite duration and no action key')
        choice='stay'
    elif location is not None or not isinstance(choice,str) or not choice:
        raise ValueError('Action instruction requires an action key and no location')
    if type(priority) is not int or type(delay) is not int or delay<0:
        raise ValueError('Integer priority and nonnegative activation delay required')
    if kind=='goal' and not 0<=priority<=100:raise ValueError('Native goal priority must be 0–100')
    if ticks is not None and (type(ticks) is not int or ticks<1):
        raise ValueError('Positive instruction lifetime required')
    if window is not None and (kind not in ('once','prefer','avoid') or not isinstance(window,(tuple,list)) or len(window)!=2
            or any(type(x) is not int or not 0<=x<48 for x in window) or window[0]==window[1]):
        raise ValueError('Action window requires two distinct half-hour indices within a day')
    if kind=='avoid' and choice in ('idle','native:hold:current_commitments'):
        raise ValueError('Cannot exclude the safe fallback')
    return choice,tuple(window) if window is not None else (None,None)


def select_instruction(candidates, requests):
    """Shared deterministic policy for every instruction target."""
    allowed=set(candidates)
    for id,choice,kind in requests:
        if choice not in allowed:continue
        if kind=='avoid':allowed.remove(choice)
        else:return allowed,(id,choice,kind)
    return allowed,None


def instruction_selection(c, actor, tick, candidates, *, subset_receipts=None):
    """Resolve either target against the same feasible-action and timing policy."""
    cohort=None
    if isinstance(actor,dict):
        if set(actor)=={'cohort'}:cohort=actor['cohort'];actor=None
        elif set(actor)=={'actor'}:actor=actor['actor']
        else:raise ValueError('Unknown instruction target')
    requests=c.execute(f"""select id,choice,kind from sched_instructions
            where ((actor=? and cohort is null) or (cohort=? and actor is null))
            and activates_tick<=? and (expires_tick is null or expires_tick>?)
            and cancelled_tick is null and interrupted_tick is null
            and consumed_action is null and consumed_decision is null and kind in ('once','prefer','avoid')
            and not exists(select 1 from sched_actions pending where pending.actor=sched_instructions.actor
                and pending.result is null and json_extract(pending.decision,'$.instruction')=sched_instructions.id)
            and (window_start is null or (window_start<window_end and ?%48>=window_start and ?%48<window_end)
                 or (window_start>window_end and (?%48>=window_start or ?%48<window_end)))
            order by {INSTRUCTION_ORDER}""",(actor,cohort,tick,tick,tick,tick,tick,tick)).fetchall()
    if cohort is not None:
        if subset_receipts is None:raise ValueError('Counted instruction selection requires subset receipts')
        requests=[(id,choice,kind) for id,choice,kind in requests if kind!='once' or id not in subset_receipts]
    return select_instruction(candidates,requests)


def within_location(c, location, area):
    """Native hierarchical containment; no synthetic location or coordinates."""
    if location is None:return False
    return row(c,"""with recursive ancestors(id) as (
        select ? union select l.parent_location_id from locations l join ancestors a on l.id=a.id
        where l.parent_location_id is not null)
        select 1 from ancestors where id=?""",(location,area)) is not None


def synchronize_native_goals(c,tick):
    """Activate/retire native goals linked to external requests.

    Caerness owns goal progress/status. This row only owns the submission
    lifecycle; no parallel goal progress or fabricated completion is stored.
    """
    day=tick//48
    for id,actor,description,priority,activation,expiry,cancelled,goal in c.execute(f"""select
            id,actor,choice,priority,activates_tick,expires_tick,cancelled_tick,native_goal
            from sched_instructions where actor is not null and kind='goal' order by {INSTRUCTION_ORDER}""").fetchall():
        active=activation<=tick and (expiry is None or tick<expiry) and cancelled is None
        if active and goal is None:
            if not row(c,"select 1 from actors where id=? and status not in ('dead','deceased','historical')",(actor,)):
                continue
            goal=c.execute("""insert into goals(actor_id,description,priority,created_day,target_day)
                values(?,?,?,?,?)""",(actor,description,priority,day,None if expiry is None else (expiry+47)//48)).lastrowid
            c.execute('update sched_instructions set native_goal=? where id=?',(goal,id))
        elif not active and goal is not None:
            c.execute("update goals set status='paused' where id=? and status='active'",(goal,))


def enforce_stay_constraints(c,tick):
    """Cancel autonomous outbound actor travel before it crosses the frontier.

    A forced relocation (household migration, injury treatment, domain event)
    interrupts the instruction instead of teleporting a character back or
    rejecting the world's authoritative event. Native travel-plan cancellation
    is deliberately not a blanket prohibition on other native activities.
    """
    active=c.execute(f"""select id,actor,target_location from sched_instructions
        where actor is not null and kind='stay' and activates_tick<=? and expires_tick>? and cancelled_tick is null
        and interrupted_tick is null order by actor,{INSTRUCTION_ORDER}""",(tick,tick)).fetchall()
    seen=set()
    for id,actor,area in active:
        if actor in seen:continue
        seen.add(actor)
        if not row(c,"select 1 from actors where id=? and status not in ('dead','deceased','historical')",(actor,)) or not within_location(c,actor_location(c,actor),area):
            c.execute("update sched_instructions set interrupted_tick=?,interruption_reason=? where id=?",
                (tick,'native relocation outside permitted area or death',id))
            continue
        plans=c.execute("""select id,destination_location_id,metadata_json from travel_plans
            where subject_kind='actor' and subject_id=? and status in ('active','stalled') order by id""",(actor,)).fetchall()
        for plan,destination,metadata in plans:
            segment=json.loads(metadata or '{}').get('segment_target_location_id')
            if within_location(c,destination,area) and (segment is None or within_location(c,segment,area)):
                continue
            from engine import ecology
            ecology.cancel_travel(c,plan)
            c.execute('insert into sched_constraint_events values(?,?,?)',(id,tick,plan))


def release_native_camera(c):
    """Caerness excludes a configured camera actor from autonomous reviews.
    Keep the native camera unset: focus belongs to the external interface.
    """
    c.execute('update player_state set player_actor_id=null,current_location_id=null where id=1')


def native_decision_candidates(c, actor, tier, day):
    from engine import decisions, decision_runtime
    envelope=decisions.build_actor_context(c,actor,day)
    candidates=decision_runtime.generate_candidates(c,actor,'ACTIVE',day,envelope)
    return envelope,candidates


# Observe the pinned executor's return value without reimplementing its
# mutations. The generic native decision record says "applied" even on a
# blocked outcome, so only the domain owner's new records qualify an effect.
_NATIVE_EXECUTORS={
    'domain_action':('decisions','execute_domain_action'),
    'interaction':('decisions','create_interaction'),
    'merchant_action':('merchant','execute_merchant_action'),
    'growth_action':('growth','execute_growth_action'),
    'war_action':('war','execute_war_action'),
    'political_action':('conflict','execute_political_action'),
    'opportunity_action':('opportunity','execute_opportunity_action'),
    'underworld_action':('underworld_decisions','execute_underworld_action'),
}
_NATIVE_EFFECT_TABLES={
    'domain_action':('autonomous_action_attempts','interactions'),
    'interaction':('interactions',),
    'merchant_action':('merchant_trade_contracts','commercial_shipments','merchant_market_observations'),
    'growth_action':('regional_public_projects','regional_security_assignments','regional_fiscal_entries'),
    'war_action':('war_supply_ledger',),
    'political_action':('conflict_responses',),
    'opportunity_action':('opportunity_searches','opportunity_proposals','interactions'),
    'underworld_action':('underworld_operations',),
}
_FORCE_ORDER='select status,current_route_id,segment_target_location_id,segment_due_day,next_review_day from war_campaign_forces where id=?'


def native_effect_snapshot(c,candidate):
    """Remember only the relevant authority's receipt frontier, not the world."""
    watermarks={table:val(c,f'select coalesce(max(id),0) from {table}')
        for table in _NATIVE_EFFECT_TABLES.get(candidate.execution_kind,()) if schema_installed(c,table)}
    prior=None
    if candidate.execution_kind=='war_action' and candidate.action_kind=='withdraw_force':
        before=row(c,_FORCE_ORDER,(candidate.payload.get('force_id'),))
        prior=tuple(before) if before is not None else None
    return watermarks,prior


def qualify_native_effect(c,actor,day,candidate,result,snapshot):
    """Qualify concrete native effects, including initiation rather than final outcomes.

    A blocked handler or a recycled refused interaction is never a success.
    Unrecognized or missing evidence fails closed; do not parse prose summaries.
    """
    provider=candidate.execution_kind;kind=candidate.action_kind;payload=candidate.payload
    watermarks,prior=snapshot
    def fresh(table,id=None,where='1',args=()):
        if table not in watermarks:return None
        if id is not None:
            if type(id) is not int:return None
            return row(c,f'select id from {table} where id>? and id=? and ({where})',(watermarks[table],id,*args))
        return row(c,f'select id from {table} where id>? and ({where}) order by id limit 1',(watermarks[table],*args))
    def proof(table,id,where='1',args=()):
        if id is None:return ('unverified',None,None)
        return ('verified',table,id) if fresh(table,id,where,args) else ('unverified',None,None)
    def new_record(table,where,args):
        evidence=fresh(table,where=where,args=args)
        return ('verified',table,evidence[0]) if evidence else ('unverified',None,None)
    def interaction(id):
        if type(id) is not int:return ('unverified',None,None)
        existing=row(c,'select status from interactions where id=?',(id,))
        if existing and existing[0]!='pending':return ('blocked','interactions',id)
        return proof('interactions',id,"proposer_actor_id=? and created_day=? and status='pending'",(actor,day))
    if provider=='hold' and candidate.key=='hold:current_commitments':
        # The requested effect is making no new commitment at this review.
        return ('verified','hold',None)
    if not isinstance(result,dict):return ('unverified',None,None)
    if provider=='domain_action':
        aid=result.get('attempt_id')
        if type(aid) is int and fresh('autonomous_action_attempts',aid,'actor_id=? and day=? and action_kind=?',(actor,day,kind)):
            status=val(c,'select status from autonomous_action_attempts where id=?',(aid,))
            if status in ('blocked','refused','failed'):return ('blocked','autonomous_action_attempts',aid)
            if result.get('blocked'):return ('blocked','autonomous_action_attempts',aid)
            if status=='applied':return ('verified','autonomous_action_attempts',aid)
            if status=='eligible':return interaction(result.get('interaction_id'))
    if result.get('blocked'):return ('blocked',None,None)
    if provider=='interaction':return interaction(result.get('interaction_id'))
    if provider=='merchant_action':
        if kind=='accept_trade_offer':
            return proof('merchant_trade_contracts',result.get('contract_id'),
                "buyer_enterprise_id=? and offer_id=? and agreed_day=? and status in ('accepted','in_transit','fulfilled')",
                (payload.get('enterprise_id'),payload.get('offer_id'),day))
        if kind=='move_stock_to_market':
            return proof('commercial_shipments',result.get('shipment_id'),
                "enterprise_id=? and source_stock_id=? and started_day=? and status in ('in_transit','stalled','delivered')",
                (payload.get('enterprise_id'),payload.get('stock_id'),day))
        if kind=='refresh_market_report':
            return proof('merchant_market_observations',result.get('observation_id'),
                'enterprise_id=? and observer_actor_id=? and location_id=? and good_id=?',
                (payload.get('enterprise_id'),actor,payload.get('location_id'),payload.get('good_id')))
    if provider=='growth_action':
        if kind=='repair_route':
            return proof('regional_public_projects',result.get('project_id'),
                "polity_id=? and route_id=? and started_day=? and project_kind='road_repair'",
                (payload.get('polity_id'),payload.get('route_id'),day))
        if kind=='secure_route':
            return proof('regional_security_assignments',result.get('security_assignment_id'),
                "polity_id=? and route_id=? and status='active'",(payload.get('polity_id'),payload.get('route_id')))
        if kind=='borrow_for_project':
            return new_record('regional_fiscal_entries',
                "polity_id=? and day=? and direction='inflow' and entry_kind='borrowing' and amount=?",
                (payload.get('polity_id'),day,payload.get('amount')))
    if provider=='war_action':
        force=payload.get('force_id')
        if kind=='resupply_force':
            return new_record('war_supply_ledger',"force_id=? and day=? and entry_kind='resupplied' and quantity>0",(force,day))
        if kind=='withdraw_force':
            after=row(c,_FORCE_ORDER,(force,))
            if after and after[0]=='withdrawing' and prior is not None and tuple(after)!=prior:
                return ('verified','war_campaign_forces',force)
    if provider=='political_action':
        return proof('conflict_responses',result.get('response_id'),'actor_id=? and day=? and incident_id=? and response_kind=?',
            (actor,day,payload.get('incident_id'),kind))
    if provider=='opportunity_action':
        if kind=='start_opportunity_search':
            return proof('opportunity_searches',result.get('search_id'),'seeker_actor_id=? and seeker_institution_actor_id=? and created_day=?',
                (actor,payload.get('institution_actor_id'),day))
        if kind=='approach_opportunity_candidate':
            effect=interaction(result.get('interaction_id'))
            if effect[0]!='verified':return effect
            return proof('opportunity_proposals',result.get('proposal_id'),
                "proposer_actor_id=? and status='pending' and created_day=?",(actor,day))
    if provider=='underworld_action':
        if kind=='seek_truce':
            return new_record('underworld_operations',
                "day=? and operation_kind='truce' and target_organization_id=? and result='completed' and json_extract(metadata_json,'$.dec01_actor_id')=?",
                (day,payload.get('target_organization_id'),actor))
        if kind=='expand_protection_account' and not result.get('created'):return ('blocked',None,None)
        expected='investigate_claim' if kind=='investigate_underworld_claim' else kind
        status='ongoing' if kind=='investigate_underworld_claim' else 'completed'
        return proof('underworld_operations',result.get('operation_id'),'day=? and operation_kind=? and result=?',(day,expected,status))
    return ('unverified',None,None)


def execute_native_candidate(c,actor,tier,day,candidate,evaluation,request):
    from engine import decisions
    snapshot=native_effect_snapshot(c,candidate)
    result=None
    executor=_NATIVE_EXECUTORS.get(candidate.execution_kind)
    with contextlib.ExitStack() as stack:
        if executor:
            module=importlib.import_module('engine.'+executor[0])
            original=getattr(module,executor[1])
            def observe(*args,**kwargs):
                nonlocal result
                value=original(*args,**kwargs)
                result={'interaction_id':value} if candidate.execution_kind=='interaction' else value
                return value
            stack.enter_context(patch.object(module,executor[1],new=observe))
        decision=decisions.apply_decision(c,actor,tier,day,decisions.candidate_to_proposal(candidate,evaluation))
    if not row(c,"select 1 from decisions where id=? and actor_id=? and day=? and status='applied'",(decision,actor,day)):
        status,effect,id='unverified',None,None
    else:status,effect,id=qualify_native_effect(c,actor,day,candidate,result,snapshot)
    instruction=request[0] if request else None
    c.execute('insert into sched_native_execution values(?,?,?,?,?)',(decision,instruction,status,effect,id))
    if request and request[2]=='once':
        if status=='verified':
            c.execute('update sched_instructions set consumed_decision=? where id=?',(decision,instruction))
        elif status=='unverified':
            # The unknown effect may already have changed native state. Do not
            # silently retry a one-shot command that may have taken effect.
            c.execute('update sched_instructions set interrupted_tick=?,interruption_reason=? where id=?',
                (day*48,'native execution effect unverified; inspect before reissuing',instruction))
    return decision


def native_instruction_decision(c, actor, tier, day, original):
    """Use the native review's clock, candidate audit and action execution.
    No extra decision is produced and no specialist state is authoritative here.
    """
    if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
        return original(c,actor,tier,day)
    # Native behavioural resolution is independent of physiological storage detail.
    tier='ACTIVE'
    busy=row(c,"""select 1 from sched_activities where actor=? and status='running'
        and kind<>'idle' and started_tick<? and due_tick>=?""",(actor,day*48,day*48))
    modelled=row(c,'select 1 from sched_actor_biology where actor=?',(actor,))
    if not busy and not modelled and not row(c,"""select 1 from sched_instructions where actor=? and choice like 'native:%'
            and activates_tick<=? and (expires_tick is null or expires_tick>?)
            and cancelled_tick is null and interrupted_tick is null and consumed_action is null and consumed_decision is null""",(actor,day*48,day*48)):
        return original(c,actor,tier,day)
    from engine import decisions, decision_runtime
    envelope,candidates=native_decision_candidates(c,actor,tier,day)
    keys={'native:'+x.key:x for x in candidates if allowed_activity(c,actor,'native:'+x.key)}
    allowed,request=instruction_selection(c,actor,day*48,keys)
    feasible=[candidate for key,candidate in keys.items() if key in allowed]
    if busy:
        request=None
        candidate=keys['native:hold:current_commitments']
        evaluation=decision_runtime.record_external_selection(c,actor,tier,day,envelope,candidates,candidate.key)
    elif request:
        id,choice,kind=request
        candidate=keys[choice]
        evaluation=decision_runtime.record_external_selection(c,actor,tier,day,envelope,feasible,candidate.key)
    else:
        # Retain the upstream weighted choice and audit. Reuse the already
        # generated feasible set, avoiding a second context-cache mutation.
        with patch.object(decision_runtime,'generate_candidates',new=lambda *args:feasible):
            candidate,evaluation=decision_runtime.choose_candidate(c,actor,tier,day,envelope)
    return execute_native_candidate(c,actor,tier,day,candidate,evaluation,request)


# Native reviews previously resolved background processes opportunistically.
# Keep the upstream process rows and resolver, but advertise their own deadlines
# to the same registry that schedules every other native world process.
_NATIVE_BACKGROUND_PROCESSES = """from background_processes b
    join simulation_profiles p on p.actor_id=b.actor_id
    join actors a on a.id=b.actor_id
    where b.active=1 and not (a.actor_type='character' and
        lower(a.status) in ('dead','deceased','historical'))"""


def next_native_background_day(c,after_day,end_day):
    due=val(c,"select min(max(b.last_resolved_day+p.cadence_days,?)) "+
        _NATIVE_BACKGROUND_PROCESSES+" and b.last_resolved_day+p.cadence_days<=?",(after_day+1,end_day))
    return due if due is not None and due<=end_day else None


def resolve_due_native_background(c,day,resolve):
    due=c.execute("select b.* "+_NATIVE_BACKGROUND_PROCESSES+
        " and b.last_resolved_day+p.cadence_days<=? order by b.last_resolved_day+p.cadence_days,b.id",(day,)).fetchall()
    for process in due:
        resolve(c,process,day)
    return {'resolved':len(due)}


_NATIVE_ROLE_PROFILES = """from simulation_profiles p join actors a on a.id=p.actor_id
    where a.status='active'"""
_NATIVE_ROLE_DEADLINES = """from sched_native_role_reviews r
    join simulation_profiles p on p.actor_id=r.actor
    join actors a on a.id=r.actor where a.status='active'"""


def synchronize_native_role_reviews(c,day):
    """Establish a review cursor at enrolment, not at a decision wakeup.

    A newly enrolled or reactivated actor has no retroactive role exposure
    before this frontier. Native profiles remain the source of cadence.
    """
    c.execute("delete from sched_native_role_reviews where not exists(select 1 "+
        _NATIVE_ROLE_PROFILES+" and p.actor_id=sched_native_role_reviews.actor)")
    c.execute("insert into sched_native_role_reviews select p.actor_id,? "+
        _NATIVE_ROLE_PROFILES+" and not exists(select 1 from sched_native_role_reviews r where r.actor=p.actor_id) order by p.actor_id",(day,))


def next_native_role_day(c,after_day,end_day):
    due=val(c,"select min(max(r.last_resolved_day+p.cadence_days,?)) "+
        _NATIVE_ROLE_DEADLINES+" and r.last_resolved_day+p.cadence_days<=?",(after_day+1,end_day))
    return due if due is not None and due<=end_day else None


def resolve_due_native_roles(c,day,resolve,event_logger):
    """Pass precisely elapsed days to the unchanged native role resolver."""
    due=c.execute("select r.actor,r.last_resolved_day "+_NATIVE_ROLE_DEADLINES+
        " and r.last_resolved_day+p.cadence_days<=? order by r.last_resolved_day+p.cadence_days,r.actor",(day,)).fetchall()
    for actor,last in due:
        resolve(c,actor,day-last,event_logger=event_logger)
        c.execute('update sched_native_role_reviews set last_resolved_day=? where actor=?',(day,actor))
    return {'resolved':len(due)}


@contextlib.contextmanager
def native_background_registry(simulation):
    """Extend the pinned native registry without copying its scheduler or resolver."""
    build=simulation.build_default_process_registry
    resolve=simulation._resolve_background_process
    role_review=simulation.process_role_experience_review
    key='actor_background'; role_key='actor_role_experience'
    def build_registry(*args,**kwargs):
        from engine.process_registry import ProcessSpec
        registry=build(*args,**kwargs)
        registry.register(ProcessSpec(key,next_native_background_day,
            lambda c,day:resolve_due_native_background(c,day,resolve),needs_event_logger=False))
        registry.register(ProcessSpec(role_key,next_native_role_day,
            lambda c,day,*,event_logger:resolve_due_native_roles(c,day,role_review,event_logger)))
        return registry
    # Resolve once at the first domain-process slot, never as a side effect
    # of a review. Cadence comes from the configured native profile, not wakeups.
    with patch.object(simulation,'build_default_process_registry',new=build_registry), \
         patch.object(simulation,'_REGISTRY_BLOCK_A',new=(key,role_key)+simulation._REGISTRY_BLOCK_A), \
         patch.object(simulation,'_resolve_background_process',new=lambda *args:None), \
         patch.object(simulation,'process_role_experience_review',new=lambda *args,**kwargs:0):
        yield


def wake_character_reviews(c,actors,review_day):
    """Wake both decision frontiers without duplicating an event or advancing time.

    Native reviews use the next supported day; the subday scheduler may
    reconsider at the next shared frontier, rather than waiting on idle polling.
    """
    actors=sorted(set(actors))
    if not actors:return
    if schema_installed(c,'simulation_profiles'):
        c.executemany('update simulation_profiles set next_review_day=min(next_review_day,?) where actor_id=?',
            ((review_day,actor) for actor in actors))
    wake_subday_reviews(c,actors)


def advance_native_with_instructions(simulation,c,day):
    """Scope the selector to one native call, preserving the original on failure."""
    release_native_camera(c)
    synchronize_native_role_reviews(c,simulation.current_day(c))
    synchronize_native_goals(c,day*48)
    # Wake native reviews for actionable external instructions. Preserve native
    # background-process deadlines rather than imposing a universal polling rate.
    c.execute("""update simulation_profiles set next_review_day=min(next_review_day,?)
        where actor_id in (select actor from sched_instructions
            where actor is not null and choice like 'native:%'
            and activates_tick<=? and (expires_tick is null or expires_tick>?)
            and cancelled_tick is null and interrupted_tick is null
            and consumed_action is null and consumed_decision is null)
        and coalesce(last_review_day,-1)<?""",(day,day*48,day*48,day))
    enforce_stay_constraints(c,day*48)
    original=simulation.decide_actor
    def select(db,actor,tier,date):
        return native_instruction_decision(db,actor,tier,date,original)
    travelling=c.execute("""select id,subject_id,current_location_id from travel_plans
        where subject_kind='actor' and status='active' order by id""").fetchall() if schema_installed(c,'travel_plans') else []
    native_wake=simulation._wake_actor_if_needed
    def wake(db,actor,severity,date):
        if not row(db,"select 1 from actors where id=? and actor_type='character'",(actor,)):
            return native_wake(db,actor,severity,date)
        # Preserve the native severity threshold without tier-dependent promotion.
        if row(db,'select 1 from simulation_profiles where actor_id=? and wake_threshold<=?',(actor,severity)):
            wake_character_reviews(db,(actor,),date+1)
    with native_background_registry(simulation), patch.object(simulation,'decide_actor',new=select), patch.object(simulation,'_wake_actor_if_needed',new=wake):
        events=advance_native_day(simulation,c,day)
    for plan,actor,location in travelling:
        current=row(c,'select status,current_location_id from travel_plans where id=?',(plan,))
        if current is None or current[0]!='active' or current[1]!=location:
            wake_character_reviews(c,(actor,),day+1)
    enforce_stay_constraints(c,day*48)
    return events

def pending_detail_instructions(c,tick):
    return {a for a, in c.execute("""select distinct actor from sched_instructions where actor is not null and kind='once'
        and activates_tick<=? and (expires_tick is null or expires_tick>?)
        and cancelled_tick is null and interrupted_tick is null
        and consumed_action is null and consumed_decision is null
        and (window_start is null or (window_start<window_end and ?%48>=window_start and ?%48<window_end)
             or (window_start>window_end and (?%48>=window_start or ?%48<window_end))) order by actor""",
        (tick,tick,tick,tick,tick,tick))}


def urgent_food_access(c):
    """Potential owned food or actual account; scarcity is not a detail trigger on its own."""
    result=set()
    if schema_installed(c,'possessions'):
        result.update(a for a, in c.execute("select distinct holder_actor_id from possessions where item_type='food' and status='held' and quantity>=1 order by holder_actor_id"))
    if schema_installed(c,'commercial_stock') and schema_installed(c,'market_goods') and schema_installed(c,'civilian_enterprises'):
        result.update(a for a, in c.execute("""select distinct e.owner_actor_id from commercial_stock s join market_goods g on g.id=s.good_id
            join civilian_enterprises e on e.id=s.enterprise_id join actors a on a.id=e.owner_actor_id
            where g.category='food' and s.quantity>=1 and s.location_id=a.current_location_id order by e.owner_actor_id"""))
    result.update(a for a, in c.execute('select actor from sched_accounts order by actor'))
    # A granted cohort food source may enable the same eating candidate. This
    # is intentionally a conservative access signal, not a grant or quantity.
    if schema_installed(c,'sched_collective_food_access') and schema_installed(c,'cohort_memberships'):
        result.update(a for a, in c.execute("""select distinct m.actor_id from cohort_memberships m
            join sched_collective_food_access g on g.cohort=m.cohort_id where m.membership_status='member' order by m.actor_id"""))
    return result


def idle_waits_for_need_event(decision,caps,threshold,food_available):
    """Shared proof that no currently feasible choice requires bounded polling."""
    if not caps.issubset({'idle','native','travel','sleep','eat','eat-stock','meal','family','social','news','market','aid','verify','survey','work'}):
        return False
    if 'needs' not in decision or 'scores' not in decision:return False
    needs=decision['needs']
    if any(k not in ('idle','sleep','travel:cancel') for k in decision['scores']):return False
    if 'sleep' in caps and needs.get('fatigue',0)>=sleep_need_gate(threshold):return False
    if 'family' in caps and needs.get('family_responsibility',0)>=FAMILY_NEED_GATE:return False
    if caps.intersection({'social','news'}) and needs.get('social',0)>=SOCIAL_NEED_GATE:return False
    if needs.get('hunger',0)>=FOOD_NEED_GATE and food_available:return False
    return True


def idle_reconsider_deadline(tick,wait_for_event):
    """Exactly the same bounded attention policy in either storage partition."""
    return None if wait_for_event else tick+4


def idle_waits_for_event(c,actor,decision,food_access):
    """Only defer indefinitely when a new candidate requires a known event."""
    model=row(c,'select b.model,m.sleep_threshold from sched_actor_biology b join sched_biology m on m.id=b.model where b.actor=?',(actor,))
    if model is None:return False
    caps={x.split(':',1)[0] for x, in c.execute('select activity from sched_biology_capabilities where model=?',(model[0],))}
    if not idle_waits_for_need_event(decision,caps,model[1],actor in food_access):return False
    # Actor-scoped ungated providers still require bounded attention.
    for cap,table in (('verify','explore_objectives'),('survey','explore_visits'),('work','work_sites')):
        if cap in caps and schema_installed(c,table) and row(c,f'select 1 from {table} where actor=? limit 1',(actor,)):
            return False
    return True


def wake_idle_food_access(c,food_access):
    """Reuse the frontier's native food-access projection for newly feasible meals."""
    if not food_access:return
    waiting=c.execute("""select q.actor from sched_reconsider q join explore_minds m on m.actor=q.actor
        left join sched_actor_detail d on d.actor=q.actor
        left join sched_need_values n on n.state=d.need_state and n.need='hunger'
        where q.due_tick is null and coalesce(cast(n.number_text as real),json_extract(m.payload,'$.needs.hunger'),0)>=?
        order by q.actor""",(FOOD_NEED_GATE,)).fetchall()
    wake_subday_reviews(c,(a for a, in waiting if a in food_access))


def auto_detail_mode(c,actor,tick):
    """Causal attention, never camera selection."""
    view=actor_detail(c,actor)
    if view['provider']!='specialist':
        return 'detailed' if view['native_tier']=='ACTIVE' else 'aggregate'
    if actor in pending_detail_instructions(c,tick):return 'detailed'
    return 'detailed' if actor_mind(c,actor)['needs'].get('hunger',0)>=100 and actor in urgent_food_access(c) else 'aggregate'


def synchronize_detail(c,tick):
    """Read the decision frontier in one ordered projection, then split only changes."""
    requested=pending_detail_instructions(c,tick);food=urgent_food_access(c)
    profiles=schema_installed(c,'simulation_profiles')
    native_join='left join simulation_profiles p on p.actor_id=a.id' if profiles else ''
    tier='p.tier' if profiles else 'null'
    for actor,policy,mode,shared,mind,hunger,native in c.execute(f"""select a.id,d.policy,d.mode,d.need_state,m.actor,
            coalesce(cast(n.number_text as real),json_extract(m.payload,'$.needs.hunger'),0),{tier}
        from actors a left join explore_minds m on m.actor=a.id left join sched_actor_detail d on d.actor=a.id
        left join sched_need_values n on n.state=d.need_state and n.need='hunger' {native_join}
        where a.actor_type='character' and a.status not in ('dead','deceased','historical')
        and (m.actor is not null or d.policy='auto') order by a.id""").fetchall():
        if policy and policy!='auto':
            if mode=='aggregate' and shared is None and mind is not None:
                transition_detail(c,actor,'aggregate',policy=policy,reason='configured physiology available')
            continue
        target=('detailed' if native=='ACTIVE' else 'aggregate') if mind is None else (
            'detailed' if actor in requested or (hunger>=100 and actor in food) else 'aggregate')
        if policy is None or mode!=target or (target=='aggregate' and shared is None and mind is not None):
            transition_detail(c,actor,target,policy='auto',reason='automatic causal attention')


class InstructionOperations:
    """Instructions and actor-relative observations require only native state."""
    def install_default_biologies(self,c):
        """Conservative, explicit simulation defaults, not native health or resources.

        Caerness's subtype is a narrative role, not a species taxonomy. Known
        life stages have distinct capabilities; explicitly configured species
        take precedence. Unknown living creatures get a minimal physical
        provider and retain any native decision capabilities they already have.
        """
        physical=('sleep','eat','eat-stock')
        ordinary=physical+('native','meal','family','verify','survey','work','social','news','market','aid')
        common={'hunger':30,'fatigue':40,'social':0,'family_responsibility':0,'training_drive':0}
        for stage,scale,duration,threshold,caps in (
                ('infant',1.5,.5,25,physical),
                ('child',1.2,1,40,physical+('family','social','native','meal')),
                ('youth',1,1,45,ordinary),
                ('adult',1,1,45,ordinary),
                ('elder',1,1,40,ordinary),
                ('unknown',1,1,45,ordinary)):
            self.define_biology(c,'native/'+stage,awake_scale=scale,sleep_duration_scale=duration,
                sleep_threshold=threshold,capabilities=caps,initial_needs=common)

    def refresh_roster(self,c):
        """Enrol all living identities, including births and newly resolved members."""
        from .population import reconcile_native_identities
        reconcile_native_identities(c)
        default=row(c,"select 1 from sched_biology where id='native/unknown'")
        tick=val(c,'select tick from explore_clock')
        if default:
            life="left join actor_life_profiles l on l.actor_id=a.id" if schema_installed(c,'actor_life_profiles') else ''
            phase="case when l.life_stage in ('infant','child','youth','adult','elder') then l.life_stage else 'unknown' end" if life else "'unknown'"
            # Native life stages are checked even after initial enrolment; a
            # maturing character changes capabilities without resetting needs.
            rows=c.execute(f"""select a.id,coalesce(s.model,'native/'||{phase}),b.model,m.actor,d.actor
                from actors a {life} left join sched_biology_subtypes s on s.subtype=a.subtype
                left join sched_actor_biology b on b.actor=a.id left join explore_minds m on m.actor=a.id
                left join sched_actor_detail d on d.actor=a.id
                where a.actor_type='character' and a.status not in ('dead','deceased','historical')
                and (b.actor is null or m.actor is null or (b.model like 'native/%' and b.model<>coalesce(s.model,'native/'||{phase})))
                order by a.id""").fetchall()
            defaults={};initial_states={}
            for actor,model,old,mind,detail in rows:
                if model not in defaults:
                    defaults[model]=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(model,)))
                needs=defaults[model]
                if old is not None and mind is None:
                    raise ValueError('Configured character lost its mind')
                if mind is None:
                    if detail is None:
                        # Share the first exact state immediately, so opening
                        # enrolment never materializes hundreds of duplicate needs.
                        if model not in initial_states:initial_states[model]=intern_needs(c,needs)
                        key=initial_states[model]
                        mind=new_activity_mind(needs);mind.pop('needs')
                        c.execute('insert into explore_minds values(?,?)',(actor,dump(mind)))
                        c.execute("insert into sched_actor_detail values(?,'auto','aggregate',?,?)",(actor,key,tick))
                        c.execute('insert into sched_actor_biology values(?,?)',(actor,model))
                    else:self.bind_biology(c,actor,model,initial_needs=needs)
                else:
                    ch=actor_mind(c,actor)
                    # Preserve pre-existing specialist state; add only
                    # unrepresented baseline needs, never reset known values.
                    current=ch.setdefault('needs',{})
                    missing={k:v for k,v in needs.items() if k not in current}
                    if old is not None and old!=model:
                        # An explicit species correction supersedes baseline
                        # drives. Preserve overlapping values and deterministically
                        # initialise new needs; prior values remain in version history.
                        ch['needs']={k:current.get(k,v) for k,v in needs.items()}
                        persist_actor_mind(c,actor,ch)
                    elif missing:
                        current.update(missing);persist_actor_mind(c,actor,ch)
                    if old is None:
                        c.execute('insert into sched_actor_biology values(?,?)',(actor,model))
                    elif old!=model:
                        c.execute('update sched_actor_biology set model=? where actor=?',(model,actor))
                        wake_subday_reviews(c,(actor,))
        elif row(c,'select 1 from sched_biology_subtypes limit 1'):
            # Explicit models also support isolated specialist qualification.
            for actor,model in c.execute("""select a.id,s.model from actors a join sched_biology_subtypes s on s.subtype=a.subtype
                    where a.actor_type='character' and a.status not in ('dead','deceased','historical')
                    and not exists(select 1 from sched_actor_biology b where b.actor=a.id) order by a.id""").fetchall():
                initial=None if row(c,'select 1 from explore_minds where actor=?',(actor,)) else dict(
                    c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(model,)))
                self.bind_biology(c,actor,model,initial_needs=initial)
        # The roster is an execution index, not a historical identity registry.
        c.execute("""delete from sched_roster where actor not in
            (select id from actors where actor_type='character'
                and status not in ('dead','deceased','historical'))""")
        c.execute("""insert into sched_roster(actor,observed_tick)
            select m.actor,? from explore_minds m join actors a on a.id=m.actor
            where a.actor_type='character' and a.status not in ('dead','deceased','historical')
            and not exists(select 1 from sched_roster r where r.actor=m.actor)
            order by m.actor""",(tick,))

    def define_biology(self,c,id,*,awake_scale=1,sleep_scale=1,sleep_duration_scale=1,sleep_threshold=10,capabilities=(),needs=('hunger','fatigue','social','family_responsibility','training_drive'),
                       native_subtypes=(),initial_needs=None):
        """Configure a species or individual biology; no actor ownership distinction."""
        import math
        rates=(awake_scale,sleep_scale,sleep_duration_scale)
        if type(sleep_threshold) not in (int,float) or not math.isfinite(sleep_threshold) or not 0<=sleep_threshold<=100:raise ValueError('Invalid sleep threshold')
        if not isinstance(id,str) or not id or any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in rates):
            raise ValueError('Biology rates must be finite and positive')
        if any(not isinstance(x,str) or not x for x in capabilities):raise ValueError('Invalid activity capability')
        caps=sorted(set(capabilities));active=sorted(set(needs))
        if not set(active).issubset({'hunger','fatigue','social','family_responsibility','training_drive'}):
            raise ValueError('Need has no pinned Aevum provider')
        if any(not isinstance(x,str) or not x for x in native_subtypes):raise ValueError('Invalid native subtype')
        if initial_needs is not None and (not isinstance(initial_needs,dict) or set(initial_needs)!=set(active) or any(
                type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100 for v in initial_needs.values())):
            raise ValueError('Invalid default need values')
        if native_subtypes and initial_needs is None:raise ValueError('Automatic enrollment requires explicit initial needs')
        c.execute('insert into sched_biology values(?,?,?,?,?)',(id,*rates,sleep_threshold))
        c.executemany('insert into sched_biology_capabilities values(?,?)',[(id,x) for x in caps])
        c.executemany('insert into sched_biology_needs values(?,?,?)',[(id,x,(initial_needs or {}).get(x)) for x in active])
        c.executemany('insert into sched_biology_subtypes values(?,?)',[(x,id) for x in sorted(set(native_subtypes))])

    def bind_biology(self,c,actor,model,*,initial_needs=None,initial_mind_fields=None,aggregate=False):
        """Bind a native identity to configurable needs without granting possessions."""
        import math
        if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
            raise ValueError('Unknown or inactive character')
        if not row(c,'select 1 from sched_biology where id=?',(model,)):raise ValueError('Unknown biology')
        required={x for x, in c.execute('select need from sched_biology_needs where model=? order by need',(model,))}
        if row(c,'select 1 from explore_minds where actor=?',(actor,)):
            if initial_needs is not None or initial_mind_fields is not None:raise ValueError('Cannot overwrite existing character mind')
            if set(actor_mind(c,actor)['needs'])!=required:raise ValueError('Existing needs differ from configured biology')
        else:
            if not isinstance(initial_needs,dict) or set(initial_needs)!=required or any(
                    type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=100 for v in initial_needs.values()):
                raise ValueError('New mind requires explicit bounded initial needs')
            mind=new_activity_mind(initial_needs,initial_mind_fields)
            if aggregate:
                if detail_record(c,actor) is not None:raise ValueError('Direct aggregate enrolment requires new detail state')
                key=intern_needs(c,initial_needs)
                c.execute("insert into sched_actor_detail values(?,'aggregate','aggregate',?,?)",(actor,key,self.clock(c)))
                mind.pop('needs')
            c.execute('insert into explore_minds values(?,?)',(actor,dump(mind)))
        c.execute('insert into sched_actor_biology values(?,?)',(actor,model))
        wake_subday_reviews(c,(actor,))
        d=detail_record(c,actor)
        if d and d[1]=='aggregate' and d[2] is None:
            transition_detail(c,actor,'aggregate',policy=d[0],reason='configured physiology available')

    def ensure_enrolled(self,c,actor):
        """Addressing a new identity is atomic with universal enrolment."""
        if not row(c,"select 1 from sched_biology where id='native/unknown'") or row(c,'select 1 from sched_roster where actor=?',(actor,)):
            return
        if not c.in_transaction:raise ValueError('New identity enrolment requires a transaction')
        self.refresh_roster(c)

    def set_detail(self,c,actor,policy):
        if isinstance(actor,dict):
            if set(actor)=={'cohort'}:return self.set_collective_detail(c,actor['cohort'],policy)
            if set(actor)=={'actor'}:actor=actor['actor']
            else:raise ValueError('Unknown detail target')
        if policy not in ('aggregate','detailed','auto'):raise ValueError('Unknown detail policy')
        if not c.in_transaction:raise ValueError('Resolution transition requires a transaction')
        c.execute('savepoint set_detail_policy')
        try:
            self.ensure_enrolled(c,actor)
            mode=auto_detail_mode(c,actor,val(c,'select tick from explore_clock')) if policy=='auto' else policy
            result=transition_detail(c,actor,mode,policy=policy,reason='explicit detail policy')
        except BaseException:
            c.execute('rollback to set_detail_policy')
            c.execute('release set_detail_policy')
            raise
        c.execute('release set_detail_policy')
        return result

    def set_collective_detail(self,c,cohort,policy):
        """Change identified members' detail without allocating anonymous identities."""
        if not c.in_transaction:raise ValueError('Resolution transition requires a transaction')
        if policy not in ('aggregate','detailed','auto'):raise ValueError('Unknown detail policy')
        view=group_view(c,cohort)
        c.execute('savepoint collective_detail')
        try:
            members=[a for a, in c.execute("""select m.actor from sched_group_identities m
                join actors a on a.id=m.actor where m.cohort=? and m.retired=0
                and a.status not in ('dead','deceased','historical') order by m.uid""",(cohort,))]
            results=[self.set_detail(c,actor,policy) for actor in members]
            result=dict(target={'cohort':cohort},policy=policy,anonymous=view['anonymous'],members=results)
        except BaseException:
            c.execute('rollback to collective_detail')
            c.execute('release collective_detail')
            raise
        c.execute('release collective_detail')
        return result

    def _set_resolved_detail(self,c,resolve,policy):
        if not c.in_transaction:raise ValueError('Population resolution requires a transaction')
        if policy not in ('aggregate','detailed','auto'):raise ValueError('Unknown detail policy')
        c.execute('savepoint resolved_detail')
        try:result=self.set_detail(c,resolve(),policy)
        except BaseException:
            c.execute('rollback to resolved_detail')
            c.execute('release resolved_detail')
            raise
        c.execute('release resolved_detail')
        return result

    def set_background_detail(self,c,partition,uid,policy):
        from .population import resolve_background
        return self._set_resolved_detail(c,lambda:resolve_background(c,partition,uid,reason='causal detail resolution'),policy)

    def instruct(self,c,id,actor,choice=None,ticks=None,*,kind='once',priority=0,delay=0,location=None,window=None):
        """Persist an instruction for any living native character, not a camera actor."""
        if isinstance(actor,dict):
            if set(actor)=={'actor'}:actor=actor['actor']
            elif set(actor)=={'cohort'}:
                return self.instruct_collective(c,id,actor['cohort'],choice,ticks,kind=kind,
                    priority=priority,delay=delay,location=location,window=window)
            else:raise ValueError('Unknown instruction target')
        if schema_installed(c,'sched_instructions') and row(c,'select 1 from sched_instructions where cohort is not null and id=?',(id,)):
            raise ValueError('Instruction ID belongs to a collective target')
        choice,bounds=validate_instruction_terms(id,choice,ticks,kind=kind,priority=priority,
            delay=delay,location=location,window=window)
        old=row(c,'select actor,choice,kind,priority,issued_tick,activates_tick,expires_tick,target_location,window_start,window_end from sched_instructions where id=?',(id,))
        if old:
            lifetime=None if old[6] is None else old[6]-old[5]
            requested_location=old[7] if kind=='stay' and location is None else location
            if (old[0],old[1],old[2],old[3],old[5]-old[4],lifetime,old[7],old[8],old[9])!=(actor,choice,kind,priority,delay,ticks,requested_location,*bounds):
                raise ValueError('Conflicting instruction ID')
            return dict(id=id,actor=actor,choice=choice,kind=kind,priority=priority,activates_tick=old[5],expires_tick=old[6],location=old[7],**({'window':list(bounds)} if window is not None else {}))
        if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
            raise ValueError('Unknown or inactive character')
        if kind=='stay':
            current=actor_location(c,actor)
            if location is None:location=current
            if type(location) is not int or not within_location(c,current,location):
                raise ValueError('Stay area must contain the current native location')
        self.ensure_enrolled(c,actor)
        tick=val(c,'select tick from explore_clock');activation=tick+delay;expiry=None if ticks is None else activation+ticks
        c.execute("""insert into sched_instructions
            (id,actor,choice,kind,priority,issued_tick,activates_tick,expires_tick,target_location,window_start,window_end)
            values(?,?,?,?,?,?,?,?,?,?,?)""",(id,actor,choice,kind,priority,tick,activation,expiry,location,*bounds))
        if kind=='goal':synchronize_native_goals(c,tick)
        return dict(id=id,actor=actor,choice=choice,kind=kind,priority=priority,activates_tick=activation,expires_tick=expiry,location=location,**({'window':list(bounds)} if window is not None else {}))

    def instruct_collective(self,c,id,cohort,choice,ticks,**terms):
        """Persist a collective request; identified members use ordinary instructions."""
        if not c.in_transaction:raise ValueError('Collective instruction requires a transaction')
        if type(cohort) is not int:raise ValueError('Invalid target')
        kind=terms['kind'];priority=terms['priority'];delay=terms['delay']
        location=terms['location'];window=terms['window']
        choice,bounds=validate_instruction_terms(id,choice,ticks,kind=kind,priority=priority,
            delay=delay,location=location,window=window)
        old=row(c,'select cohort,choice,kind,priority,activates_tick-issued_tick,target_location,window_start,window_end,expires_tick-activates_tick from sched_instructions where id=?',(id,))
        if old:
            requested_location=old[5] if kind=='stay' and location is None else location
            if tuple(old)!=(cohort,choice,kind,priority,delay,requested_location,*bounds,ticks):raise ValueError('Conflicting instruction ID')
        else:
            group=group_view(c,cohort)
            if kind=='stay':
                if location is None:location=group['location_id']
                if type(location) is not int or not within_location(c,group['location_id'],location):raise ValueError('Invalid stay area')
            tick=val(c,'select tick from explore_clock')
            c.execute('insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick,expires_tick,target_location,window_start,window_end) values(?,?,?,?,?,?,?,?,?,?,?)',
                (id,cohort,choice,kind,priority,tick,tick+delay,None if ticks is None else tick+delay+ticks,location,*bounds))
        self.refresh_collective_instructions(c)
        return dict(id=id,target={'cohort':cohort},choice=choice,kind=kind)

    def project_collective_instruction(self,c,id,actor,*,cohort=None,historical=False):
        """Use the original request and lifecycle for both live and inherited members."""
        parent=row(c,"""select cohort,kind,target_location,expires_tick,cancelled_tick,interrupted_tick
            from sched_instructions where id=? and cohort is not null""",(id,))
        if parent is None or (cohort is not None and parent[0]!=cohort):
            raise ValueError('Unknown originating collective instruction')
        group,kind,location,expiry,cancelled,interrupted=parent
        if historical and kind not in ('once','prefer','avoid'):
            raise ValueError('Invalid originating activity instruction')
        linked=row(c,'select execution from sched_collective_members where instruction=? and actor=?',(id,actor))
        if linked is not None:return linked[0]
        tick=val(c,'select tick from explore_clock')
        if not historical and (cancelled is not None or interrupted is not None or (expiry is not None and expiry<=tick)):
            return None
        if not row(c,"""select 1 from sched_group_identities m join actors a on a.id=m.actor
            where m.cohort=? and m.actor=? and m.retired=0
            and a.actor_type='character' and a.status not in ('dead','deceased','historical')""",(group,actor)):
            raise ValueError('Instruction projection requires a living collective member')
        if kind=='stay' and not within_location(c,actor_location(c,actor),location):return None
        self.ensure_enrolled(c,actor)
        execution='collective:'+json.dumps([id,actor],separators=(',',':'))
        # The parent already passed admission. Copy its original timing and
        # cancellation data, even after expiry, rather than resubmitting it
        # with a new lifetime or inventing a new external request.
        c.execute("""insert into sched_instructions
            (id,actor,choice,kind,priority,issued_tick,activates_tick,expires_tick,target_location,
                window_start,window_end,cancelled_tick,interrupted_tick,interruption_reason)
            select ?,?,choice,kind,priority,issued_tick,activates_tick,expires_tick,target_location,
                window_start,window_end,cancelled_tick,interrupted_tick,interruption_reason
            from sched_instructions where id=?""",(execution,actor,id))
        c.execute('insert into sched_collective_members values(?,?,?)',(id,actor,execution))
        return execution

    def refresh_collective_instructions(self,c):
        """Project requests onto identified members without resolving anonymous ones."""
        if not schema_installed(c,'sched_instructions') or not row(c,'select 1 from sched_instructions where cohort is not null limit 1'):return
        tick=val(c,'select tick from explore_clock')
        # Retiring a permanent population identity ends inherited execution.
        # Social membership is a separate native relationship, not a census.
        c.execute("""update sched_instructions set cancelled_tick=? where cancelled_tick is null
            and id in (select x.execution from sched_collective_members x
                join sched_instructions i on i.id=x.instruction
                where not exists(select 1 from sched_group_identities m join actors a on a.id=m.actor
                    where m.cohort=i.cohort and m.actor=x.actor and m.retired=0
                    and a.status not in ('dead','deceased','historical')))""",(tick,))
        for id,actor in c.execute("""select i.id,m.actor from sched_instructions i
            join sched_group_identities m on m.cohort=i.cohort join actors a on a.id=m.actor
            where i.cancelled_tick is null and i.interrupted_tick is null and (i.expires_tick is null or i.expires_tick>?)
            and m.retired=0 and a.actor_type='character' and a.status not in ('dead','deceased','historical')
            and not exists(select 1 from sched_collective_members x where x.instruction=i.id and x.actor=m.actor)
            order by i.issued_tick,i.id,m.uid""",(tick,)).fetchall():
            self.project_collective_instruction(c,id,actor)
        synchronize_native_goals(c,tick)

    def collective_outcomes(self,c,cohort):
        """Read collective requests and actual anonymous frontier observations."""
        group_view(c,cohort)
        return dict(target={'cohort':cohort},instructions=[dict(r) for r in c.execute(
            'select * from sched_instructions where cohort=? order by issued_tick,id',(cohort,))],
            outcomes=[dict(r) for r in c.execute("""select o.* from sched_collective_outcomes o
                join sched_instructions i on i.id=o.instruction
                where i.cohort=? order by o.tick,o.instruction""",(cohort,))])

    def observe_collective_frontier(self,c,before,after):
        """Record actual anonymous stay compliance; unsupported actions remain pending.

        No movement, food, sleep or goal completion is invented for anonymous
        populations. A stay observation is not a completed once action.
        """
        if not schema_installed(c,'sched_instructions'):return
        seen=set()
        for id,cohort,payload in c.execute("""select id,cohort,json_object('kind',kind,'location',target_location) from sched_instructions
            where cohort is not null and cancelled_tick is null and activates_tick<=? and (expires_tick is null or expires_tick>?)
            order by cohort,priority desc,issued_tick,id""",(before,before)).fetchall():
            terms=json.loads(payload)
            if terms['kind']!='stay' or cohort in seen:continue
            seen.add(cohort)
            group=group_view(c,cohort)
            if not group['anonymous']:continue
            status='within_area' if within_location(c,group['location_id'],terms['location']) else 'outside_area'
            c.execute('insert into sched_collective_outcomes values(?,?,?,?,?)',
                (id,after,status,group['anonymous'],group['location_id']))

    def _instruct_resolved(self,c,resolve,id,choice,ticks,terms):
        """Resolve an already represented identity and submit atomically."""
        if not c.in_transaction:raise ValueError('Resolved instruction requires a transaction')
        c.execute('savepoint resolved_instruction')
        try:
            actor=resolve()
            self.refresh_collective_instructions(c)
            result=self.instruct(c,id,actor,choice,ticks,**terms)
        except BaseException:
            c.execute('rollback to resolved_instruction')
            c.execute('release resolved_instruction')
            raise
        c.execute('release resolved_instruction')
        return result

    def instruct_background(self,c,id,partition,uid,choice=None,ticks=None,**terms):
        """The same instruction, addressed to a stable native background identity."""
        from .population import resolve_background
        return self._instruct_resolved(c,lambda:resolve_background(c,partition,uid,reason='external instruction:'+id),id,choice,ticks,terms)

    def cancel_instruction(self,c,id,actor):
        if isinstance(actor,dict):
            if set(actor)=={'actor'}:actor=actor['actor']
            elif set(actor)=={'cohort'}:
                cohort=actor['cohort']
                instruction=row(c,'select cohort,cancelled_tick from sched_instructions where id=?',(id,))
                if instruction is None or instruction[0]!=cohort:raise ValueError('Unknown instruction for cohort')
                tick=instruction[1] if instruction[1] is not None else val(c,'select tick from explore_clock')
                c.execute('update sched_instructions set cancelled_tick=? where id=?',(tick,id))
                c.execute("""update sched_instructions set cancelled_tick=? where cancelled_tick is null
                    and id in (select execution from sched_collective_members where instruction=?)""",(tick,id))
                synchronize_native_goals(c,val(c,'select tick from explore_clock'))
                return dict(id=id,target=actor,cancelled_tick=tick)
            else:raise ValueError('Unknown instruction target')
        instruction=row(c,'select actor,cancelled_tick from sched_instructions where id=?',(id,))
        if instruction is None or instruction[0]!=actor:
            raise ValueError('Unknown instruction for character')
        tick=instruction[1] if instruction[1] is not None else val(c,'select tick from explore_clock')
        c.execute('update sched_instructions set cancelled_tick=? where id=?',(tick,id))
        synchronize_native_goals(c,val(c,'select tick from explore_clock'))
        return dict(id=id,actor=actor,cancelled_tick=tick)

    def resume_autonomy(self,c,actor):
        """Cancel every pending or active external instruction for this target."""
        if isinstance(actor,dict):
            if set(actor)=={'actor'}:actor=actor['actor']
            elif set(actor)=={'cohort'}:
                group_view(c,actor['cohort'])
                tick=val(c,'select tick from explore_clock')
                ids=[r[0] for r in c.execute("""select id from sched_instructions
                    where cohort=? and cancelled_tick is null and (expires_tick is null or expires_tick>?)
                    order by id""",(actor['cohort'],tick))]
                for id in ids:self.cancel_instruction(c,id,actor)
                return dict(target=actor,cancelled_tick=tick,cancelled=ids)
            else:raise ValueError('Unknown instruction target')
        if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
            raise ValueError('Unknown or inactive character')
        tick=val(c,'select tick from explore_clock')
        ids=[r[0] for r in c.execute("""select id from sched_instructions where actor=? and
            cancelled_tick is null and interrupted_tick is null
            and consumed_action is null and consumed_decision is null
            and (expires_tick is null or expires_tick>?) order by id""",(actor,tick))]
        for id in ids:
            c.execute('update sched_instructions set cancelled_tick=? where id=?',(tick,id))
        synchronize_native_goals(c,tick)
        return {'actor':actor,'cancelled_tick':tick,'cancelled':ids}

    def outcomes(self,c,actor,since=0):
        """Read own action receipts and instruction lifecycle, never another actor's ledger."""
        if type(since) is not int or since<0:raise ValueError('Nonnegative starting tick required')
        if not row(c,"select 1 from actors where id=? and actor_type='character'",(actor,)):
            raise ValueError('Unknown character')
        tick=val(c,'select tick from explore_clock')
        if since>tick:raise ValueError('Starting tick is after the world clock')
        # Some internal receipts include forecasts and the balances of unrelated
        # accounts. Expose only the visible action facts, not their full payloads.
        activities=[]
        own_fields=('status','reason','duration','food','food_consumed','possession',
                    'kin','wages_paid','delivered','contract','order','stock',
                    'objective','claim','reported','actual','check')
        for entry in c.execute("""select a.action,a.kind,a.started_tick,a.due_tick,
                a.finished_tick,a.status,a.start_location,s.result
                from sched_activities a join sched_actions s on s.id=a.action
                where a.actor=? and (a.finished_tick is null or a.finished_tick>=?)
                order by a.started_tick,a.action""",(actor,since)):
            receipt=dict(entry);payload=receipt.pop('result')
            if payload is not None:
                result=json.loads(payload);outcome=result.get('outcome',{})
                receipt['outcome']={k:outcome[k] for k in own_fields if k in outcome}
                receipt['own_needs_after']=result.get('needs',{})
            activities.append(receipt)
        native=[dict(r) for r in c.execute("""select d.id,d.day,d.action_type,d.status decision_status,d.target_goal_id,
                coalesce(x.status,'unqualified') execution_status,x.effect_kind,x.effect_id,x.instruction
                from decisions d left join sched_native_execution x on x.decision=d.id
                where d.actor_id=? and d.day>=? order by d.day,d.id""",(actor,(since+47)//48))]
        instructions=[dict(r) for r in c.execute("""select id,kind,choice,priority,issued_tick,
                activates_tick,expires_tick,target_location,window_start,window_end,
                cancelled_tick,interrupted_tick,interruption_reason,consumed_action,consumed_decision,native_goal
                from sched_instructions where actor=? order by issued_tick,id""",(actor,))]
        return {'actor':actor,'tick':tick,'since_tick':since,'activities':activities,
                'native_decision_receipts':native,'instructions':instructions}

    def native_view(self,c,actor):
        """Actor-relative native observations, without cache writes surviving."""
        return self._native_projection(c,actor,view=True)

    def native_choices(self,c,actor):
        return self._native_projection(c,actor,view=False)

    def _native_projection(self,c,actor,*,view):
        profile=row(c,"""select p.tier,p.forced_tier,p.forced_until_day from simulation_profiles p
            join actors a on a.id=p.actor_id where p.actor_id=? and a.actor_type='character'
            and a.status not in ('dead','deceased','historical')""",(actor,))
        if profile is None and not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
            raise ValueError('Unknown or inactive character')
        day,tick=divmod(val(c,'select tick from explore_clock'),48)
        tier=None if profile is None else (profile[1] if profile[1] and profile[2] is not None and profile[2]>=day else profile[0])
        # Caerness generates an actor-context cache as part of candidate
        # discovery. Roll back the entire projection, including any writes
        # performed by providers, before returning the actor-bounded keys.
        c.execute('savepoint native_choice_projection')
        try:
            if tier is None:
                from engine.decisions import build_actor_context
                envelope,candidates=build_actor_context(c,actor,day),[]
            else:envelope,candidates=native_decision_candidates(c,actor,tier,day)
            result={'actor':actor,'tick':day*48+tick,'actions':sorted('native:'+x.key for x in candidates if allowed_activity(c,actor,'native:'+x.key))}
            if view:
                own=envelope['actor']
                result['self_state']={k:own.get(k) for k in ('id','name','subtype','current_location_id','current_name','home_name','status')}
                result['resources']=envelope['resources']
                result['travel']=[dict(r) for r in c.execute("""select id,status,origin_location_id,destination_location_id,
                    current_location_id,segment_due_day,next_review_day from travel_plans where subject_kind='actor' and subject_id=?
                    and status in ('active','stalled') order by id""",(actor,))]
                result['possessions']=[dict(r) for r in c.execute("""select id,name,item_type,quantity from possessions
                    where holder_actor_id=? and status='held' order by id""",(actor,))]
                result['goals']=[{k:g.get(k) for k in ('id','description','priority','progress','status','target_day')} for g in envelope['goals']]
                result['beliefs']=[{k:b.get(k) for k in ('claim_id','proposition_text','stance','confidence','updated_day')} |
                    {'known_evidence':[{k:e.get(k) for k in ('id','summary','evidence_kind','reliability','polarity','access_kind')} for e in b['evidence']]}
                    for b in envelope['beliefs']]
                result['relationships']=[{k:r.get(k) for k in ('actor_b_id','actor_b_name','stance','familiarity','trust','affection','respect','fear','loyalty','resentment','obligation')} for r in envelope['relationships']]
                result['perception_basis']=envelope['presence']
            return result
        finally:
            c.execute('rollback to native_choice_projection')
            c.execute('release native_choice_projection')


BASIC_ACTIVITY_CANDIDATES={
    False:(('idle','rest',()),),
    True:(('idle','rest',()),('sleep','sleep',(('fatigue',40),))),
}


class Scheduler(Loop,InstructionOperations):
    def __init__(self,sources):
        super().__init__(sources,exploration=False)
        self.configure_activity_kernels()

    def instruct_group(self,c,id,cohort,ordinal,choice=None,ticks=None,**terms):
        """Select an anonymous cohort member and use the common instruction API."""
        return self._instruct_resolved(c,lambda:self.resolve_instruction_member(c,cohort,ordinal),id,choice,ticks,terms)

    def set_group_detail(self,c,cohort,ordinal,policy):
        return self._set_resolved_detail(c,lambda:self.resolve_instruction_member(c,cohort,ordinal),policy)

    def materialise_group_member(self,c,cohort,ordinal):
        """Expose a permanent cohort identity in detailed representation."""
        return self.set_group_detail(c,cohort,ordinal,'detailed')

    def dematerialise_group_member(self,c,cohort,ordinal):
        """Compress an already exposed identity without discarding native state."""
        if not c.in_transaction:raise ValueError('Resolution transition requires a transaction')
        identity=row(c,'select actor,retired from sched_group_identities where cohort=? and uid=?',(cohort,ordinal))
        if identity is None or identity['retired']:raise ValueError('Unknown or retired group identity')
        if identity['actor'] is None:
            return {'cohort':cohort,'uid':ordinal,'mode':'aggregate','actor':None}
        result=self.set_detail(c,identity['actor'],'aggregate')
        return dict(result)|{'cohort':cohort,'uid':ordinal,'actor':identity['actor']}

    def expand_population_execution(self,c,cohort,*,retain_intervals=()):
        """Expand only the unqualified permanent identity spans.

        Each retained span is an exact opening execution interval. Reuse native
        actor creation, physiology and activity inheritance for the complement.
        Never enumerate retained identities merely to skip their extraction.
        """
        if not c.in_transaction:raise ValueError('Population expansion requires a transaction')
        c.execute('savepoint expand_population_execution')
        try:
            from .population import reconcile_group_deaths
            reconcile_group_deaths(c,self.clock(c)//48)
            actors=[];inheritance=[]
            # Validate the immutable opening frontier once, before native extraction.
            from .population import load_identified_group_execution,store_identified_group_execution
            states,frontier=load_identified_group_execution(c,cohort)
            if states and frontier!=self.clock(c):raise ValueError('Population expansion requires current execution frontier')
            opening=sorted((lo,hi,state) for intervals,state in states for lo,hi in intervals)
            requested=list(retain_intervals)
            retained=set(requested)
            if len(retained)!=len(requested) or retained-{(lo,hi) for lo,hi,_ in opening}:
                raise ValueError('Retention requires exact disjoint opening identity intervals')
            survivors=[]
            for lo,hi,state in opening:
                if (lo,hi) in retained:
                    survivors.append(([(lo,hi)],state))
                    continue
                for uid in range(lo,hi+1):
                    actor=resolve_group_member(self,c,cohort,uid,deferred_inheritance=inheritance,opening_state=state)
                    linked=row(c,'select actor from sched_group_identities where cohort=? and uid=?',(cohort,uid))
                    if linked is None or linked[0]!=actor:
                        raise ValueError('Native execution fallback did not preserve identity link')
                    actors.append(actor)
            store_identified_group_execution(c,cohort,survivors,self.clock(c))
            self.refresh_roster(c)
            self.refresh_collective_instructions(c)
            for group,actor,state in inheritance:
                self.inherit_subset_execution(c,group,actor,state,refresh=False)
        except BaseException:
            c.execute('rollback to expand_population_execution')
            c.execute('release expand_population_execution')
            raise
        c.execute('release expand_population_execution')
        return actors

    def resolve_instruction_member(self,c,cohort,ordinal):
        actor=resolve_group_member(self,c,cohort,ordinal)
        self.refresh_collective_instructions(c)
        return actor

    def inherit_subset_execution(self,c,cohort,actor,state,*,refresh=True):
        if refresh:self.refresh_collective_instructions(c)
        tick=self.clock(c)
        previous=-1
        last_learning=None
        for receipt in state.get('activity_receipts',[]):
            activity=receipt['activity']
            finished=receipt['finished_tick']
            start,due=activity['started_tick'],activity['due_tick']
            outcome=receipt['outcome']
            status=activity_receipt_status(outcome)
            if not previous<=start<=finished<=tick or (status!='interrupted' and finished<due):
                raise ValueError('Invalid historical activity interval')
            if outcome.get('duration')!=finished-start:
                raise ValueError('Invalid historical activity duration')
            if status=='completed' and not activity_earns_receipt(outcome['status']):
                raise ValueError('Unknown historical activity outcome')
            action=self.persist_subset_activity(c,cohort,actor,activity)
            c.execute('update sched_activities set status=?,finished_tick=? where action=?',(status,finished,action))
            # Restore verified history, not present-day story projections or effects.
            self.complete_action(c,action,dict(id=action,actor=actor,selected=activity['kind'],
                tick_before=start,tick_after=finished,native_day=finished//48,outcome=outcome,needs=receipt['needs']))
            learning=receipt.get('learning')
            if learning is not None:
                if (status!='completed' or not activity['kind'].startswith('eat:')
                    or learning['signature']!='food:consumed' or learning['value']!=outcome.get('learning')):
                    raise ValueError('Invalid historical activity learning')
                c.execute('insert into sched_learning values(?,?,?,?,?)',(action,actor,learning['signature'],learning['value'],learning['sha256']))
                last_learning=learning['sha256']
            elif status=='completed' and activity['kind'].startswith('eat:'):
                raise ValueError('Completed meal is missing historical learning')
            previous=finished
        memory=state.get('memory')
        if memory is not None:
            blob=bytes.fromhex(memory['hex'])
            if sha(blob)!=memory['sha256'] or (last_learning is not None and last_learning!=memory['sha256']):
                raise ValueError('Invalid inherited specialist memory')
            self.store_memory(c,actor,blob)
        elif last_learning is not None:
            raise ValueError('Historical learning is missing specialist memory')
        activity=state.get('activity')
        if 'reconsider_due_tick' in state:
            due=state['reconsider_due_tick']
            if activity is not None or (due is not None and (type(due) is not int or due<0)):
                raise ValueError('Invalid inherited idle reconsideration')
            c.execute('insert into sched_reconsider values(?,?)',(actor,due))
        if not activity:return
        if activity['started_tick']<previous:
            raise ValueError('Running activity overlaps historical activity')
        if activity['due_tick']<=tick:
            raise ValueError('Settle due subset activity before ownership transfer')
        self.transfer_subset_activity(c,cohort,actor,activity)

    def transfer_subset_activity(self,c,cohort,actor,activity):
        """Transfer a running activity without replaying elapsed physiology."""
        tick=self.clock(c)
        if not activity['started_tick']<=tick<activity['due_tick']:
            raise ValueError('Activity handoff outside running interval')
        return self.persist_subset_activity(c,cohort,actor,activity)

    def persist_subset_activity(self,c,cohort,actor,activity):
        """Write original opening facts for running and historical activities."""
        if not schema_installed(c,'sched_activities'):
            raise ValueError('Activity ownership transfer requires activity schema')
        if row(c,"select 1 from sched_activities where actor=? and status='running'",(actor,)):
            raise ValueError('Activity ownership transfer conflicts with running actor activity')
        start,due,kind,instruction=(activity['started_tick'],activity['due_tick'],activity['kind'],activity.get('instruction'))
        if not supported_frontier_activity(kind):raise ValueError('Unsupported running activity')
        if 'start_location' not in activity:raise ValueError('Activity handoff requires opening location')
        decision=json.loads(dump(activity.get('decision',{})))
        if kind not in ('sleep','idle') and not kind.startswith('eat:'):
            # Specialist settlement must use the actual opening plan, not a
            # new decision made during extraction or fabricated group effects.
            if not isinstance(decision,dict) or decision.get('selected')!=kind or kind not in decision.get('scores',{}):
                raise ValueError('Specialist activity handoff requires opening decision')
            try:
                duration=self.frontier_duration(kind,decision,lambda _:due-start)
                if kind.startswith('verify:'):decision['dc']
            except (KeyError,TypeError) as exc:
                raise ValueError('Specialist activity handoff requires complete opening decision') from exc
            if duration!=due-start:raise ValueError('Specialist activity handoff duration mismatch')
        action=f'frontier:{start}:{actor}'
        execution=self.project_collective_instruction(c,instruction,actor,cohort=cohort,historical=True) if instruction is not None else None
        if captured_basic_activity(activity):
            # Qualified shared opening decisions have precisely the singleton
            # facts, without any identity-specific field in the shared payload.
            decision['actor']=actor
        else:
            decision.update(selected=kind,collective_origin=instruction,collective_started_tick=start,collective_cohort=cohort)
        decision.pop('instruction',None)
        if execution is not None:
            decision['instruction']=execution
            if row(c,"select 1 from sched_instructions where id=? and (consumed_action is not null or consumed_decision is not null)",(execution,)):
                raise ValueError('Inherited collective receipt conflicts with existing execution')
        record=frontier_activity(kind,start,due-start,execution,start_location=activity['start_location'])
        c.execute('insert into sched_actions values(?,?,?,?,null)',(action,actor,start,dump(decision)))
        self.persist_frontier_activity(c,action,actor,record)
        return action

    def persist_frontier_activity(self,c,action,actor,activity):
        """Persist the same activity record for new actions and inherited actions."""
        c.execute("""insert into sched_activities(action,actor,kind,started_tick,due_tick,start_location,status)
            values(?,?,?,?,?,?,'running')""",(action,actor,activity['kind'],activity['started_tick'],activity['due_tick'],activity['start_location']))

    def configure_activity_kernels(self):
        """Load the same pinned core activity kernels for the runtime and qualification."""
        sys.path.insert(0,str(source(self.sources,'questless-*')/'src'))
        from questless.sim.ledger import Ledger,Asset
        from engine import simulation,agriculture,merchant
        from popsim.people import new_person,goal,RECOVERY
        from popsim.planning import BoundedPlanner,PerceivedState,initial,expand
        from popsim.resources import Economy
        from popsim.primitives import available
        from aevum.axiom.resolution import apply_sleep_need_recovery,resolve_self_directed_action
        from aevum.character.decision import record_recent_action
        from onesim.tom import note_perception
        self.Ledger=Ledger;self.Asset=Asset;self.sim=simulation;self.agriculture=agriculture;self.merchant=merchant
        self.new_person=new_person;self.goal=goal;self.recovery=RECOVERY
        self.planner=BoundedPlanner();self.View=PerceivedState;self.initial=initial;self.expand=expand;self.Economy=Economy;self.available=available
        self.sleep=apply_sleep_need_recovery;self.resolve_action=resolve_self_directed_action;self.recent=record_recent_action;self.note=note_perception
    def install(self,c):
        if schema_installed(c,'sched_config'):
            if (not schema_installed(c,'sched_native_role_reviews') or not schema_installed(c,'sched_native_execution') or
                    any(r[1]=='due_tick' and r[3] for r in c.execute('pragma table_info(sched_reconsider)')) or
                    not {'allocated_day','origin'}<={r[1] for r in c.execute('pragma table_info(sched_background_uid_ranges)')} or
                    not schema_installed(c,'sched_background_census') or not schema_installed(c,'sched_named_opening_sources') or
                    not schema_installed(c,'sched_native_life_receipts') or not schema_installed(c,'sched_native_life_cursor') or
                    not schema_installed(c,'sched_census_source_opening') or
                    'reserved_actor_id' not in {r[1] for r in c.execute('pragma table_info(sched_group_identities)')} or
                    not {'life_event_highwater','movement_highwater'}<={r[1] for r in c.execute('pragma table_info(sched_background_census)')} or
                    not row(c,"select 1 from sched_biology where id='native/unknown'")):
                raise ValueError('Obsolete scheduling schema; install from a native world into the current schema')
            self.check(c);return
        def verify_parent(c):
            if schema_installed(c,'explore_clock'):
                integrity(c)
                assert self.clock(c)//48==self.sim.current_day(c)
        parent=begin_layer_install(c,ENVIRONMENT_SCHEMA+SCHEMA+GROUP_SCHEMA,verify_parent)
        if not row(c,'select 1 from explore_clock'):
            # A pristine native world needs no artificial exploration scenario.
            tick=self.sim.current_day(c)*48
            c.execute('insert into explore_clock values(1,?)',(tick,))
            install_world_clock(c,tick)
        release_native_camera(c)
        from .population import reconcile_population
        reconcile_population(c,self.sim.current_day(c),initial=True)
        synchronize_native_role_reviews(c,self.sim.current_day(c))
        self.install_default_biologies(c)
        self.refresh_roster(c)
        c.execute('insert into sched_config select 1,min(actor),? from sched_roster',(parent,))
        self.check(c);c.commit()

    def bind_account(self,c,actor,enterprise,food_good):
        """Link an existing native account without granting cash or inventory."""
        if not row(c,'select 1 from sched_roster where actor=?',(actor,)):
            raise ValueError('No specialist mind for character')
        if not row(c,'select 1 from civilian_enterprises where id=? and owner_actor_id=?',(enterprise,actor)):
            raise ValueError('Native enterprise must belong to character')
        if not row(c,'select 1 from market_goods where id=?',(food_good,)):
            raise ValueError('Unknown native food good')
        c.execute('insert into sched_accounts values(?,?,?)',(actor,enterprise,food_good))
        wake_subday_reviews(c,(actor,))

    def check(self,c):
        integrity(c);tick=self.clock(c)
        validate_detail_storage(c)
        from .population import verify_native_identity_links
        verify_native_identity_links(c)
        if schema_installed(c,'sched_group_identities'):
            from .population import verify_group_identities,load_identified_group_execution,verify_group_actor_reservations
            verify_group_actor_reservations(c)
            for cohort, in c.execute('select cohort from sched_population_groups order by cohort'):
                verify_group_identities(c,cohort)
                # Prove no linked native identity remains in a counted interval
                # and no unlinked living identity has lost its execution state.
                subsets,frontier=load_identified_group_execution(c,cohort)
                if subsets and frontier!=tick:raise ValueError('Population execution frontier mismatch')
        assert not row(c,"""select r.actor from sched_roster r join actors a on a.id=r.actor
            where a.actor_type<>'character' or a.status in ('dead','deceased','historical') limit 1"""), 'Inactive actor retains execution roster membership'
        if row(c,"select 1 from sched_biology where id='native/unknown'"):
            assert not row(c,"""select a.id from actors a left join sched_roster r on r.actor=a.id
                left join sched_actor_biology b on b.actor=a.id left join explore_minds m on m.actor=a.id
                where a.actor_type='character' and a.status not in ('dead','deceased','historical')
                and (r.actor is null or b.actor is null or m.actor is null) limit 1"""), 'Living character missing native execution'
        assert not row(c,"""select i.id from sched_instructions i
            left join sched_native_execution x on x.decision=i.consumed_decision
            left join decisions d on d.id=i.consumed_decision where i.consumed_decision is not null
            and (x.status is not 'verified' or x.instruction is not i.id or d.actor_id is not i.actor)"""), 'Native instruction has no verified execution effect'
        assert tick//48==self.sim.current_day(c)
        assert all(t==tick for t, in c.execute('select observed_tick from sched_roster'))
        assert not c.execute('select 1 from sched_accounts a join civilian_enterprises e on e.id=a.enterprise where e.owner_actor_id<>a.actor or e.cash<0').fetchall()
        for actor,p,h in c.execute('select actor,memory,sha256 from explore_memory'):
            assert sha(p)==h
    def advance_checkpointed(self,c,n):
        """Advance a versioned campaign one committed tick at a time."""
        if type(n) is not int or n<0:
            raise ValueError("Invalid time advance")
        commits=[]
        for _ in range(n):
            _,commit=checkpointed_tick(c,self.simulate_tick)
            commits.append(commit)
        return commits

    def prepare_frontier(self,c):
        """Layer-specific refreshes before selecting any free actor."""

    def close_frontier(self,c):
        """Layer-specific daily projections after all completions."""

    def finish_frontier_action(self,c,action,result):
        self.complete_action(c,action,result)

    def waking_duration(self,c,actor,kind):
        """Consult the pinned Aevum resolution on disposable character state."""
        mind=actor_mind(c,actor)
        scale=1
        if kind=='sleep':
            model=row(c,'select b.sleep_duration_scale from sched_actor_biology a join sched_biology b on b.id=a.model where a.actor=?',(actor,))
            if model is not None:scale=model[0]
        return self.activity_duration(c,mind,kind,scale)

    def activity_duration(self,c,mind,kind,scale=1):
        tick=self.clock(c)
        request={'action':kind,'action_type':'family_duty' if kind=='family' else kind,
            'action_data':{'satisfies':{'family_responsibility':40}} if kind=='family' else {}}
        world={'day':tick//48,'hour':tick%48//2}
        # The pinned Aevum resolver uses name only for descriptive output.
        # Only its duration is retained, so names cannot split equivalent
        # timing computations or distinguish a counted from a native mind.
        projection=dict(mind,name='character')
        scale=float(scale)
        key=dump([world,projection,request,scale])
        cache=getattr(self,'_activity_duration_cache',None)
        if cache is not None and key in cache:return cache[key]
        with contextlib.redirect_stdout(io.StringIO()):
            # Resolve on a disposable copy; only the duration is projected.
            result=self.resolve_action(world,json.loads(dump(projection)),request)
        duration=result['duration_hours']*2*scale
        if duration<=0 or duration!=int(duration):raise ValueError('Activity duration does not fit the shared clock')
        if cache is not None and len(cache)<4096:cache[key]=int(duration)
        return int(duration)

    def frontier_duration(self,kind,decision,duration_for):
        """Resolve duration identically; adapters supply the participant mind."""
        if kind in ('sleep','family'):return duration_for(kind)
        if kind.startswith(('eat:','eat-stock:')):return duration_for('eat')
        if kind in ('idle','market:bid','market:delivery','aid:collect','travel:cancel') or kind.startswith(('work:','social:','news:exchange:')):return 1
        if kind.startswith('survey:'):return 2
        if kind.startswith('verify:'):return decision['verification_journeys'][kind]['ticks']
        if kind=='meal':return len(decision['meal']['steps'])
        raise ValueError(f'Activity {kind} has not been converted to frontier scheduling')

    def basic_activity_candidates(self,needs):
        # The basic candidate set depends only on this feasibility predicate.
        # Construct fresh mutable records from shared immutable descriptions.
        can_sleep=needs.get('fatigue',0)>=MIN_SLEEP_NEED_GATE
        return [dict(name=name,action_type=kind,satisfies=dict(recovery))
            for name,kind,recovery in BASIC_ACTIVITY_CANDIDATES[can_sleep]]

    def food_activity_candidates(self,needs,items):
        """Build identical eating candidates from authorized native possessions."""
        if needs.get('hunger',0)<FOOD_NEED_GATE:return []
        return [dict(name=f'eat:{item}',action_type='eat',
            satisfies={'hunger':self.recovery['consume'][1]}) for item in items]

    def score_activity_candidates(self,c,mind,actions,threshold):
        tick=self.clock(c);world={'day':tick//48,'hour':tick%48//2}
        # Cache only the pure scoring stage, never instruction selection,
        # resource validation, identity-specific execution or world mutation.
        key=dump([world,mind,actions,threshold])
        cache=getattr(self,'_activity_score_cache',None)
        if cache is not None and key in cache:return dict(cache[key])
        scores={a['name']:self.score_action(mind,world,a) for a in actions}
        scores['idle']=-100
        if 'sleep' in scores and mind['needs'].get('fatigue',0)<sleep_need_gate(threshold):scores['sleep']=-101
        if cache is not None and len(cache)<4096:cache[key]=dict(scores)
        return scores

    def select_activity(self,c,target,tick,decision,*,receipts=None):
        """Apply the same instruction and priority policy to every participant."""
        allowed,request=instruction_selection(c,target,tick,decision['scores'],subset_receipts=receipts)
        return choose_frontier_activity(decision,allowed,request)

    def select_subset_activity(self,c,cohort,state,tick,model,scale,threshold,*,capture_basic_decision=False):
        """Use the common activity scoring and instruction selection for a subset."""
        if state.get('activity') is not None:return state
        needs=state['needs']
        mind=new_activity_mind(needs,state.get('mind'))
        actions=self.basic_activity_candidates(needs)
        if needs.get('hunger',0)>=FOOD_NEED_GATE:
            actions.extend(self.food_activity_candidates(needs,
                (f['item'] for f in self.collective_food_candidates(c,cohort))))
        actions=[a for a in actions if model_allows_activity(c,model,a['name'])]
        prior=state.get('memory')
        if prior is not None:prior=(bytes.fromhex(prior['hex']),prior['sha256'])
        scoring_mind=project_learned_preferences(mind,read_memory_snapshot(self,prior))
        scores=self.score_activity_candidates(c,scoring_mind,actions,threshold)
        instruction=None;mode=None
        kind,request,urgent=self.select_activity(c,{'cohort':cohort},tick,dict(needs=needs,scores=scores),
            receipts=completed_subset_instructions(state))
        if request is not None:instruction,kind,mode=request
        if kind=='idle' and instruction is None:
            if not capture_basic_decision:return state
            if row(c,"select 1 from sched_biology where id='native/unknown'"):
                caps={x.split(':',1)[0] for x, in c.execute('select activity from sched_biology_capabilities where model=?',(model,))}
                wait=idle_waits_for_need_event(dict(needs=needs,scores=scores),caps,threshold,
                    self.collective_food_access_signal(c,cohort))
                return dict(state,reconsider_due_tick=idle_reconsider_deadline(tick,wait))
        duration=self.frontier_duration(kind,{},lambda activity:self.activity_duration(c,mind,activity,scale if activity=='sleep' else 1))
        location=val(c,'select location_id from cohorts where id=?',(cohort,))
        decision=None
        if capture_basic_decision and basic_frontier_activity(kind):
            # Admission proves no external candidate provider can contribute.
            # Identical opening facts are recorded by the native singleton path.
            decision=frontier_decision_record(None,tick,location,needs,sha(dump(mind)),kind,scores)
            decision['dc']=12
            if urgent:decision['interruption']='urgent feasible food action'
        return dict(state,activity=frontier_activity(kind,tick,duration,instruction,mode,
            start_location=location,decision=decision))

    def complete_actor_activity(self,c,action,actor,kind,d,fresh,duration):
        """Native actor adapter for non-basic activity settlement."""
        if kind not in fresh['scores']:
            outcome={'status':'invalidated','reason':'activity no longer feasible'}
        elif kind.startswith('verify:'):
            journey=d['verification_journeys'][kind]
            if fresh['verification_journeys'].get(kind)!=journey or journey['ticks']!=duration:
                return {'status':'invalidated','reason':'verification journey changed before completion'}
            previous=getattr(self,'_scheduled_decision',None)
            self._scheduled_decision=fresh
            try:
                outcome=self.retry(c,'scheduler:'+action,kind,dc=d['dc'],advance_clock=False,journey=journey)
            finally:self._scheduled_decision=previous
            if outcome['status'] in ('confirmed','contradicted'):
                self.reward_need(c,actor,'training_drive',40,'train',1)
        elif kind.startswith('survey:'):
            plan=fresh['surveys'][kind]
            outcome=self.run(c,'scheduler:'+action,actor,plan['peer'],plan['site'],skill=100,dc=12,target=plan['room'],defer=True,advance_clock=False)
            if outcome['status']=='objective_created':self.reward_need(c,actor,'training_drive',30,'train',1)
        elif kind=='meal':
            if not same_meal_intention(d,fresh):
                outcome={'status':'invalidated','reason':'meal plan changed before completion'}
            else:outcome=self.meal(c,action,actor,fresh,advance_clock=False)
        elif kind.startswith('eat-stock:'):
            outcome=self.consume_owned_stock(c,action,actor,int(kind.split(':',1)[1]),duration)
        elif kind=='family':
            kin=self.partners(c,actor)
            if not kin:outcome={'status':'invalidated','reason':'kin no longer colocated'}
            else:
                self.reward_need(c,actor,'family_responsibility',40,'family_duty',(duration)/2)
                outcome=self.finish_family(c,action,actor,kin,duration)
        elif kind.startswith('work:'):outcome=self.job_action(c,action,actor,fresh,advance_clock=False)
        elif kind.startswith('social:'):outcome=self.social_action(c,action,actor,fresh,advance_clock=False)
        elif kind.startswith('news:exchange:'):outcome=self.news_action(c,action,actor,fresh,advance_clock=False)
        elif kind=='market:bid':outcome=self.market_bid(c,action,actor,fresh,advance_clock=False)
        elif kind=='market:delivery':outcome=self.food_delivery(c,action,actor,fresh,advance_clock=False)
        elif kind=='aid:collect':outcome=self.aid_action(c,action,actor,fresh,advance_clock=False)
        elif kind=='travel:cancel':
            plan=val(c,"select id from travel_plans where subject_kind='actor' and subject_id=? and status in ('active','stalled') order by id limit 1",(actor,))
            self.api.ecology.cancel_travel(c,plan);outcome={'status':'cancelled','plan':plan}
        else:raise AssertionError(kind)
        return outcome

    def settle_activity_effect(self,kind,consume,specialist=None):
        """One effect dispatcher for singleton and batched participants.

        Adapters supply resource access; unsupported batch effects must not
        silently succeed. Specialist effects currently require a native actor.
        """
        if kind in ('sleep','idle'):return {'status':'completed'}
        if kind.startswith('eat:'):return consume(int(kind.split(':',1)[1]))
        if specialist is None:raise ValueError(f'Activity requires native actor settlement: {kind}')
        return specialist()

    def subset_activity_phase(self,c,cohort,tick,activity):
        """Apply the native completion gate to an unlinked member's native location."""
        if activity is None:return 'running'
        if 'start_location' not in activity:raise ValueError('Activity requires opening location')
        location,status=row(c,'select location_id,status from cohorts where id=?',(cohort,))
        return frontier_completion_status(activity['kind'],activity['started_tick'],activity['due_tick'],tick,
            alive=status=='active',location_unchanged=location==activity['start_location'])

    def finish_subset_activity(self,c,cohort,tick,count,state):
        """Settle one contiguous identity span without inventing member receipts."""
        activity=state.get('activity')
        phase=self.subset_activity_phase(c,cohort,tick,activity)
        if phase=='running':return [(count,state)]
        state.pop('activity')
        if phase=='interrupted':
            return [(count,record_subset_receipt(state,activity,tick,
                {'status':'interrupted','reason':'death, native travel or native location changed'}))]
        canonical=captured_basic_activity(activity)
        unavailable='activity no longer feasible' if canonical else 'food is no longer held or edible'
        def consume(item):
            food=next((f for f in self.collective_food_candidates(c,cohort) if f['item']==item),None)
            if canonical:
                model=val(c,'select model from sched_population_groups where cohort=?',(cohort,))
                # The shared candidate gate is the native completion-time
                # revalidation. Scarce portions are not reserved at opening.
                if (not food or not self.food_activity_candidates(state['needs'],(item,))
                    or not model_allows_activity(c,model,activity['kind'])):
                    return {'status':'invalidated','reason':unavailable}
            portions=min(count,food['portions']) if food else 0
            return self.settle_food_possession(c,item,food['owner'] if food else None,portions)
        outcome=self.settle_activity_effect(activity['kind'],consume)
        portions=outcome.get('food_consumed',0)
        remainder=[]
        learning=None
        if portions:
            if portions<count:
                remainder=[(count-portions,record_subset_receipt(copy.deepcopy(state),activity,tick,
                    {'status':'invalidated','reason':unavailable}))]
                count=portions
            mind=new_activity_mind(state['needs'],state.get('mind'))
            reward_activity_mind(self.recent,mind,tick,'hunger',self.recovery['consume'][1],
                'eat',(tick-activity['started_tick'])/2)
            state['needs']=mind.pop('needs')
            state['mind']=mind
            prior=state.get('memory')
            if prior is not None:prior=(bytes.fromhex(prior['hex']),prior['sha256'])
            link,blob=observed_outcome_snapshot(self,prior,tick*1800,event_type='action',
                signature='food:consumed',outcome='completed',positive=True,delay=0)
            checksum=sha(blob)
            state['memory']={'hex':blob.hex(),'sha256':checksum}
            learning={'signature':'food:consumed','value':link.predicted_value,'sha256':checksum}
            outcome.update(food_consumed=1,learning=link.predicted_value)
        # Lowest permanent identities receive scarce portions first. Every
        # member gets its own outcome and actual closing needs, not a batch count.
        return [(count,record_subset_receipt(state,activity,tick,outcome,learning=learning))]+remainder

    def schedule_subset_activities(self,c,cohort,tick,model,scale,threshold,*,interval=None):
        from .population import load_identified_group_execution, store_identified_group_execution, transform_identified_execution_subsets
        states,frontier=load_identified_group_execution(c,cohort)
        if frontier!=tick:raise ValueError('Subset scheduling frontier mismatch')
        def transition(count,state):
            updated=[]
            activity=state.get('activity')
            if activity:
                instruction=activity.get('instruction')
                cancelled=instruction_cancelled(c,instruction,tick)
                reason=activity_interruption(activity['kind'],cancelled=bool(cancelled),
                    hunger=state['needs'].get('hunger',0),
                    food_feasible=lambda:bool(self.collective_food_candidates(c,cohort)))
                if reason:
                    # Elapsed physiology is already persisted. No completion
                    # success or meal debit is earned by an interrupted action.
                    state.pop('activity')
                    record_subset_receipt(state,activity,tick,{'status':'interrupted','reason':reason})
            updated.append((count,self.select_subset_activity(c,cohort,state,tick,model,scale,threshold)))
            return updated
        if interval is None:
            updated=transform_identified_execution_subsets(states,transition)
        else:
            first,last=interval
            updated=[]
            for intervals,state in states:
                for lo,hi in intervals:
                    left,right=max(lo,first),min(hi,last)
                    if left>right:
                        updated.append(([(lo,hi)],state));continue
                    if lo<left:updated.append(([(lo,left-1)],state))
                    updated.extend(transform_identified_execution_subsets([([(left,right)],state)],transition))
                    if right<hi:updated.append(([(right+1,hi)],state))
        store_identified_group_execution(c,cohort,updated,tick)
        return any(state.get('activity') is not None for _,state in updated)

    def collective_activity_participants(self,c):
        """Enumerate compressed participants for the common scheduling frontier."""
        if not schema_installed(c,'sched_population_groups'):return []
        participants=[]
        for cohort,model,scale,threshold in c.execute("""select g.cohort,g.model,b.sleep_duration_scale,b.sleep_threshold
            from sched_population_groups g join sched_biology b on b.id=g.model
            join cohorts x on x.id=g.cohort
            where x.status='active' order by g.cohort""").fetchall():
            if not group_view(c,cohort)['anonymous']:continue
            participants.append((cohort,model,scale,threshold))
        return participants


    def simulate_tick(self,c):
        """Scope disposable scoring memoization to one simulation frontier."""
        self._activity_score_cache={}
        self._activity_duration_cache={}
        try:return self._simulate_tick(c)
        finally:
            self._activity_score_cache=None
            self._activity_duration_cache=None

    def settle_frontier_actor(self,c,activity,now):
        action,actor,kind,start,due,location,current,alive,travel=activity
        phase=frontier_completion_status(kind,start,due,now,alive=bool(alive),location_unchanged=current==location,travel=bool(travel))
        if phase=='interrupted':
            outcome={'status':'interrupted','reason':'death, native travel or native location changed'}
        elif phase=='running':
            return
        else:
            d=json.loads(val(c,'select decision from sched_actions where id=?',(action,)))
            def consume(item):
                if d.get('collective_cohort') is not None:
                    return self.consume_inherited_food(c,action,actor,d['collective_cohort'],item,now-start)
                fresh=capability_decision(c,actor,self.decide(c,actor))
                if kind not in fresh['scores']:
                    return {'status':'invalidated','reason':'activity no longer feasible'}
                if not row(c,'select 1 from possessions where id=? and holder_actor_id=?',(item,actor)):
                    cohort=self.actor_collective_food_grants(c,actor).get(item)
                    if cohort is not None:return self.consume_inherited_food(c,action,actor,cohort,item,now-start)
                return self.consume_possession(c,action,actor,item,now-start)
            def specialist():
                fresh=capability_decision(c,actor,self.decide(c,actor))
                fresh['selected']=kind
                return self.complete_actor_activity(c,action,actor,kind,d,fresh,now-start)
            outcome=self.settle_activity_effect(kind,consume,specialist)
            if self.clock(c)!=now:
                raise ValueError('Activity settlement must not advance the shared world clock')
        status=activity_receipt_status(outcome)
        outcome['duration']=now-start
        c.execute('update sched_activities set status=?,finished_tick=? where action=?',(status,now,action))
        self.finish_frontier_action(c,action,dict(id=action,actor=actor,selected=kind,tick_before=start,
            tick_after=now,native_day=self.sim.current_day(c),outcome=outcome,needs=actor_mind(c,actor)['needs']))
        # Idle polling is not a meaningful event. Other settled activities wake
        # both review frontiers at their next supported boundaries.
        if alive and kind!='idle':
            wake_character_reviews(c,(actor,),now//48+1)

    def settle_activity_frontier(self,c,now,*,include_actors=True):
        from .population import load_identified_group_execution,store_identified_group_execution,transform_identified_execution_subsets
        pending=[]
        groups={}
        if include_actors:
            travel_sql="""exists(select 1 from travel_plans p where p.subject_kind='actor' and p.subject_id=x.actor and p.status='active')""" if schema_installed(c,'travel_plans') else '0'
            has_identities=schema_installed(c,'sched_native_identities')
            identity_join='left join sched_native_identities i on i.actor=x.actor' if has_identities else ''
            identity_columns='i.origin,i.partition_id,i.uid' if has_identities else 'null,null,null'
            actors=c.execute(f"""select x.action,x.actor,x.kind,x.started_tick,x.due_tick,x.start_location,
                    a.current_location_id,a.status not in ('dead','deceased','historical'),{travel_sql},{identity_columns}
                    from sched_activities x join actors a on a.id=x.actor {identity_join} where x.status='running'
                    and (x.due_tick<=? or a.status in ('dead','deceased','historical') or a.current_location_id is not x.start_location
                         or (x.kind<>'travel:cancel' and {travel_sql})) order by x.actor,x.action""",(now,)).fetchall()
            for entry in actors:
                activity=tuple(entry[:9])
                key=permanent_execution_key(activity[1],entry[9:])
                pending.append(((*key,activity[0]),'actor',activity))
        if schema_installed(c,'sched_group_execution_membership'):
            for cohort, in c.execute('select distinct cohort from sched_group_execution_membership order by cohort').fetchall():
                states,frontier=load_identified_group_execution(c,cohort)
                if frontier!=now:raise ValueError('Subset completion frontier mismatch')
                groups[cohort]=[]
                due=False
                for intervals,state in states:
                    activity=state.get('activity')
                    for first,last in intervals:
                        if self.subset_activity_phase(c,cohort,now,activity)!='running':
                            pending.append((('cohort',cohort,first,''),'subset',(cohort,first,last,state)))
                            due=True
                        else:groups[cohort].append(([(first,last)],state))
                if not due:del groups[cohort]
        # One ordered frontier, independent of materialisation or state sharing.
        for key,kind,participant in sorted(pending,key=lambda entry:entry[0]):
            if kind=='actor':self.settle_frontier_actor(c,participant,now)
            else:
                cohort,first,last,state=participant
                result=transform_identified_execution_subsets([([(first,last)],state)],
                    lambda count,value:self.finish_subset_activity(c,cohort,now,count,value))
                groups[cohort].extend(result)
        for cohort,states in groups.items():
            store_identified_group_execution(c,cohort,states,now)

    def interrupt_frontier_actor(self,c,tick,participant,urgent_food):
        action,actor,start,kind,travel,hunger,alive=participant
        instruction=val(c,"select json_extract(decision,'$.instruction') from sched_actions where id=?",(action,))
        cancelled=instruction_cancelled(c,instruction,tick)
        reason=activity_interruption(kind,alive=bool(alive),cancelled=bool(cancelled),travel=bool(travel),hunger=hunger,
            food_feasible=lambda:actor in urgent_food and urgent_choice(capability_decision(c,actor,self.decide(c,actor))))
        if reason:
            c.execute("update sched_activities set status='interrupted',finished_tick=? where action=?",(tick,action))
            self.finish_frontier_action(c,action,dict(id=action,actor=actor,selected=kind,tick_before=start,tick_after=tick,
                native_day=self.sim.current_day(c),outcome={'status':'interrupted','reason':reason,'duration':tick-start},
                needs=actor_mind(c,actor)['needs']))
            if alive and kind!='idle':
                wake_character_reviews(c,(actor,),tick//48+1)

    def schedule_frontier_actor(self,c,tick,actor,universal,food_access=None):
        if active_native_travel(c,actor):
            # Native ecology owns direction, duration and progress. Do not
            # create one idle receipt per transit tick. A cancellation
            # instruction can still use the common activity entry point.
            _,request=instruction_selection(c,actor,tick,{'travel:cancel'})
            if request is None:return
        action=f'frontier:{tick}:{actor}'
        actor,d,_,selected=self.register_action(c,action,actor,12,defer_idle=universal)
        if selected=='idle' and universal and not d.get('instruction'):
            access=urgent_food_access(c) if food_access is None else food_access
            due=idle_reconsider_deadline(tick,idle_waits_for_event(c,actor,d,access))
            c.execute('insert into sched_reconsider values(?,?) on conflict(actor) do update set due_tick=excluded.due_tick',(actor,due))
            return
        c.execute('delete from sched_reconsider where actor=?',(actor,))
        duration=self.frontier_duration(selected,d,lambda kind:self.waking_duration(c,actor,kind))
        activity=frontier_activity(selected,tick,duration,d.get('instruction'),start_location=actor_location(c,actor),decision=d)
        self.persist_frontier_activity(c,action,actor,activity)

    def enrol_background_batch(self,c,identities):
        """Explicit bounded correctness path for permanent background identities.

        Callers select the identities; no census-wide expansion or invented
        autonomous history. All resolved actors use the normal roster.
        """
        from .population import resolve_background
        if not c.in_transaction:raise ValueError('Background enrolment requires a transaction')
        if not row(c,"select 1 from sched_biology where id='native/unknown'"):
            raise ValueError('Universal biology must be installed')
        ordered=sorted(set(identities))
        c.execute('savepoint enrol_background_batch')
        try:
            actors=[resolve_background(c,partition,uid,reason='autonomous execution enrolment')
                for partition,uid in ordered]
            self.refresh_roster(c)
            if any(not row(c,'select 1 from sched_roster where actor=?',(actor,)) for actor in actors):
                raise ValueError('Background identity lacks autonomous execution ownership')
        except BaseException:
            c.execute('rollback to enrol_background_batch')
            c.execute('release enrol_background_batch')
            raise
        c.execute('release enrol_background_batch')
        return dict(zip(ordered,actors))

    def compressed_basic_environment(self,c,tick):
        """Prove this subday frontier has no unqualified provider or native day event."""
        if (tick+1)//48!=tick//48:return False
        # Story settlement, additional candidate providers and layer hooks
        # have not been qualified against unlinked execution.
        if any(getattr(type(self),method) is not getattr(Scheduler,method) for method in
               ('decide','prepare_frontier','close_frontier','finish_frontier_action','advance')):
            return False
        # An explorer could discover or address a newly visible character.
        # Do not infer absence of interaction merely from the current need.
        return not any(schema_installed(c,table) and row(c,f'select 1 from {table} limit 1')
            for table in ('explore_visits','explore_objectives','explore_position'))

    def compressed_basic_plan(self,c,tick,participant,*,running_only=False):
        """Admit equivalent basic intervals; all other work uses native execution.

        Newly reserved identities have no independent kin, accounts, possessions,
        native decision profiles or map evidence. A colocated external character
        is admitted only as an explicit food owner; no other cohort or ecological
        review can participate before this interval closes.
        """
        from .population import load_identified_group_execution
        cohort,model,scale,threshold=participant
        location,due=row(c,"""select x.location_id,g.next_tick from cohorts x
            join sched_population_groups g on g.cohort=x.id where x.id=?""",(cohort,))
        if location is None or due<=tick+1:return None
        caps={name for name, in c.execute('select activity from sched_biology_capabilities where model=?',(model,))}
        if not caps.issubset({'sleep','idle','eat','eat-stock'}):return None
        if row(c,"""select 1 from actors a where a.actor_type='character'
            and a.status not in ('dead','deceased','historical') and a.current_location_id=?
            and not exists(select 1 from sched_group_identities i where i.cohort=? and i.actor=a.id and i.retired=0)
            and not exists(select 1 from sched_collective_food_access g
                join sched_actor_biology ab on ab.actor=g.owner
                where g.cohort=? and g.owner=a.id and not exists(
                    select 1 from sched_biology_capabilities cap where cap.model=ab.model
                    and cap.activity not in ('sleep','idle','eat','eat-stock'))) limit 1""",
            (location,cohort,cohort)):return None
        if row(c,"""select 1 from sched_population_groups g join cohorts x on x.id=g.cohort
            where g.cohort<>? and x.location_id=? and x.status='active' limit 1""",(cohort,location)):return None
        if row(c,"""select 1 from sched_instructions where cohort=?
            and (kind not in ('once','prefer','avoid') or (choice not in ('sleep','idle') and choice not like 'eat:%')) limit 1""",(cohort,)):return None
        states,frontier=load_identified_group_execution(c,cohort)
        if not states or frontier!=tick:raise ValueError('Compressed execution requires current identity frontier')
        requests=c.execute('select id,kind from sched_instructions where cohort=?',(cohort,)).fetchall()
        plan=[]
        for intervals,state in states:
            updated=self.compressed_basic_state(c,cohort,state,tick,model,scale,threshold,requests,running_only=running_only)
            if updated is None:
                # During opening selection only, an ineligible state can
                # fall back without materialising independent eligible spans.
                # Closing advancement must validate every retained identity.
                if running_only:return None
                continue
            plan.append((intervals,updated))
        return plan or None

    def compressed_basic_state(self,c,cohort,state,tick,model,scale,threshold,requests,*,running_only):
        """Admit one exact equivalent state, independent of other cohort members."""
        if set(state)-{'needs','mind','activity','activity_receipts','reconsider_due_tick','memory'}:return None
        if any(not captured_basic_activity(receipt['activity']) for receipt in state.get('activity_receipts',[])):return None
        # Waiting identities with unconsumed collective requests use native
        # reconsideration until the entire request lifecycle is qualified.
        completed=completed_subset_instructions(state)
        unresolved=any(kind!='once' or instruction not in completed for instruction,kind in requests)
        if 'reconsider_due_tick' in state:
            due=state['reconsider_due_tick']
            if (state.get('activity') is not None or unresolved
                or (due is not None and (type(due) is not int or due<0))):return None
            # An indefinite native waiter is woken by a grant signal once
            # the food gate opens; a bounded deadline remains unchanged.
            food_wake=(due is None and state['needs'].get('hunger',0)>=FOOD_NEED_GATE
                       and self.collective_food_access_signal(c,cohort))
            if not food_wake and (due is None or due>tick):return state
            if running_only:return None
            state=dict(state)
            state.pop('reconsider_due_tick')
        if state.get('activity') is None:
            if running_only:return None
            state=self.select_subset_activity(c,cohort,state,tick,model,scale,threshold,capture_basic_decision=True)
        if 'reconsider_due_tick' in state:return None if unresolved else state
        activity=state.get('activity')
        if (not activity or not captured_basic_activity(activity)
            or activity['started_tick']>tick
            or self.subset_activity_phase(c,cohort,tick,activity)!='running'
            or instruction_cancelled(c,activity.get('instruction'),tick)):
            return None
        # Urgent interruption of an existing sleep transfers to native
        # execution until the interruption/restart lifecycle is qualified.
        if activity_interruption(activity['kind'],hunger=state['needs'].get('hunger',0),
            food_feasible=lambda:model_allows_activity(c,model,'eat')
                and bool(self.collective_food_candidates(c,cohort))):return None
        return state

    def expand_native_populations(self,c,*,retain=()):
        retain=set(retain)
        for cohort, *_ in self.collective_activity_participants(c):
            if cohort not in retain:self.expand_population_execution(c,cohort)
        if {cohort for cohort,*_ in self.collective_activity_participants(c)}-retain:
            raise ValueError('Population expansion left unqualified counted participants')

    def schedule_activity_frontier(self,c,tick):
        # Qualify a bounded compressed interval before the ordinary native
        # frontier. Unproven candidates use the existing singleton fallback.
        from .population import store_identified_group_execution
        plans={}
        participants=self.collective_activity_participants(c)
        if participants and self.compressed_basic_environment(c,tick):
            for participant in participants:
                plan=self.compressed_basic_plan(c,tick,participant)
                if plan is not None:
                    cohort=participant[0]
                    plans[cohort]=plan
                    intervals=[interval for members,_ in plan for interval in members]
                    retained=sum(hi-lo+1 for lo,hi in intervals)
                    if retained<val(c,"select count(*) from sched_group_identities where cohort=? and retired=0 and actor is null",(cohort,)):
                        self.expand_population_execution(c,cohort,retain_intervals=intervals)
        self.expand_native_populations(c,retain=plans)
        for cohort,plan in plans.items():
            store_identified_group_execution(c,cohort,plan,tick)
        synchronize_detail(c,tick)
        if row(c,"select 1 from sched_instructions where kind='stay' limit 1"):
            enforce_stay_constraints(c,tick)
        self.prepare_frontier(c)
        travel_sql="""exists(select 1 from travel_plans p where p.subject_kind='actor' and p.subject_id=x.actor and p.status='active')""" if schema_installed(c,'travel_plans') else '0'
        urgent_food=urgent_food_access(c)
        wake_idle_food_access(c,urgent_food)
        running=c.execute(f"""select x.action,x.actor,x.started_tick,x.kind,
                {travel_sql},coalesce(cast(n.number_text as real),json_extract(m.payload,'$.needs.hunger'),0),
                a.status not in ('dead','deceased','historical')
                from sched_activities x join actors a on a.id=x.actor join explore_minds m on m.actor=x.actor
                left join sched_actor_detail d on d.actor=x.actor left join sched_need_values n on n.state=d.need_state and n.need='hunger'
                where x.status='running' order by x.actor""").fetchall()
        # Interruptions, starts and completions share permanent identity order.
        identities={actor:(origin,partition,uid) for actor,origin,partition,uid in c.execute(
            'select actor,origin,partition_id,uid from sched_native_identities')} if schema_installed(c,'sched_native_identities') else {}
        def key(actor):return permanent_execution_key(actor,identities.get(actor))
        for participant in sorted(running,key=lambda entry:(key(entry[1]),entry[0])):
            self.interrupt_frontier_actor(c,tick,participant,urgent_food)
        universal=row(c,"select 1 from sched_biology where id='native/unknown'") is not None
        # An idle decision waits for a known event when eligibility is closed,
        # otherwise uses bounded attention. Instructions bypass either delay.
        free=c.execute("""select r.actor from sched_roster r join actors a on a.id=r.actor
                left join sched_reconsider q on q.actor=r.actor
                where a.status not in ('dead','deceased','historical') and (q.actor is null or q.due_tick<=? or exists(
                    select 1 from sched_instructions i where i.actor=r.actor and i.kind in ('once','prefer','avoid')
                    and i.choice not like 'native:%' and i.activates_tick<=? and (i.expires_tick is null or i.expires_tick>?)
                    and i.cancelled_tick is null and i.interrupted_tick is null and i.consumed_action is null and i.consumed_decision is null)) and not exists
                (select 1 from sched_activities x where x.actor=r.actor and x.status='running')
                order by r.actor""",(tick,tick,tick)).fetchall()
        for actor, in sorted(free,key=lambda entry:key(entry[0])):
            self.schedule_frontier_actor(c,tick,actor,universal,urgent_food)

    def _simulate_tick(self,c):
        """Start free actors' converted activities, then move one shared frontier.

        Unsupported handlers fail closed until converted to persistent stages;
        falling back to idle would silently fabricate behaviour. The caller
        must own a transaction (checkpointed_tick does).
        """
        if not c.in_transaction:raise ValueError('Simulation tick requires a transaction')
        tick=self.clock(c)
        # A caller may have rolled back a prior frontier without closing the
        # connection; SQL timestamps must start from the persisted clock.
        install_world_clock(c,tick)
        self.refresh_roster(c)
        self.refresh_collective_instructions(c)
        self.schedule_activity_frontier(c,tick)
        # Exactly one elapsed half-hour, irrespective of the number of actors.
        self.advance(c,1,settle_actors=True)
        self.close_frontier(c)
        self.check(c)

    def advance(self,c,n,sleep_actor=None,skip_actor=None,*,settle_actors=False):
        if type(n) is not int or n<0:raise ValueError('Invalid time advance')
        old=self.clock(c);new=old+n
        if n>1 and schema_installed(c,'sched_population_groups') and row(c,'select 1 from sched_population_groups limit 1'):
            raise ValueError('Population events require advancing through the shared frontier one tick at a time')
        assert self.sim.current_day(c)==old//48
        retained=set()
        if n and settle_actors:
            participants=self.collective_activity_participants(c)
            if participants:
                if n!=1 or not self.compressed_basic_environment(c,old):
                    raise ValueError('Unqualified compressed execution interval')
                for participant in participants:
                    if self.compressed_basic_plan(c,old,participant,running_only=True) is None:
                        raise ValueError('Unqualified compressed basic participant')
                    retained.add(participant[0])
        synchronize_native_goals(c,old)
        enforce_stay_constraints(c,old)
        # Native processes may create minds as well as actors. Capture opening
        # membership before any native mutation so closing-boundary arrivals
        # never receive physiology for elapsed time before their resolution.
        opening_minds={actor for actor, in c.execute('select actor from explore_minds')}
        # Every crossing invokes the native full-world day scheduler once. No shadow calendar.
        for day in range(old//48+1,new//48+1):
            if row(c,'select 1 from explore_position'):raise ValueError('Midnight while interior movement active; split activity at boundary')
            # Domain processes and native actor reviews still run on the same connection.
            # Only native review candidate selection is influenced by instructions.
            events=advance_native_with_instructions(self.sim,c,day)
            from .population import reconcile_population
            reconcile_population(c,day)
            c.execute('insert into sched_clock_events values(?,?,?)',(day*48,day,len(events)))
        install_world_clock(c,new)
        c.execute('update explore_clock set tick=?',(new,))
        sleep_actors={a for a, in c.execute("""select actor from sched_activities
            where actor is not null and status='running' and kind='sleep' and started_tick<=? and due_tick>=? order by actor""",(old,new))}
        rates={a:(awake,sleep) for a,awake,sleep in c.execute('select a.actor,b.awake_scale,b.sleep_scale from sched_actor_biology a join sched_biology b on b.id=a.model order by a.actor')}
        dead={a for a, in c.execute("select id from actors where status in ('dead','deceased','historical') order by id")}
        dead.update(actor for actor, in c.execute('select actor from explore_minds') if actor not in opening_minds)
        # Disposable frontier-local kernel results shared by every representation.
        awake_kernel,sleep_kernel=frontier_physiology_kernels(self.api.apply_awake_need_drift,self.sleep)
        wake=advance_actor_minds(c,n,awake_kernel,sleep=sleep_kernel,sleep_actor=sleep_actor,skip_actor=skip_actor,sleep_actors=sleep_actors,rates=rates,skip_actors=dead)
        wake_character_reviews(c,wake,new//48+1)
        c.execute('update sched_roster set observed_tick=?',(new,))
        if n:
            if settle_actors and {cohort for cohort,*_ in self.collective_activity_participants(c)}!=retained:
                raise ValueError('Unexpected counted identities during physiology frontier')
            # The two storage partitions are disjoint and use the same cached
            # physiological kernel. No member receives both integrations.
            if retained or not settle_actors:advance_group_needs(c,old,new,awake_kernel,sleep_kernel)
            advance_groups(c,new)
            self.settle_activity_frontier(c,new,include_actors=settle_actors)
            self.observe_collective_frontier(c,old,new)
        # Births/materializations created during a native day are enrolled at
        # this frontier, not charged physiology for time before they existed.
        if settle_actors:self.expand_native_populations(c,retain=retained)
        if row(c,"select 1 from sched_biology where id='native/unknown'"):self.refresh_roster(c)
        synchronize_native_goals(c,new)
        enforce_stay_constraints(c,new)
    def accounts(self,c):
        from .economy import AccountOperations
        return AccountOperations.accounts(self,c)

    def meal_view(self,c,actor,accounts):
        from .economy import AccountOperations
        return AccountOperations.meal_view(self,c,actor,accounts)

    partners = CharacterOperations.partners
    planning_person = CharacterOperations.planning_person
    memory_bias = CharacterOperations.memory_bias
    def market_filter(self):return ''
    def decide(self,c,actor):
        ch=actor_mind(c,actor);loc=actor_location(c,actor)
        actions=self.basic_activity_candidates(ch['needs'])
        threshold=row(c,'select b.sleep_threshold from sched_actor_biology a join sched_biology b on b.id=a.model where a.actor=?',(actor,))
        threshold=threshold[0] if threshold else 10
        fatigue=ch['needs'].get('fatigue',0)
        from .information import pending_map_objectives
        verification_journeys={}
        for oid,p,claim in pending_map_objectives(c,actor):
            o=json.loads(p)
            if allowed_activity(c,actor,oid) and loc==val(c,'select parent_location_id from locations where id=?',(o['site'],)):
                journey=self.verification_journey(c,loc,o['site'])
                if journey is not None:
                    verification_journeys[oid]=journey
                    actions.append(dict(name=oid,action_type='train',satisfies={'training_drive':40}))
        # Discover candidate maps from the actor's own prior room observations, not unseen rooms.
        # Offer at most one unsent map per source–recipient–room; the recipient then decides independently.
        survey={}
        for site,room in c.execute('select distinct site,room from explore_visits where actor=? order by site,room',(actor,)):
            if loc!=val(c,'select parent_location_id from locations where id=?',(site,)):continue
            for peer, in c.execute('select actor from sched_roster where actor<>? order by actor',(actor,)):
                if actor_location(c,peer)!=loc:continue
                if row(c,'select 1 from explore_reports r join explore_maps m on m.id=r.map_id where r.source=? and r.recipient=? and m.site=? and m.room=?',(actor,peer,site,room)):continue
                name=f'survey:{site}:{room}:{peer}';survey[name]={'site':site,'room':room,'peer':peer}
                actions.append(dict(name=name,action_type='train',satisfies={'training_drive':30}))
        family=self.partners(c,actor)
        if family and ch['needs'].get('family_responsibility',0)>=FAMILY_NEED_GATE:actions.append(dict(name='family',action_type='family_duty',satisfies={'family_responsibility':40}))
        acc=self.accounts(c) if row(c,'select 1 from sched_accounts where actor=?',(actor,)) else {};meal=self.meal_view(c,actor,acc)
        if meal and ch['needs'].get('hunger',0)>=FOOD_NEED_GATE:actions.append(dict(name='meal',action_type='prepare',satisfies={'hunger':23}))
        if ch['needs'].get('hunger',0)>=FOOD_NEED_GATE:
            actions.extend(self.food_activity_candidates(ch['needs'],(item for item, in c.execute("""select id from possessions where holder_actor_id=? and status='held'
                    and item_type='food' and quantity>=1 order by id""",(actor,)))))
            existing={a['name'] for a in actions}
            actions.extend(a for a in self.food_activity_candidates(ch['needs'],self.actor_collective_food_grants(c,actor)) if a['name'] not in existing)
            # Native stock is the authority; private enterprise inventory can
            # feed its owner, never another actor without a native transaction.
            # An explicitly bound account already has its own meal provider.
            if actor not in acc and allowed_activity(c,actor,'eat-stock') and schema_installed(c,'commercial_stock'):
                for stock, in c.execute("""select s.id from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id
                    join market_goods g on g.id=s.good_id where e.owner_actor_id=? and s.location_id=?
                    and g.category='food' and s.quantity>=1 order by s.id""",(actor,loc)):
                    actions.append(dict(name=f'eat-stock:{stock}',action_type='eat',satisfies={'hunger':self.recovery['consume'][1]}))
        # Restore learned scoring preference from the SAME identity's memory.
        ch=project_learned_preferences(ch,read_actor_memory(self,c,actor))
        tick=self.clock(c)
        scores=self.score_activity_candidates(c,ch,actions,threshold)
        # Travel cancellation is externally requested; it does not alter autonomous preferences.
        selected=best_scored_action(scores)
        travel=row(c,"select id from travel_plans where subject_kind='actor' and subject_id=? and status in ('active','stalled') order by id limit 1",(actor,))
        if travel is not None:scores['travel:cancel']=-101
        return capability_decision(c,actor,frontier_decision_record(actor,tick,loc,ch['needs'],sha(actor_mind_payload(c,actor)),
            selected,scores,family=family,meal=meal[2] if meal else None,meal_seller=meal[0] if meal else None,surveys=survey,verification_journeys=verification_journeys))
    learn = CharacterOperations.learn
    reward_need = CharacterOperations.reward_need
    def collective_food_grants(self,c,cohort,location):
        """Native food grants shared by anonymous and identified participants."""
        if not schema_installed(c,'sched_collective_food_access'):return []
        return c.execute("""
            select p.id,p.holder_actor_id,p.quantity from sched_collective_food_access g
            join possessions p on p.id=g.item and p.holder_actor_id=g.owner
            join actors a on a.id=g.owner
            where g.cohort=? and a.current_location_id=? and a.status not in ('dead','deceased','historical')
            and p.status='held' and p.item_type='food' and p.quantity>=1
            order by p.id""",(cohort,location)).fetchall()

    def actor_collective_food_grants(self,c,actor):
        """Resolve the same native food permissions regardless of detail."""
        grants={}
        for cohort, in c.execute("select cohort_id from cohort_memberships where actor_id=? and membership_status='member' order by cohort_id",(actor,)):
            for item,owner,quantity in self.collective_food_grants(c,cohort,actor_location(c,actor)):
                grants.setdefault(item,cohort)
        return grants

    def collective_food_access_signal(self,c,cohort):
        """Match the native conservative grant signal, even for exhausted stock."""
        return schema_installed(c,'sched_collective_food_access') and row(c,
            'select 1 from sched_collective_food_access where cohort=? limit 1',(cohort,)) is not None

    def collective_food_candidates(self,c,cohort):
        """Discover explicitly authorized, colocated native food for a cohort."""
        view=group_view(c,cohort)
        portions=view['anonymous']
        if not portions:return []
        return [dict(item=item,owner=owner,portions=min(portions,int(quantity)))
            for item,owner,quantity in self.collective_food_grants(c,cohort,view['location_id'])]

    def authorize_collective_food(self,c,cohort,item,owner):
        """Register an explicit owner grant; caller must authorize the owner."""
        if not c.in_transaction:raise ValueError('Food grant requires a transaction')
        group_view(c,cohort)
        if not row(c,"select 1 from possessions where id=? and holder_actor_id=? and item_type='food' and status='held'",(item,owner)):
            raise ValueError('Owner does not hold this food')
        c.execute('insert or ignore into sched_collective_food_access(cohort,item,owner) values(?,?,?)',(cohort,item,owner))

    def revoke_collective_food(self,c,cohort,item,owner):
        if not c.in_transaction:raise ValueError('Food revocation requires a transaction')
        c.execute('delete from sched_collective_food_access where cohort=? and item=? and owner=?',(cohort,item,owner))

    def debit_food_possession(self,c,item,owner,portions):
        """Debit authorized native food atomically, with no partial consumption."""
        if type(portions) is not int or portions<=0:raise ValueError('Positive whole portions required')
        food=row(c,"""select name from possessions where id=? and holder_actor_id=?
            and status='held' and item_type='food' and quantity>=?""",(item,owner,portions))
        if food is None:return None
        changed=c.execute("""update possessions set quantity=quantity-?,
            status=case when quantity=? then 'consumed' else 'held' end
            where id=? and holder_actor_id=? and status='held' and item_type='food' and quantity>=?""",
            (portions,portions,item,owner,portions))
        if changed.rowcount!=1:raise ValueError('Native possession changed during consumption')
        return food[0]

    def settle_food_possession(self,c,item,owner,portions):
        """Settle the same native food transaction for one or many participants."""
        food=self.debit_food_possession(c,item,owner,portions) if portions else None
        if food is None:return {'status':'invalidated','reason':'food is no longer held or edible'}
        return {'status':'completed','possession':item,'food':food,'food_consumed':portions}

    def consume_inherited_food(self,c,action,actor,cohort,item,duration):
        """Finish a transferred meal against its original, still-valid grant."""
        member=row(c,"select 1 from cohort_memberships where cohort_id=? and actor_id=? and membership_status='member'",(cohort,actor))
        grants=self.collective_food_grants(c,cohort,actor_location(c,actor)) if member else []
        owner=next((owner for granted,owner,quantity in grants if granted==item),None)
        outcome=self.settle_food_possession(c,item,owner,1 if owner is not None else 0)
        if outcome['status']=='completed':
            self.reward_need(c,actor,'hunger',self.recovery['consume'][1],'eat',duration/2)
            outcome['learning']=self.learn(c,action,actor,'food:consumed')
        return outcome

    def consume_possession(self,c,action,actor,item,duration):
        """Eat one portion of held native food without inventing an enterprise."""
        outcome=self.settle_food_possession(c,item,actor,1)
        if outcome['status']=='completed':
            self.reward_need(c,actor,'hunger',self.recovery['consume'][1],'eat',duration/2)
            outcome['learning']=self.learn(c,action,actor,'food:consumed')
        return outcome

    def consume_owned_stock(self,c,action,actor,stock,duration):
        """Consume a whole portion from existing colocated native stock."""
        available=row(c,"""select s.enterprise_id,s.good_id,s.location_id from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id
            join market_goods g on g.id=s.good_id where s.id=? and e.owner_actor_id=? and s.location_id=?
            and g.category='food' and s.quantity>=1""",(stock,actor,actor_location(c,actor)))
        if not available:return {'status':'invalidated','reason':'owned food stock no longer available'}
        enterprise,good,location=available
        self.agriculture._stock_upsert(c,enterprise,location,good,-1,self.clock(c)//48)
        self.reward_need(c,actor,'hunger',self.recovery['consume'][1],'eat',duration/2)
        return {'status':'completed','stock':stock,'food_consumed':1,'learning':self.learn(c,action,actor,'food:consumed')}

    def meal(self,c,action,actor,decision,*,advance_clock=True):
        acc=self.accounts(c);me=acc[actor];loc=decision['location'];seller,view,plan=self.meal_view(c,actor,acc)
        assert plan==decision['meal'] and seller==decision['meal_seller']
        ledger=self.Ledger();A=self.Asset
        for a,v in acc.items():ledger.open_account(str(a),{A.COIN:v['cash'],A.FOOD:v['food']})
        market_key=None
        if seller is not None and seller['actor'] is None:
            market_key=f"market:{seller['enterprise']}"
            ledger.open_account(market_key,{A.COIN:seller['cash'],A.FOOD:seller['food']})
        seller_key=(str(seller['actor']) if seller and seller['actor'] is not None else market_key)
        ledger.seal();start_coin=ledger.total(A.COIN);start_food=ledger.total(A.FOOD);state=self.initial(view);before=copy.deepcopy(acc);line=[]
        for step in plan['steps']:
            if actor_location(c,actor)!=loc:raise ValueError('Actor moved; invalidate plan')
            state,error=self.expand(view,state,step,3)
            if not state:raise ValueError(error)
            kind=step['recipe'];tick=self.clock(c);day=tick//48;contract=None
            if kind=='purchase':
                assert seller and seller_key and seller['food']>=2
                if seller['actor'] is not None:
                    assert self.accounts(c)[seller['actor']]['food']>=2 and actor_location(c,seller['actor'])==loc
                other=seller
                sid=val(c,'select id from commercial_stock where enterprise_id=? and location_id=? and good_id=?',(other['enterprise'],loc,other['good']))
                assert val(c,'select quantity from commercial_stock where id=?',(sid,))>=2
                from .economy import offer_and_dispatch_trade,project_ledger_purchase
                project_ledger_purchase(ledger,A,str(actor),seller_key,2,4,tick=tick,reason=action)
                contract=offer_and_dispatch_trade(c,self.merchant,other['enterprise'],me['enterprise'],sid,2,2,
                    offer_metadata={'integration_action':action},contract_metadata={'integration_action':action},observer=actor)
            elif kind=='prepare':
                ledger.consume(str(actor),A.FOOD,1,tick=tick,reason=action)
                self.agriculture._stock_upsert(c,me['enterprise'],loc,me['good'],-1,day)
                self.reward_need(c,actor,'hunger',self.recovery['prepare'][1],'prepare')
            else:raise AssertionError(kind)
            ledger.check_conservation()
            current=self.accounts(c)
            # PopSim projected quantities and Questless ledger agree with native balances.
            assert current[actor]['food']==state['food'] and current[actor]['cash']==state['cash']
            ext=None
            if seller and seller['actor'] is not None:assert current[seller['actor']]['food']==state['shop_stock']
            if market_key:
                actual_food=val(c,'select quantity from commercial_stock where id=?',(seller['stock_id'],))
                actual_cash=val(c,'select cash from civilian_enterprises where id=?',(seller['enterprise'],))
                assert int(actual_food)==state['shop_stock']==ledger.balance(market_key,A.FOOD)
                assert int(actual_cash)==ledger.balance(market_key,A.COIN)
                assert abs((actual_food-int(actual_food))-(seller['native_food']-seller['food']))<1e-8
                assert abs((actual_cash-int(actual_cash))-(seller['native_cash']-seller['cash']))<1e-8
                ext=dict(enterprise=seller['enterprise'],food=actual_food,cash=actual_cash)
            econ=self.Economy()
            for a,v in current.items():
                assert v['food']==ledger.balance(str(a),A.FOOD) and v['cash']==ledger.balance(str(a),A.COIN)
                key=f'food:{a}';econ.holdings[key]=dict(id=key,owner=str(a),resource='food',quantity=v['food'],location=str(v['location']),carrier=None)
                assert self.available(econ,key)==v['food']
            line.append(dict(recipe=kind,tick=tick,balances=current,forecast_food=state['food'],forecast_cash=state['cash'],native_contract=contract,external_supplier=ext))
            if advance_clock:self.advance(c,1)
        assert ledger.total(A.COIN)==start_coin and ledger.total(A.FOOD)==start_food-1
        from .economy import write_action_economy_journal
        write_action_economy_journal(c,action,ledger)
        prediction=self.learn(c,action,actor,'meal:prepared')
        return dict(status='completed',chain=line,before=before,after=self.accounts(c),coin_conserved=True,food_consumed=1,learning=prediction)
    def family(self,c,action,actor,decision):
        kin=self.partners(c,actor)
        if not kin:return dict(status='invalidated',reason='kin no longer colocated')
        tick=self.clock(c);ch=actor_mind(c,actor);ch['name']=val(c,'select name from actors where id=?',(actor,))
        from .characters import resolve_family_activity
        with contextlib.redirect_stdout(io.StringIO()):
            outcome,n=resolve_family_activity(self.resolve_action,self.recent,ch,tick//48,tick)
        persist_actor_mind(c,actor,ch);self.advance(c,n,skip_actor=actor)
        return self.finish_family(c,action,actor,kin,n)

    def finish_family(self,c,action,actor,kin,n):
        loc=actor_location(c,actor);name=val(c,'select name from locations where id=?',(loc,))
        for target in kin:
            if actor_location(c,target)!=loc:continue
            mem={};self.note(mem,str(target),val(c,'select name from actors where id=?',(target,)),str(loc),name,'unknown','co-location',self.clock(c)//48,self.clock(c)//48)
            c.execute('insert into sched_perceptions values(?,?,?,?)',(actor,target,self.clock(c),dump(mem)))
        event=self.sim.log_event(c,self.sim.SimEvent(self.clock(c)//48,'family_duty','Family duty completed',dump({'actor':actor,'kin':kin,'duration_ticks':n}),source_actor_id=actor,location_id=loc,visibility='private'))
        return dict(status='completed',kin=kin,event=event,learning=self.learn(c,action,actor,'family:duty'),duration=n)
    def action_exists(self,c,action):
        return row(c,'select 1 from sched_actions where id=?',(action,)) is not None

    def action_receipt(self,c,action,actor=None,dc=12,*,choice=None):
        old=row(c,'select actor,decision,result from sched_actions where id=?',(action,))
        if old:
            if actor is not None and old[0]!=actor:raise ValueError('conflicting duplicate actor')
            if json.loads(old[1]).get('dc')!=dc:raise ValueError('conflicting duplicate DC')
            if json.loads(old[1]).get('requested_choice')!=choice:raise ValueError('conflicting duplicate choice')
            if old[2] is None:raise ValueError('Action is still in progress')
            return json.loads(old[2])
        return None

    def register_action(self,c,action,actor,dc,*,choice=None,defer_idle=False):
        actor=actor if actor is not None else val(c,'select next_actor from sched_config')
        if actor is None:actor=val(c,'select min(actor) from sched_roster')
        assert row(c,'select 1 from sched_roster where actor=?',(actor,))
        d=capability_decision(c,actor,self.decide(c,actor));d['dc']=dc;tick=self.clock(c);selected=d['selected']
        if choice is not None:
            if choice not in d['scores']:raise ValueError('Action is not currently eligible')
            if not supported_frontier_activity(choice):raise ValueError(f'No action handler for {choice}')
            # Explicit step selection is only syntactic sugar for a durable
            # one-tick request, subject to the same conflict rules as any actor.
            self.instruct(c,f'step:{action}',actor,choice,1)
            d['requested_choice']=choice
        if 'scores' in d:
            selected,request,urgent=self.select_activity(c,actor,tick,d)
            if urgent:d['interruption']='urgent feasible food action'
            elif request:
                id,selected,kind=request
                d['instruction']=id
            d['selected']=selected
        if not supported_frontier_activity(selected):raise ValueError(f'No action handler for {selected}')
        if defer_idle and selected=='idle' and not d.get('instruction'):return actor,d,tick,selected
        c.execute('insert into sched_actions values(?,?,?,?,null)',(action,actor,tick,dump(d)))
        return actor,d,tick,selected

    def complete_action(self,c,action,result):
        c.execute('update sched_actions set result=? where id=?',(dump(result),action))
        if activity_earns_receipt(result.get('outcome',{}).get('status')):
            c.execute("""update sched_instructions set consumed_action=? where kind='once'
                and consumed_action is null and consumed_decision is null
                and id=(select json_extract(decision,'$.instruction') from sched_actions where id=?)""",(action,action))

    def step(self,c,action,actor=None,dc=12,*,choice=None):
        if row(c,"select 1 from sched_biology where id='native/unknown'"):
            raise ValueError('Use instruct and advance for universal concurrent simulation; synchronous step is not a world frontier')
        receipt=self.action_receipt(c,action,actor,dc,choice=choice)
        if receipt is not None:return receipt
        if row(c,"select 1 from sched_activities where status='running'"):
            raise ValueError('Finish the active world frontier before executing an unconverted synchronous action')
        actor,d,tick,selected=self.register_action(c,action,actor,dc,choice=choice)
        length=6 if selected=='family' else 2 if selected=='meal' or (selected.startswith('verify:') or selected.startswith('survey:')) else 1
        # Plan/review boundary: don't execute an activity with old-day preconditions across midnight.
        if tick%48+length>=48 and selected!='sleep':
            self.advance(c,48-tick%48)
            out={'status':'replan_next_day','reason':'activity would cross day boundary'}
        elif selected.startswith('verify:'):
            self._scheduled_decision=d
            try:out=self.retry(c,'scheduler:'+action,selected,dc=dc)
            finally:self._scheduled_decision=None
            if out['status'] in ('confirmed','contradicted'):
                self.reward_need(c,actor,'training_drive',40,'train',1)
        elif selected.startswith('survey:'):
            plan=d['surveys'][selected]
            out=self.run(c,'scheduler:'+action,actor,plan['peer'],plan['site'],skill=100,dc=dc,target=plan['room'],defer=True)
            if out['status']=='objective_created':self.reward_need(c,actor,'training_drive',30,'train',1)
        elif selected.startswith('work:'):out=self.job_action(c,action,actor,d)
        elif selected.startswith('social:'):out=self.social_action(c,action,actor,d)
        elif selected.startswith('news:exchange:'):out=self.news_action(c,action,actor,d)
        elif selected=='market:bid':out=self.market_bid(c,action,actor,d)
        elif selected=='market:delivery':out=self.food_delivery(c,action,actor,d)
        elif selected=='aid:collect':out=self.aid_action(c,action,actor,d)
        elif selected=='meal':out=self.meal(c,action,actor,d)
        elif selected.startswith('eat-stock:'):
            self.advance(c,1);out=self.consume_owned_stock(c,action,actor,int(selected.split(':',1)[1]),1)
        elif selected=='family':out=self.family(c,action,actor,d)
        elif selected=='sleep':
            # Single authoritative time passage; sleeping actor uses native sleep recovery.
            self.advance(c,4,sleep_actor=actor);out=dict(status='completed',duration=4)
        elif selected=='travel:cancel':
            plan=val(c,"select id from travel_plans where subject_kind='actor' and subject_id=? and status in ('active','stalled') order by id limit 1",(actor,))
            self.api.ecology.cancel_travel(c,plan)
            self.advance(c,1);out=dict(status='cancelled',plan=plan,duration=1)
        elif selected=='idle':self.advance(c,1);out=dict(status='completed',duration=1)
        else:raise ValueError(f'No action handler for {selected}')
        next_actor=val(c,'select coalesce(min(actor),(select min(actor) from sched_roster)) from sched_roster where actor>?',(actor,))
        c.execute('update sched_config set next_actor=?',(next_actor,))
        result=dict(id=action,actor=actor,selected=selected,tick_before=tick,tick_after=self.clock(c),native_day=self.sim.current_day(c),outcome=out,needs=actor_mind(c,actor)['needs'])
        self.complete_action(c,action,result);self.check(c);return json.loads(dump(result))

# Ordered by increasing integration depth. Install/verification names are
# explicit because each layer has distinct integrity checks.
_SCHEDULER_LAYERS={
    'scheduler':('sched_config','python -m rpg_world.runtime','install','check',None),
    'work':('work_config','python -m rpg_world.economy','install_work','check','summary'),
    'story':('story_config','python -m rpg_world.story','install_story','verify_full','summary_story'),
    'supply':('supply_config','python -m rpg_world --layer supply','install_supply','verify_full','summary_supply'),
    'news':('news_config','python -m rpg_world --layer news','install_news','verify_full','summary_news'),
}


def _later_layer_command(c):
    """Return the highest installed layer above the base scheduler."""
    for layer,(table,command,*_) in reversed(_SCHEDULER_LAYERS.items()):
        if layer!='scheduler' and schema_installed(c,table):
            return command
    return None


def daily_meal_probe(scheduler, base, db, actor):
    """Five explicit day/meal trials on a disposable, installed scheduler checkpoint.

    Historical verification only: request a feasible meal instead of silently
    substituting whatever activity the autonomous scheduler prefers. Day and
    meal are separate transactions, matching the original two-process driver.
    """
    if not Path(base).is_file():raise FileNotFoundError(base)
    backup(base,db)
    with connect(db) as c:
        if not schema_installed(c,'sched_config'):
            raise ValueError('Daily meal probe requires an installed scheduler checkpoint')
        if _later_layer_command(c):
            raise ValueError('Daily meal probe requires a scheduler-only checkpoint')
        if not row(c,'select 1 from sched_roster where actor=?',(actor,)):
            raise ValueError('Actor is not in the scheduler roster')
        ids=[f'daily-meal-probe:{i}' for i in range(5)]
        if any(scheduler.action_exists(c,action) for action in ids):
            raise ValueError('Probe action IDs already exist in parent checkpoint')
        scheduler.check(c)
    decide=scheduler.decide
    def request_meal(c,a):
        d=decide(c,a)
        if 'meal' not in d['scores'] or not d['meal']:
            raise ValueError('No feasible meal candidate for probe actor')
        return dict(d,autonomous_selected=d['selected'],selected='meal')
    for i,action in enumerate(ids,1):
        with connect(db) as c:
            c.execute('begin immediate')
            before=scheduler.clock(c)
            # Historical day: sixteen hours awake, eight hours asleep.
            scheduler.advance(c,32)
            scheduler.advance(c,16,sleep_actor=actor)
            assert scheduler.clock(c)==before+48
            scheduler.check(c)
        with connect(db) as c:
            c.execute('begin immediate')
            with patch.object(scheduler,'decide',request_meal):
                out=scheduler.step(c,action,actor)
            if out['selected']!='meal' or out['outcome']['status']!='completed':
                raise ValueError(f"Probe meal did not complete: {out['outcome']['status']}")
            assert out['outcome']['food_consumed']==1 and out['outcome']['coin_conserved']
            scheduler.check(c)
            checkpoint=dict(cycle=i,tick=scheduler.clock(c),day=scheduler.sim.current_day(c))
        print('CHECKPOINT',dump(checkpoint),flush=True)

def scheduler_summary(scheduler,c):
    return {'digest':digest(c),'tick':scheduler.clock(c),'day':scheduler.sim.current_day(c),
            'accounts':scheduler.accounts(c),'actions':[json.loads(r[0]) for r in c.execute(
                'select result from sched_actions where result is not null order by tick_before,id')],
            'activities':[dict(r) for r in c.execute('select * from sched_activities order by started_tick,actor')]}


def scheduler_cli(argv, factories, *, default_layer):
    """Shared CLI for all five scheduler layers, retaining their verification policies.

    Each action is one caller-owned transaction; the CLI never bypasses a later
    installed layer or overwrites a checkpoint. Instantiate only the selected
    scheduler after argument and checkpoint checks.
    """
    p=argparse.ArgumentParser()
    p.add_argument('--sources',required=True);p.add_argument('--db',required=True)
    p.add_argument('--timeline',help='Explicit DoltLite branch for this invocation')
    p.add_argument('--checkpoint-actions',action='store_true',help='Save each completed action in DoltLite history')
    if len(factories)>1:
        p.add_argument('--layer',choices=tuple(factories),default=default_layer,
                       help=f'Canonical scheduler layer (default: {default_layer})')
    s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('install');i.add_argument('--base',required=True);i.add_argument('--work-bindings')
    r=s.add_parser('run');r.add_argument('--count',type=int,default=10);r.add_argument('--prefix',required=True)
    st=s.add_parser('step');st.add_argument('id');st.add_argument('--actor',type=int);st.add_argument('--choice');st.add_argument('--expected-tick',type=int);st.add_argument('--expected-state')
    if default_layer=='scheduler':
        st.add_argument('--dc',type=int,default=12)
        probe=s.add_parser('daily-meal-probe');probe.add_argument('--base',required=True);probe.add_argument('--actor',type=int,required=True)
    if default_layer in ('story','supply','news'):
        v=s.add_parser('view');v.add_argument('--actor',type=int,required=True)
    choices=s.add_parser('choices');choices.add_argument('--actor',type=int,required=True);choices.add_argument('--scene',action='store_true')
    ins=s.add_parser('instruct');ins.add_argument('id');target=ins.add_mutually_exclusive_group(required=True);target.add_argument('--actor',type=int);target.add_argument('--cohort',type=int);target.add_argument('--background',nargs=2,type=int,metavar=('PARTITION','UID'));target.add_argument('--group',nargs=2,type=int,metavar=('COHORT','ORDINAL'));ins.add_argument('--choice');ins.add_argument('--ticks',type=int);ins.add_argument('--location',type=int)
    ins.add_argument('--kind',choices=('once','prefer','avoid','stay','goal'),default='once');ins.add_argument('--priority',type=int,default=0);ins.add_argument('--delay',type=int,default=0);ins.add_argument('--window',nargs=2,type=int,metavar=('START','END'))
    cancel=s.add_parser('cancel-instruction');cancel.add_argument('id');ct=cancel.add_mutually_exclusive_group(required=True);ct.add_argument('--actor',type=int);ct.add_argument('--cohort',type=int)
    resume=s.add_parser('resume-autonomy');rt=resume.add_mutually_exclusive_group(required=True);rt.add_argument('--actor',type=int);rt.add_argument('--cohort',type=int)
    outcomes=s.add_parser('outcomes');outcomes.add_argument('--actor',type=int,required=True);outcomes.add_argument('--since',type=int,default=0)
    native=s.add_parser('native-choices');native.add_argument('--actor',type=int,required=True)
    nv=s.add_parser('native-view');nv.add_argument('--actor',type=int,required=True)
    account=s.add_parser('bind-account');account.add_argument('--actor',type=int,required=True);account.add_argument('--enterprise',type=int,required=True);account.add_argument('--food-good',type=int,required=True)
    bio=s.add_parser('define-biology');bio.add_argument('id');bio.add_argument('--configuration',required=True,help='JSON file with explicit biology parameters')
    group=s.add_parser('create-group');group.add_argument('name');group.add_argument('--location',type=int,required=True);group.add_argument('--model',required=True)
    group.add_argument('--population',type=int,required=True);group.add_argument('--cadence-ticks',type=int,required=True)
    group.add_argument('--birth-ppm',type=int,required=True);group.add_argument('--death-ppm',type=int,required=True)
    census=s.add_parser('group-view');census.add_argument('cohort',type=int)
    for command in ('population-census','allocate-background-census'):
        pc=s.add_parser(command);pc.add_argument('--assignment',nargs=2,type=int,action='append',metavar=('ACTOR','SOURCE'),default=[],help='Explicit native census attribution')
    co=s.add_parser('collective-outcomes');co.add_argument('cohort',type=int)
    member=s.add_parser('resolve-group-member');member.add_argument('cohort',type=int);member.add_argument('ordinal',type=int)
    dv=s.add_parser('detail-view');dv.add_argument('--actor',type=int,required=True)
    detail=s.add_parser('set-detail');detail.add_argument('policy',choices=('aggregate','detailed','auto'))
    dt=detail.add_mutually_exclusive_group(required=True);dt.add_argument('--actor',type=int)
    dt.add_argument('--background',nargs=2,type=int,metavar=('PARTITION','UID'));dt.add_argument('--group',nargs=2,type=int,metavar=('COHORT','ORDINAL'))
    s.add_parser('verify')
    s.add_parser('checkpoint')
    s.add_parser('history')
    adv=s.add_parser('advance');adv.add_argument('ticks',type=int)
    rb=s.add_parser('rollback');rb.add_argument('tick',type=int);rb.add_argument('--branch',required=True)
    fork=s.add_parser('fork');fork.add_argument('commit');fork.add_argument('--branch',required=True)
    a=p.parse_args(argv)
    if a.cmd=='step' and a.choice is not None and a.actor is None:p.error('--choice requires --actor')
    if a.cmd=='step' and a.expected_tick is not None and a.choice is None:p.error('--expected-tick requires --choice')
    if a.cmd=='step' and a.expected_state is not None and a.choice is None:p.error('--expected-state requires --choice')
    def open_campaign():
        c=connect(a.db)
        if a.timeline:
            try:
                c.execute("SELECT dolt_checkout(?)",(a.timeline,)).fetchone()
                from .state import exploration_time,restore_sequence_allocators
                restore_sequence_allocators(c)
                install_world_clock(c,exploration_time(c)[1])
            except BaseException:
                c.close()
                raise
        return c
    layer=getattr(a,'layer',default_layer)
    _,current_command,install_name,verify_name,summary_name=_SCHEDULER_LAYERS[layer]
    commands=[v[1] for v in _SCHEDULER_LAYERS.values()]
    if a.cmd not in ('install','daily-meal-probe','instruct','cancel-instruction','resume-autonomy','native-choices','native-view','choices','outcomes','set-detail','detail-view','population-census','allocate-background-census') and (Path(a.db).exists() if layer=='scheduler' else Path(a.db).is_file()):
        with contextlib.closing(open_campaign()) as c:
            later=_later_layer_command(c)
        if later and commands.index(later)>commands.index(current_command):
            message=('Use the news layer for this campaign; supply CLI is disabled.' if layer=='supply'
                     else f'Use {later} for this campaign; {layer} CLI is disabled.')
            p.error(message)
    if a.cmd in ('checkpoint','rollback','fork','history'):
        with contextlib.closing(open_campaign()) as c:
            result=({'checkpoints':[{'commit':r[0],'tick':int(r[1][11:])} for r in c.execute("SELECT commit_hash,message FROM dolt_log WHERE message LIKE 'world tick %'")]} if a.cmd=='history' else
                    {'commit':commit_world_tick(c)} if a.cmd=='checkpoint' else
                    {'tick':branch_world_tick(c,a.commit,a.branch),'branch':a.branch} if a.cmd=='fork' else
                    {'tick':rollback_world_tick(c,a.tick,a.branch),'branch':a.branch})
            print(dump(result))
        return
    if a.cmd in ('instruct','cancel-instruction','resume-autonomy'):
        w=InstructionOperations()
        with contextlib.closing(open_campaign()) as c, c:
            c.execute('begin immediate')
            if a.cmd=='instruct':
                terms=dict(kind=a.kind,priority=a.priority,delay=a.delay,location=a.location,window=a.window)
                if a.background is not None:
                    sys.path.insert(0,str(source(Path(a.sources),'Caerness-*')))
                    result=w.instruct_background(c,a.id,*a.background,a.choice,a.ticks,**terms)
                elif a.group is not None:
                    w=factories[layer](a.sources)
                    result=w.instruct_group(c,a.id,*a.group,a.choice,a.ticks,**terms)
                else:result=w.instruct(c,a.id,{'cohort':a.cohort} if a.cohort is not None else a.actor,a.choice,a.ticks,**terms)
            elif a.cmd=='resume-autonomy':result=w.resume_autonomy(c,{'cohort':a.cohort} if a.cohort is not None else a.actor)
            else:result=w.cancel_instruction(c,a.id,{'cohort':a.cohort} if a.cohort is not None else a.actor)
            if a.checkpoint_actions:result['checkpoint']=commit_world_tick(c)
        print(dump(result));return
    if a.cmd=='detail-view':
        with contextlib.closing(open_campaign()) as c:
            c.execute('pragma query_only=on')
            print(dump(actor_detail(c,a.actor)))
        return
    if a.cmd=='set-detail':
        with contextlib.closing(open_campaign()) as c,c:
            c.execute('begin immediate')
            w=InstructionOperations()
            if a.background is not None:
                sys.path.insert(0,str(source(Path(a.sources),'Caerness-*')))
                result=w.set_background_detail(c,*a.background,a.policy)
            elif a.group is not None:
                w=factories[layer](a.sources)
                result=w.set_group_detail(c,*a.group,a.policy)
            else:result=w.set_detail(c,a.actor,a.policy)
            if a.checkpoint_actions:result['checkpoint']=commit_world_tick(c)
        print(dump(result));return
    if a.cmd=='collective-outcomes':
        with contextlib.closing(open_campaign()) as c:
            c.execute('pragma query_only=on')
            print(dump(InstructionOperations().collective_outcomes(c,a.cohort)))
        return
    if a.cmd in ('population-census','allocate-background-census'):
        from .population import background_census_report,reserve_opening_background_identities
        assignments=dict(a.assignment)
        if len(assignments)!=len(a.assignment):p.error('Duplicate explicit census actor assignment')
        with contextlib.closing(open_campaign()) as c,c:
            if a.cmd=='population-census':
                c.execute('pragma query_only=on')
                result=background_census_report(c,assignments)
            else:
                c.execute('begin immediate')
                result=reserve_opening_background_identities(c,assignments=assignments)
                if a.checkpoint_actions:result['checkpoint']=commit_world_tick(c)
        print(dump(result));return
    if a.cmd=='group-view':
        with contextlib.closing(open_campaign()) as c:
            c.execute('pragma query_only=on')
            print(dump(group_view(c,a.cohort)))
        return
    if a.cmd in ('define-biology','create-group','resolve-group-member'):
        w=factories[layer](a.sources)
        with contextlib.closing(open_campaign()) as c,c:
            c.execute('begin immediate')
            if a.cmd=='define-biology':
                w.define_biology(c,a.id,**json.loads(Path(a.configuration).read_text()))
                w.refresh_roster(c)
                result={'model':a.id}
            elif a.cmd=='create-group':
                result={'cohort':create_group(c,a.name,a.location,a.model,a.population,
                    cadence_ticks=a.cadence_ticks,birth_ppm=a.birth_ppm,death_ppm=a.death_ppm)}
            else:result={'actor':resolve_group_member(w,c,a.cohort,a.ordinal)}
            if a.checkpoint_actions:result['checkpoint']=commit_world_tick(c)
        print(dump(result));return
    if a.cmd=='bind-account':
        w=factories[layer](a.sources)
        with contextlib.closing(open_campaign()) as c,c:
            c.execute('begin immediate')
            w.bind_account(c,a.actor,a.enterprise,a.food_good)
            if a.checkpoint_actions:commit_world_tick(c)
        print(dump({'actor':a.actor,'enterprise':a.enterprise,'food_good':a.food_good}));return
    if a.cmd=='outcomes':
        with contextlib.closing(open_campaign()) as c:
            c.execute('pragma query_only=on')
            c.execute('begin')
            state=digest(c)
            result=InstructionOperations().outcomes(c,a.actor,a.since)
            if digest(c)!=state:raise ValueError('Outcome discovery modified world state')
            print(dump(result))
        return
    if a.cmd in ('native-choices','native-view'):
        sys.path.insert(0,str(source(Path(a.sources),'Caerness-*')))
        w=InstructionOperations()
        with contextlib.closing(open_campaign()) as c:
            c.execute('begin immediate')
            state=digest(c)
            result=w.native_choices(c,a.actor) if a.cmd=='native-choices' else w.native_view(c,a.actor)
            if digest(c)!=state:raise ValueError('Native choice discovery modified world state')
            print(dump(result))
        return
    if a.cmd=='choices':
        with contextlib.closing(open_campaign()) as c:
            c.execute('begin immediate')
            state=digest(c)
            projected=row(c,'select 1 from sched_roster where actor=?',(a.actor,))
            native=None
            if schema_installed(c,'simulation_profiles'):
                sys.path.insert(0,str(source(Path(a.sources),'Caerness-*')))
                native=InstructionOperations().native_view(c,a.actor) if a.scene else InstructionOperations().native_choices(c,a.actor)
            if not projected:
                if native is None:p.error('No native review profile for character')
                result={'actor':a.actor,'tick':native['tick'],'state':state,'actions':native['actions']}
                if a.scene:result['scene']=native
            else:
                later=_later_layer_command(c)
                if later and commands.index(later)>commands.index(current_command):
                    p.error(f'Use {later} for this campaign; {layer} CLI is disabled.')
                w=factories[layer](a.sources)
                c.execute('PRAGMA query_only=ON')
                decision=capability_decision(c,a.actor,w.decide(c,a.actor))
                result={'actor':a.actor,'tick':decision['tick'],'state':state,
                    'actions':sorted(set(decision['scores'])|set(native['actions'] if native else ()))}
                if a.scene:
                    if layer in ('story','supply','news'):
                        result['scene']=w.scene(c,a.actor)
                        if native:result['scene']['native']=native
                    else:
                        result['scene']={'native':native,'needs':decision.get('needs',{}),
                            'location':decision.get('location')}
            if digest(c)!=state:raise ValueError('Action discovery modified world state')
            print(dump(result))
        return
    w=factories[layer](a.sources)
    if a.cmd=='advance':
        with contextlib.closing(open_campaign()) as c:
            print(dump({'commits':w.advance_checkpointed(c,a.ticks),'tick':w.clock(c)}))
        return
    if a.cmd=='daily-meal-probe':
        daily_meal_probe(w,a.base,a.db,a.actor)
        return
    def summary(c):
        return scheduler_summary(w,c) if layer=='scheduler' else getattr(w,summary_name)(c)
    if a.cmd=='install':
        backup(a.base,a.db)
        with contextlib.closing(open_campaign()) as c, c:
            if a.work_bindings:
                if layer!='work':p.error('--work-bindings is for the work layer')
                getattr(w,install_name)(c,bindings=json.loads(Path(a.work_bindings).read_text()))
            else:getattr(w,install_name)(c)
            result={'tick':w.clock(c),'parent':val(c,'select parent_checksum from sched_config')} if layer=='scheduler' else summary(c)
            print(dump(result))
    elif a.cmd=='verify':
        with contextlib.closing(open_campaign()) as c, c:
            getattr(w,verify_name)(c)
            print(dump(summary(c)))
    elif a.cmd=='view':
        with contextlib.closing(open_campaign()) as c:
            c.execute('pragma query_only=on')
            c.execute('begin')
            state=digest(c);result=w.scene(c,a.actor)
            if digest(c)!=state:raise ValueError('Scene discovery modified world state')
            print(dump(result))
    else:
        # Print only after the same step has completed; earlier run receipts
        # remain durable if a subsequent independent transaction fails.
        actions=[a.id] if a.cmd=='step' else (f'{a.prefix}:{i}' for i in range(a.count))
        for action in actions:
            with contextlib.closing(open_campaign()) as c:
                if a.checkpoint_actions:
                    c.execute('SELECT * FROM dolt_log LIMIT 1').fetchone()
                with c:
                    c.execute('begin immediate')
                    if a.cmd=='step' and a.expected_state is not None:
                        if not row(c,'select 1 from sched_actions where id=?',(action,)) and digest(c)!=a.expected_state:
                            raise ValueError('World state changed; refresh available actions')
                    if a.cmd=='step' and a.expected_tick is not None:
                        if not row(c,'select 1 from sched_actions where id=?',(action,)) and w.clock(c)!=a.expected_tick:
                            raise ValueError('World tick changed; refresh available actions')
                    result=(w.step(c,action,a.actor,a.dc,choice=a.choice) if a.cmd=='step' and layer=='scheduler'
                            else w.step(c,action,a.actor,choice=a.choice) if a.cmd=='step' else w.step(c,action))
                    if a.checkpoint_actions:
                        result=dict(result,checkpoint=commit_world_tick(c))
                print(dump(result),flush=a.cmd=='run' and layer!='scheduler')


def main(argv=None):
    return scheduler_cli(argv,{'scheduler':Scheduler},default_layer='scheduler')


def selected_plan_step(planner,view,initial,expand,*,expected_recipe,budget):
    """Project the first expected specialist step before any native mutation."""
    selected=planner.choose(view)['selected']
    steps=selected['steps'] if selected else []
    assert steps and steps[0]['recipe']==expected_recipe,steps
    state,error=expand(view,initial(view),steps[0],budget)
    assert state is not None,error
    return state

def perceived_state(view_type,actor,tick,person,values,goals,*,source,budget,commitment,confidence=1,recipes=None):
    """Construct a specialist planning view from caller-authorized perceptions."""
    observations={k:{'value':v,'tick':tick,'source':source,'confidence':confidence} for k,v in values.items()}
    return view_type(str(actor),tick,person['condition'],observations,goals,person['preferences'],
        person['competencies']['recipes'] if recipes is None else recipes,budget,person['routine'],commitment)


def selected_recipe_names(planner,view):
    selected=planner.choose(view)['selected']
    return [step['recipe'] for step in selected['steps']] if selected else []


if __name__=='__main__':main()
