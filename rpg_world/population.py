"""Resolution handoff for Caerness's existing population owners.

Aggregate age cohorts retain headcount authority. A sampled UID can resolve
to one actor without creating another person. Resolved slots are archival;
native actor life state alone determines subsequent survival.
"""
from dataclasses import dataclass
from unittest.mock import patch
from types import SimpleNamespace
import json
from .state import row, val, dump, schema_installed


def reconcile_partition(c, partition, day, *, advance_due=False):
    from engine import background_population as native
    record,state=native.load_partition(c,partition)
    links=c.execute("""select l.local_uid,l.actor_id,l.status,a.status,p.life_status
        from background_population_identity_links l
        left join actors a on a.id=l.actor_id
        left join actor_life_profiles p on p.actor_id=l.actor_id
        where l.partition_id=? and l.actor_id is not null order by l.local_uid""",(partition,)).fetchall()
    resolved=set()
    changed=False
    for uid,actor,status,actor_status,life_status in links:
        if actor_status is None:raise ValueError('Resolved population identity lost its native actor')
        if int(uid)-1 in resolved:raise ValueError('Duplicate background resolution')
        slot=int(uid)-1
        implicit=uid>state.uid.size
        if implicit:
            if not background_uid_reserved(c,partition,uid):
                raise ValueError('Resolved actor has an unallocated implicit identity')
        else:
            state.snapshot(uid)
            resolved.add(slot)
        deceased=actor_status in ('dead','deceased') or life_status=='deceased'
        expected='dead' if deceased else 'crystallized'
        if status!=expected:
            c.execute("""update background_population_identity_links set status=?,last_update_day=?
                where partition_id=? and local_uid=?""",(expected,day,partition,uid))
        c.execute("""update background_person_profiles set status=?,actor_id=?
            where partition_id=? and local_uid=? and (status<>? or actor_id is not ?)""",
            ('dead' if deceased else 'resolved',actor,partition,uid,'dead' if deceased else 'resolved',actor))
        # Never let the sampled mortality draw kill a promoted living actor.
        # Freeze sampled attributes at resolution; the native actor is authoritative.
        if implicit:
            if not deceased and not background_uid_alive(c,partition,uid):
                raise ValueError('Living native actor has a retired implicit identity')
            continue
        if deceased and state.alive[slot]:
            state.alive[slot]=False;changed=True
        elif not deceased and not state.alive[slot]:
            raise ValueError('Living native actor has a dead sampled identity')
    active=state.active_uids
    remaining=active[[int(slot) not in resolved for slot in active]] if active.size and resolved else active
    if remaining.size!=active.size:
        state.active_uids=remaining;changed=True
    if changed:
        native.save_partition(c,partition,state,last_step_day=record['last_step_day'],next_step_day=record['next_step_day'])
    if advance_due and record['status']=='active' and record['next_step_day']<=day:
        if record['next_step_day']!=day:raise ValueError('Overdue native identity partition; cannot silently skip life-course history')
        native.step_partition_month(c,partition,day=day)
        # Dead unmaterialized people must not be selected through a different
        # native provider's profession/location fallback or latent review.
        dead=c.execute("""select local_uid,latent_entity_id from background_population_identity_links
            where partition_id=? and actor_id is null and status='dead' order by local_uid""",(partition,)).fetchall()
        for uid,latent in dead:
            c.execute("""update background_person_profiles set status='dead' where partition_id=? and local_uid=? and status='background'""",(partition,uid))
            if latent is not None:
                c.execute("update latent_entities set status='retired',updated_day=? where id=? and status in ('latent','partially_crystallized')",(day,latent))


def reconcile_population(c,day,*,initial=False):
    """Run due native identity work after the native day, in partition-ID order."""
    if not schema_installed(c,'background_population_partitions'):return
    if initial:
        partitions=c.execute('select id from background_population_partitions order by id').fetchall()
    else:
        partitions=c.execute("""select p.id from background_population_partitions p where
            (p.status='active' and p.next_step_day<=?) or exists(
                select 1 from background_population_identity_links l join actors a on a.id=l.actor_id
                left join actor_life_profiles life on life.actor_id=a.id
                where l.partition_id=p.id and (l.last_update_day=? or
                    (l.status<>'dead' and (a.status in ('dead','deceased') or life.life_status='deceased'))))
            order by p.id""",(day,day)).fetchall()
    for partition, in partitions:reconcile_partition(c,partition,day,advance_due=not initial)


def native_singleton_latent_origin(c,actor=None):
    """Recognise native standalone latent lineage, individually or in one inventory."""
    matches={}
    if all(schema_installed(c,t) for t in ('latent_entities','actor_life_profiles')):
        background_exclusion=""" and not exists(select 1 from background_population_identity_links l
            where l.latent_entity_id=e.id)""" if schema_installed(c,'background_population_identity_links') else ''
        for owner,latent in c.execute("""select e.crystallized_entity_id,e.id
            from latent_entities e join actor_life_profiles p on p.actor_id=e.crystallized_entity_id
            where e.crystallized_entity_kind='actor'
            and e.latent_kind='person' and e.count_estimate=1 and e.status='crystallized'
            and json_extract(p.metadata_json,'$.latent_entity_id')=e.id
            and json_extract(p.metadata_json,'$.generated_from_existing_population')=1"""
            +background_exclusion+(' and e.crystallized_entity_id=?' if actor is not None else '')
            +' order by e.crystallized_entity_id,e.id',() if actor is None else (actor,)):
            if owner in matches:raise ValueError('Actor has multiple singleton latent origins')
            matches[owner]=latent
    return matches if actor is None else matches.get(actor)


def reconcile_native_identities(c):
    """Register permanent native origins and consume their life events atomically."""
    if not schema_installed(c,'sched_native_identities'):return
    background=schema_installed(c,'background_population_identity_links')
    background_join='left join background_population_identity_links b on b.actor_id=a.id' if background else ''
    background_fields='b.partition_id,b.local_uid' if background else 'null,null'
    pending=c.execute(f"""select a.id,{background_fields},g.cohort,g.uid
        from actors a {background_join} left join sched_group_identities g on g.actor=a.id
        where a.actor_type='character'
        and not exists(select 1 from sched_native_identities i where i.actor=a.id)
        order by a.id""").fetchall()
    receipts=schema_installed(c,'sched_native_life_cursor') and schema_installed(c,'life_events')
    high=_native_event_highwater(c,'life_events') if receipts else 0
    cursor=row(c,'select last_event from sched_native_life_cursor where id=1') if receipts else None
    if cursor is not None and high<cursor[0]:raise ValueError('Native life event history regressed')
    if not pending and (not receipts or cursor is not None and high==cursor[0]):return
    # Keep the caller's transaction open even when registration is its first write.
    if not c.in_transaction:c.execute('begin')
    c.execute('savepoint native_identity_reconciliation')
    try:
        seen=set()
        latent_origins=native_singleton_latent_origin(c) if pending else {}
        for actor,partition,uid,cohort,member in pending:
            if actor in seen or (partition is not None and cohort is not None):raise ValueError('Actor has multiple permanent origins')
            seen.add(actor)
            origin,partition,uid=('background',partition,uid) if partition is not None else (('cohort',cohort,member) if cohort is not None else ('native',0,actor))
            latent=latent_origins.get(actor)
            if latent is not None:
                if origin!='native':raise ValueError('Actor has multiple permanent origins')
                origin,partition,uid='latent',0,latent
            c.execute('insert into sched_native_identities values(?,?,?,?)',(actor,origin,partition,uid))
        if receipts:
            if cursor is None:
                # Opening history is already accounted for by the native census.
                c.execute('insert into sched_native_life_cursor values(1,?)',(high,))
            elif high>cursor[0]:_consume_native_life_receipts(c,cursor[0],high)
    except BaseException:
        c.execute('rollback to native_identity_reconciliation')
        c.execute('release native_identity_reconciliation')
        raise
    c.execute('release native_identity_reconciliation')


def _source_geography(c):
    sources={}
    for sid,location in c.execute('select id,location_id from background_population_sources order by id'):
        if location is not None:sources.setdefault(location,[]).append(sid)
    return sources,dict(c.execute('select id,parent_location_id from locations order by id'))


def _source_at_location(location,sources,parents):
    seen=set()
    while location is not None and location not in seen:
        seen.add(location)
        matches=sources.get(location,())
        if matches:return matches[0] if len(matches)==1 else None
        location=parents.get(location)
    return None


def _native_event_highwater(c,table):
    # Fixed internal native table names; no caller-supplied SQL.
    if table not in ('life_events','background_population_movements'):
        raise ValueError('Unknown native demographic ledger')
    return val(c,f'select coalesce(max(id),0) from {table}') if schema_installed(c,table) else 0


def _consume_native_life_receipts(c,after,high):
    sources,parents=_source_geography(c) if schema_installed(c,'background_population_sources') else ({},{})
    if row(c,"""select e.id from life_events e join actors a on a.id=e.actor_id
        left join sched_native_identities i on i.actor=a.id
        where e.id>? and e.id<=? and e.event_kind in ('birth','death')
        and a.actor_type='character' and i.actor is null limit 1""",(after,high)):
        raise ValueError('Native life event missing permanent identity')
    for event,day,kind,actor,location,origin,partition,birth,status,life_status in c.execute("""select e.id,e.day,e.event_kind,e.actor_id,e.location_id,
        i.origin,i.partition_id,l.birth_day,a.status,l.life_status
        from life_events e join sched_native_identities i on i.actor=e.actor_id
        join actors a on a.id=e.actor_id left join actor_life_profiles l on l.actor_id=a.id
        where e.id>? and e.id<=? and e.event_kind in ('birth','death') order by e.id""",(after,high)).fetchall():
        prior=row(c,"""select e.day,r.anchor_location from sched_native_life_receipts r
            join life_events e on e.id=r.event where r.actor=? and r.kind=?""",(actor,kind))
        if prior is not None:
            if kind=='birth' and tuple(prior)!=(day,location):raise ValueError('Conflicting duplicate native birth event')
            continue
        if kind=='birth' and birth!=day:raise ValueError('Native birth event contradicts permanent birth date')
        if kind=='death' and status not in ('dead','deceased','historical') and life_status!='deceased':
            raise ValueError('Native death event contradicts living actor')
        source=None
        if origin=='background':
            source=val(c,'select source_id from background_population_partitions where id=?',(partition,))
        elif origin=='native':
            if kind=='birth':
                source=_source_at_location(location,sources,parents)
            else:
                attribution=row(c,"""select source from sched_named_opening_sources where actor=?
                    union all select source from sched_native_life_receipts where actor=? and kind='birth'
                    limit 1""",(actor,actor))
                if attribution is not None:source=attribution[0]
        c.execute('insert into sched_native_life_receipts values(?,?,?,?,?)',(event,actor,kind,source,location))
    c.execute('update sched_native_life_cursor set last_event=? where id=1',(high,))


def reserve_background_uids(c,partition,count,*,origin='opening'):
    """Reserve an append-only interval without materialising profiles or arrays.

    Reservation is not demographic creation; callers must reconcile the native
    population denominator and existing tracked people before allocating.
    """
    if not c.in_transaction or type(count) is not int or count<1 or origin not in ('opening','birth'):
        raise ValueError('UID reservation requires a transaction, positive count and valid origin')
    sample=val(c,'select sample_size from background_population_partitions where id=?',(partition,))
    if sample is None:raise ValueError('Unknown native identity partition')
    high=val(c,'select coalesce(max(last_uid),0) from sched_background_uid_ranges where partition_id=?',(partition,))
    first=max(sample,high)+1
    last=first+count-1
    day=val(c,'select current_day from world_state where id=1')
    c.execute('insert into sched_background_uid_ranges values(?,?,?,?,?)',(partition,first,last,day,origin))
    return first,last


def _named_opening_sources(c,assignments):
    """Attribute existing native residents without treating travel as migration."""
    sources,parents=_source_geography(c)
    source_ids={sid for sid, in c.execute('select id from background_population_sources')}
    if not isinstance(assignments,dict) or any(type(a) is not int or type(s) is not int or s not in source_ids
            for a,s in assignments.items()):
        raise ValueError('Explicit census assignment requires a native actor and population source')
    existing={a:(s,l,b) for a,s,l,b in c.execute('select actor,source,anchor_location,basis from sched_named_opening_sources')}
    allocated=bool(row(c,'select 1 from sched_background_census'))
    births={a:(s,l,'birth_event') for a,s,l in c.execute("""select actor,source,anchor_location
        from sched_native_life_receipts where kind='birth' and source is not null order by actor""")}
    if allocated and assignments:raise ValueError('Opening census attribution is immutable')
    joins=''
    residence='a.home_location_id'
    if schema_installed(c,'actor_life_profiles') and schema_installed(c,'households'):
        joins='left join actor_life_profiles l on l.actor_id=a.id left join households h on h.id=l.current_household_id'
        residence='coalesce(h.location_id,a.home_location_id)'
    candidates=c.execute(f"""select a.id,{residence},a.current_location_id from actors a
        join sched_native_identities i on i.actor=a.id {joins}
        where i.origin='native' and a.status not in ('dead','deceased','historical') order by a.id""").fetchall()
    if set(assignments)-{a for a,_,_ in candidates}:raise ValueError('Census assignment targets a nonresident identity')
    attributed=[];unresolved=[]
    for actor,home,current in candidates:
        if actor in existing:
            sid,anchor,basis=existing[actor]
        elif allocated:
            if actor not in births:
                unresolved.append(actor);continue
            sid,anchor,basis=births[actor]
        elif actor in assignments:
            sid,anchor,basis=assignments[actor],home if home is not None else current,'explicit'
        else:
            anchor=home if home is not None else current
            sid=_source_at_location(anchor,sources,parents)
            if sid is None:
                unresolved.append(actor);continue
            basis='residence' if home is not None else 'current_location'
        attributed.append(dict(actor=actor,source=sid,anchor_location=anchor,basis=basis))
    return attributed,unresolved


def _native_applied_excess_by_source(c):
    if not schema_installed(c,'excess_mortality_ledger'):return {}
    return dict(c.execute("""select population_source_id,sum(applied_population_deaths)
        from excess_mortality_ledger where status='applied' group by population_source_id"""))


def latent_population_attribution(c):
    """Read-only geographic candidates and native lineage, not census ownership."""
    if not schema_installed(c,'latent_entities'):
        return []
    sources,parents=_source_geography(c)
    result=[]
    for latent,location,cohort,count,status,actor in c.execute("""select id,location_id,
        cohort_id,count_estimate,status,crystallized_entity_id from latent_entities
        where latent_kind='person' and status in ('latent','partially_crystallized')
        order by id"""):
        links=tuple(tuple(r) for r in c.execute("""select partition_id,local_uid,status,actor_id
            from background_population_identity_links where latent_entity_id=?
            order by partition_id,local_uid""",(latent,)))
        source=_source_at_location(location,sources,parents)
        execution_cohort=(cohort is not None and schema_installed(c,'sched_population_groups')
            and c.execute('select 1 from sched_population_groups where cohort=?',(cohort,)).fetchone() is not None)
        if links and execution_cohort:
            classification='multiple_lineages'
        elif links:
            classification='background_linked'
        elif execution_cohort:
            classification='cohort_linked'
        elif status!='latent' or actor is not None:
            classification='partial_lineage_unresolved'
        elif source is None:
            classification='geography_unresolved'
        else:
            classification='geographic_candidate'
        result.append(dict(latent=latent,location=location,cohort=cohort,count=count,
            status=status,crystallized_entity=actor,source_candidate=source,
            background_links=links,execution_cohort=execution_cohort,classification=classification))
    return result


def background_census_report(c,assignments=None):
    """Read-only census projection, retaining the native fractional denominators.

    Apportion indivisible identities by largest remainder, preserving the
    integer world population that Caerness reports. Never mutate native totals.
    """
    from math import floor
    entries=background_identity_coverage(c)
    if not entries:
        return dict(state='unavailable',world_population=0,sources=[],attributed=[],unattributed=[],unregistered=[])
    if not schema_installed(c,'sched_background_census'):
        raise ValueError('Current scheduling schema required for census')
    allocated=row(c,'select opening_day,world_population,life_event_highwater,movement_highwater from sched_background_census where id=1')
    attributed,unresolved=_named_opening_sources(c,{} if assignments is None else assignments)
    unregistered=[a for a, in c.execute("""select a.id from actors a
        left join sched_native_identities i on i.actor=a.id
        where a.actor_type='character' and a.status not in ('dead','deceased','historical')
        and i.actor is null order by a.id""")]
    named={}
    for entry in attributed:named[entry['source']]=named.get(entry['source'],0)+1
    world=int(val(c,'select sum(population_estimate) from background_population_sources'))
    if any(e['population']<0 for e in entries):raise ValueError('Negative native source population')
    floors={e['source_id']:floor(e['population']) for e in entries}
    fractions=sorted(entries,key=lambda e:(-(e['population']-floors[e['source_id']]),e['source_id']))
    remainder=world-sum(floors.values())
    if not 0<=remainder<=sum(e['population']>floors[e['source_id']] for e in entries):
        raise ValueError('Native world denominator cannot be projected to integral identities')
    for e in fractions[:remainder]:floors[e['source_id']]+=1
    cursor=row(c,'select last_event from sched_native_life_cursor where id=1')
    pending=val(c,"""select count(*) from life_events where id>? and event_kind in ('birth','death')""",
        (cursor[0],)) if cursor and schema_installed(c,'life_events') else 0
    cutoff=allocated[2] if allocated else 0
    life_counts={(s,k,o):n for s,k,o,n in c.execute("""select r.source,r.kind,i.origin,count(*)
        from sched_native_life_receipts r join sched_native_identities i on i.actor=r.actor
        where r.event>? group by r.source,r.kind,i.origin""",(cutoff,))}
    unresolved_events=[dict(r) for r in c.execute("""select r.event,r.actor,r.kind,r.anchor_location
        from sched_native_life_receipts r join sched_native_identities i on i.actor=r.actor
        where r.event>? and r.source is null and i.origin<>'cohort' order by r.event""",(cutoff,))]
    opening={s:(pop,retired,excess) for s,pop,retired,excess in c.execute("""select source,identity_population,
        retired_sample_slots,applied_excess_deaths from sched_census_source_opening""")}
    annual={};moved={};excess=_native_applied_excess_by_source(c)
    unresolved_excess=val(c,"select count(*) from excess_mortality_ledger where status='unresolved'") if schema_installed(c,'excess_mortality_ledger') else 0
    if allocated:
        if schema_installed(c,'background_population_yearly_balances'):
            annual={s:(b,d) for s,b,d in c.execute("""select source_id,sum(births),sum(deaths)
                from background_population_yearly_balances where period_day>? group by source_id""",(allocated[0],))}
        if schema_installed(c,'background_population_movements'):
            for src,dst,amount in c.execute("""select from_source_id,to_source_id,population
                from background_population_movements where id>? order by id""",(allocated[3],)):
                moved[src]=moved.get(src,0)-amount;moved[dst]=moved.get(dst,0)+amount
    result=[]
    for entry in entries:
        source=entry['source_id'];partition=entry['partition_id']
        reserved=val(c,'select coalesce(sum(last_uid-first_uid+1),0) from sched_background_uid_ranges where partition_id=?',(partition,))
        retired=val(c,'select coalesce(sum(last_uid-first_uid+1),0) from sched_background_retired_ranges where partition_id=?',(partition,))
        retired+=val(c,"""select count(*) from background_population_identity_links l
            where l.partition_id=? and l.status in ('dead','retired')
            and exists(select 1 from sched_background_uid_ranges u where u.partition_id=l.partition_id
                and l.local_uid between u.first_uid and u.last_uid)
            and not exists(select 1 from sched_background_retired_ranges d where d.partition_id=l.partition_id
                and l.local_uid between d.first_uid and d.last_uid)""",(partition,))
        count=floors[source];residents=named.get(source,0)
        residual=count-entry['allocated_slots']+entry['retired_slots']-reserved+retired-residents
        initial=opening.get(source)
        implicit_births=val(c,"""select coalesce(sum(last_uid-first_uid+1),0) from sched_background_uid_ranges
            where partition_id=? and origin='birth'""",(partition,))
        expected_births,expected_deaths=annual.get(source,(0,0))
        result.append({**entry,'identity_population':count,'reserved_slots':reserved,'retired_implicit_slots':retired,
            'unlinked_local_actors':residents,'represented_living':count-residual,'provisional_residual':residual,
            'opening_identity_population':initial[0] if initial else None,
            'named_birth_events':life_counts.get((source,'birth','native'),0),
            'named_death_events':life_counts.get((source,'death','native'),0),
            'materialised_background_death_events':life_counts.get((source,'death','background'),0),
            'sampled_deaths_since_opening':entry['retired_slots']-initial[1] if initial else None,
            'allocated_implicit_births':implicit_births,
            'native_expected_annual_births':expected_births,'native_expected_annual_deaths':expected_deaths,
            'native_aggregate_movement_net':moved.get(source,0),
            'native_applied_excess_deaths':excess.get(source,0)-initial[2] if initial else None})
    return dict(state='opening_allocated' if allocated else 'unallocated',world_population=world,
        opening_day=allocated[0] if allocated else None,opening_world_population=allocated[1] if allocated else None,
        sources=result,attributed=attributed,unattributed=unresolved,unregistered=unregistered,
        unattributed_life_events=unresolved_events,unprocessed_life_events=pending,unresolved_excess_mortality_claims=unresolved_excess)


def plan_background_identity_coverage(c):
    return background_census_report(c)['sources']


def verify_background_identity_coverage(c):
    """Fail closed for unresolved resident attribution or source count drift."""
    report=background_census_report(c)
    if report['state']!='opening_allocated':raise ValueError('Opening population census is not allocated')
    if report['unregistered']:raise ValueError(f"Native characters lack permanent identity registration: {report['unregistered']}")
    if report['unattributed']:raise ValueError(f"Native characters lack opening source attribution: {report['unattributed']}")
    if report['unprocessed_life_events']:raise ValueError('Native life events await identity reconciliation')
    if report['unattributed_life_events']:raise ValueError('Native life events lack population source attribution')
    for entry in report['sources']:
        if entry['partition_id'] is None or entry['provisional_residual']!=0:
            raise ValueError(f"Population source {entry['source_id']} has inconsistent permanent identity coverage: {entry['provisional_residual']}")
    return report['sources']


def reserve_opening_background_identities(c,*,assignments=None):
    """Allocate an audited opening census once, without creating people.

    Optional assignments are explicit authoritative scenario data for named
    residents with no unique native geographic attribution.
    """
    if not c.in_transaction:raise ValueError('Opening reservation requires a transaction')
    c.execute('savepoint opening_census')
    try:
        reconcile_native_identities(c)
        report=background_census_report(c,assignments)
        if report['state']!='unallocated':raise ValueError('Opening census requires an unallocated native world')
        if report['unattributed']:raise ValueError(f"Native characters have no unique population source: {report['unattributed']}")
        plan=report['sources']
        if any(p['partition_id'] is None or p['provisional_residual']<0 for p in plan):
            raise ValueError('Native source identity denominator is unresolved')
        if any(p['reserved_slots'] for p in plan):
            raise ValueError('Opening allocation requires unreserved implicit identities')
        for a in report['attributed']:
            c.execute('insert into sched_named_opening_sources values(?,?,?,?)',
                (a['actor'],a['source'],a['anchor_location'],a['basis']))
        c.execute('insert into sched_background_census values(1,?,?,?,?)',
            (val(c,'select current_day from world_state where id=1'),report['world_population'],
             _native_event_highwater(c,'life_events'),_native_event_highwater(c,'background_population_movements')))
        excess=_native_applied_excess_by_source(c)
        for p in plan:
            c.execute('insert into sched_census_source_opening values(?,?,?,?)',
                (p['source_id'],p['identity_population'],p['retired_slots'],excess.get(p['source_id'],0)))
            if p['provisional_residual']:
                reserve_background_uids(c,p['partition_id'],p['provisional_residual'])
        verify_background_identity_coverage(c)
        result=background_census_report(c)
    except BaseException:
        c.execute('rollback to opening_census')
        c.execute('release opening_census')
        raise
    c.execute('release opening_census')
    return result


def retire_background_uid_range(c,partition,first,last):
    """Retire a contiguous implicit identity interval without recycling UIDs."""
    if not c.in_transaction or type(first) is not int or type(last) is not int or not 0<first<=last:
        raise ValueError('Invalid identity retirement')
    if not row(c,"""select 1 from sched_background_uid_ranges
        where partition_id=? and first_uid<=? and last_uid>=?""",(partition,first,last)):
        raise ValueError('Retirement must be inside an allocated implicit range')
    if row(c,"""select 1 from sched_background_retired_ranges
        where partition_id=? and first_uid<=? and last_uid>=?""",(partition,last,first)):
        raise ValueError('Identity already retired')
    if row(c,"""select 1 from background_population_identity_links
        where partition_id=? and local_uid between ? and ? and status<>'dead'""",(partition,first,last)):
        raise ValueError('Materialised identities require native death reconciliation')
    c.execute('insert into sched_background_retired_ranges values(?,?,?)',(partition,first,last))


def apply_background_identity_demography(c,partition,births,deaths):
    """Apply explicit anonymous demographic counts, never inferred net growth.

    Native demographic callers must exclude sampled and materialised deaths.
    Lowest available implicit UIDs are retired in deterministic order.
    """
    if not c.in_transaction or any(type(n) is not int or n<0 for n in (births,deaths)):
        raise ValueError('Invalid background demographic counts')
    ranges=c.execute('select first_uid,last_uid from sched_background_uid_ranges where partition_id=? order by first_uid',(partition,)).fetchall()
    excluded=c.execute("""select first_uid,last_uid from sched_background_retired_ranges where partition_id=?
        union all select local_uid,local_uid from background_population_identity_links where partition_id=?
        order by 1,2""",(partition,partition)).fetchall()
    remaining=deaths
    victims=[]
    for first,last in ranges:
        cursor=first
        for lo,hi in excluded:
            if hi<cursor:continue
            if lo>last:break
            take=min(remaining,max(0,lo-cursor))
            if take:victims.append((cursor,cursor+take-1));remaining-=take
            cursor=max(cursor,hi+1)
            if not remaining:break
        if remaining and cursor<=last:
            take=min(remaining,last-cursor+1)
            victims.append((cursor,cursor+take-1));remaining-=take
        if not remaining:break
    if remaining:raise ValueError('Anonymous deaths exceed living implicit identities')
    for first,last in victims:retire_background_uid_range(c,partition,first,last)
    if births:reserve_background_uids(c,partition,births,origin='birth')


def native_singleton_latent_participants(c,*,uid=None):
    """Inventory unlinked singleton latent people without materialising them.

    Population overlap with background reservoirs is not yet reconciled.
    """
    if not schema_installed(c,'latent_entities'):return []
    if not schema_installed(c,'background_population_identity_links'):
        raise ValueError('Cannot establish unlinked latent identity ownership')
    return [('latent',0,((latent,latent),),latent)
        for latent, in c.execute("""select e.id from latent_entities e
            where e.latent_kind='person' and e.count_estimate=1 and e.status='latent'
            and e.crystallized_entity_id is null
            and not exists(select 1 from background_population_identity_links l
                where l.latent_entity_id=e.id)"""+(' and e.id=?' if uid is not None else '')+
            ' order by e.id',() if uid is None else (uid,))]


def latent_background_participants(c):
    """Read native latent ownership as (origin, partition, intervals, latent_id).

    This is an ownership inventory, not a claim that latent decisions execute.
    Keep latent handles separate from actor handles until dispatch is explicit.
    """
    if not schema_installed(c,'background_population_identity_links'):return []
    return [('background',partition,((uid,uid),),latent)
        for partition,uid,latent in c.execute("""select l.partition_id,l.local_uid,e.id
            from background_population_identity_links l join latent_entities e on e.id=l.latent_entity_id
            where l.status='latent' and l.actor_id is null and e.latent_kind='person'
            and e.status in ('latent','partially_crystallized')
            order by l.partition_id,l.local_uid""")]


def unresolved_background_participants(c):
    """Read unlinked background identity sets without allocating native actors.

    Sampled and implicit UIDs share the same permanent partition namespace.
    Linked latent identities are not yet execution participants in this view.
    """
    if not schema_installed(c,'background_population_partitions'):return []
    participants=[]
    for partition, in c.execute("""select id from background_population_partitions
        where status='active' order by id"""):
        sampled=unresolved_sampled_identity_intervals(c,partition)
        implicit=unresolved_implicit_identity_intervals(c,partition) if schema_installed(c,'sched_background_uid_ranges') else []
        intervals=merge_identity_intervals(sampled+implicit)
        if intervals:participants.append(('background',partition,tuple(intervals),None))
    return participants


def unresolved_sampled_identity_intervals(c,partition):
    """Read living unlinked sampled identities from Caerness's native state."""
    from engine import background_population as native
    import numpy as np
    record,state=native.load_partition(c,partition)
    if record['status']!='active':return []
    # active_uids contains zero-based slots, not permanent identity values.
    slots=state.active_uids
    uids=state.uid[slots[state.alive[slots]]]
    linked=np.asarray([uid for uid, in c.execute(
        'select local_uid from background_population_identity_links where partition_id=?',
        (partition,))],dtype=state.uid.dtype)
    uids=np.sort(uids[~np.isin(uids,linked)])
    if not uids.size:return []
    if np.any(uids[1:]<=uids[:-1]):raise ValueError('Duplicate sampled identity')
    breaks=np.flatnonzero(uids[1:]-uids[:-1]!=1)
    starts=np.concatenate((uids[:1],uids[breaks+1]))
    ends=np.concatenate((uids[breaks],uids[-1:]))
    return [(int(first),int(last)) for first,last in zip(starts,ends)]


def unresolved_implicit_identity_intervals(c,partition):
    """Read reserved implicit UIDs not retired or linked to native records.

    Sampled native slots are deliberately excluded: their lifecycle is owned
    by Caerness's sampled population state, not the implicit range ledger.
    No UID enumeration, profile creation or demographic mutation is required.
    """
    ranges=c.execute("""select first_uid,last_uid from sched_background_uid_ranges
        where partition_id=? order by first_uid""",(partition,)).fetchall()
    excluded=c.execute("""select first_uid,last_uid from sched_background_retired_ranges where partition_id=?
        union all select local_uid,local_uid from background_population_identity_links where partition_id=?
        order by 1,2""",(partition,partition)).fetchall()
    result=[]
    index=0
    for first,last in ranges:
        cursor=first
        while index<len(excluded) and excluded[index][1]<cursor:
            index+=1
        j=index
        while j<len(excluded) and excluded[j][0]<=last:
            lo,hi=excluded[j]
            if lo>cursor:result.append((cursor,min(last,lo-1)))
            cursor=max(cursor,hi+1)
            if cursor>last:break
            j+=1
        if cursor<=last:result.append((cursor,last))
        index=j
    return merge_identity_intervals(result)


def background_uid_alive(c,partition,uid):
    return background_uid_reserved(c,partition,uid) and not row(c,
        'select 1 from sched_background_retired_ranges where partition_id=? and first_uid<=? and last_uid>=?',
        (partition,uid,uid)) and not row(c,
        "select 1 from background_population_identity_links where partition_id=? and local_uid=? and status in ('dead','retired')",
        (partition,uid))


def background_uid_reserved(c,partition,uid):
    """Distinguish allocated implicit UIDs from unallocated integers."""
    return bool(row(c,'select 1 from sched_background_uid_ranges where partition_id=? and first_uid<=? and last_uid>=?',(partition,uid,uid)))


def background_identity_coverage(c):
    """Report native reservoir coverage without double-counting resolved actors.

    Native source estimates include tracked people. Reservoir slots are not
    additional people, and the uncovered count is not a birth request.
    """
    if not schema_installed(c,'background_population_sources'):return []
    return [dict(r) for r in c.execute("""select s.id as source_id,
        s.population_estimate as population,
        p.id as partition_id,coalesce(p.sample_size,0) as allocated_slots,
        coalesce((select count(*) from background_population_identity_links l
            where l.partition_id=p.id and l.status in ('dead','retired') and l.local_uid<=p.sample_size),0) as retired_slots,
        coalesce((select count(*) from background_population_identity_links l
            where l.partition_id=p.id and l.actor_id is not null),0) as linked_actors
        from background_population_sources s
        left join background_population_partitions p on p.source_id=s.id
        order by s.id""")]


def verify_native_identity_links(c):
    """Reject missing actor registrations or changed permanent origin links."""
    if not schema_installed(c,'sched_native_identities'):return
    if row(c,"""select a.id from actors a left join sched_native_identities i on i.actor=a.id
        where a.actor_type='character' and i.actor is null limit 1"""):
        raise ValueError('Native character missing permanent identity')
    if schema_installed(c,'background_population_identity_links') and row(c,"""select i.actor
        from sched_native_identities i where i.origin='background' and not exists(
            select 1 from background_population_identity_links l where l.actor_id=i.actor
            and l.partition_id=i.partition_id and l.local_uid=i.uid) limit 1"""):
        raise ValueError('Native background identity link changed')
    if schema_installed(c,'background_population_identity_links') and row(c,"""select l.actor_id
        from background_population_identity_links l join sched_native_identities i on i.actor=l.actor_id
        where i.origin<>'background' or i.partition_id<>l.partition_id or i.uid<>l.local_uid limit 1"""):
        raise ValueError('Background actor registered under a different permanent identity')
    latent_origins=native_singleton_latent_origin(c)
    registered_latents={actor:uid for actor,uid in c.execute(
        "select actor,uid from sched_native_identities where origin='latent' and partition_id=0")}
    if latent_origins!=registered_latents or row(c,"select 1 from sched_native_identities where origin='latent' and partition_id<>0 limit 1"):
        raise ValueError('Native singleton latent identity link changed')
    if row(c,"""select g.actor from sched_group_identities g join sched_native_identities i on i.actor=g.actor
        where i.origin<>'cohort' or i.partition_id<>g.cohort or i.uid<>g.uid limit 1"""):
        raise ValueError('Cohort actor registered under a different permanent identity')
    if row(c,"""select i.actor from sched_native_identities i where i.origin='cohort' and not exists(
        select 1 from sched_group_identities g where g.actor=i.actor and g.cohort=i.partition_id
        and g.uid=i.uid) limit 1"""):
        raise ValueError('Native cohort identity link changed')


def _implicit_birth_facts(seed,uid,allocated_day,origin):
    """Native age calibration, with an identity-local deterministic random stream."""
    from engine import background_population as native
    import numpy as np
    rng=np.random.default_rng([int(seed)&((1<<64)-1),int(uid),0x504f5042])
    age=int(native._sample_age_days(rng,1)[0]) if origin=='opening' else 0
    return allocated_day-age,'female' if int(rng.integers(0,2)) else 'male'


def _implicit_background_profile(c,record,uid):
    """Persist only the addressed profile; reuse native PERSONECO trait draws."""
    from engine import person_ecology as pe
    from engine.cultivation import location_in_hearth
    partition=record['id'];seed=int(record['seed'])
    allocation=row(c,"""select allocated_day,origin from sched_background_uid_ranges
        where partition_id=? and first_uid<=? and last_uid>=?""",(partition,uid,uid))
    if allocation is None:raise ValueError('Implicit background identity is not allocated')
    birth,sex=_implicit_birth_facts(seed,uid,allocation['allocated_day'],allocation['origin'])
    source=row(c,'select * from background_population_sources where id=?',(record['source_id'],))
    if source is None:raise ValueError('Native population source disappeared')
    location=pe._source_location(c,source,seed,uid)
    if location is None:raise ValueError('Implicit identity has no native source location')
    occupation=pe._pick(pe._OCCUPATIONS,seed,uid,'occupation')
    given=pe._pick(pe._FIRST,seed,uid,'given')
    family=pe._pick(pe._LAST,seed,uid,'family')
    core,stage=pe._profile_stage(seed,uid,location_in_hearth(c,location),sex)
    if allocation['origin']=='birth':stage=None
    c.execute("""insert into background_person_profiles(
        partition_id,local_uid,source_id,current_location_id,given_name,family_name,birth_day,
        demographic_sex,occupation_domain,social_archetype,open_core,current_stage,
        command_aptitude,economic_aptitude,medical_aptitude,teaching_aptitude,criminal_familiarity,
        status,seeded_day,metadata_json)
        values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'background',?,?)""",
        (partition,uid,source['id'],location,given,family,birth,sex,occupation,f'ordinary_{occupation}',core,stage,
         *(round(pe._score(seed,uid,key)*100,6) for key in ('command','economic','medical','teaching','criminal')),
         allocation['allocated_day'],dump({'identity_traits_seeded_by_uid':True,'lazy_profile':True,
            'allocation_origin':allocation['origin'],'stable_name':f'{given} {family}','population_delta':0})))
    return row(c,'select * from background_person_profiles where partition_id=? and local_uid=?',(partition,uid))


def resolve_background(c,partition,uid,*,reason):
    """Materialise one permanent background or unlinked singleton latent identity atomically."""
    if not c.in_transaction:raise ValueError('Background resolution requires a transaction')
    c.execute('savepoint resolve_background_identity')
    try:actor=_resolve_background(c,partition,uid,reason=reason)
    except BaseException:
        c.execute('rollback to resolve_background_identity')
        c.execute('release resolve_background_identity')
        raise
    c.execute('release resolve_background_identity')
    return actor


def _resolve_background(c,partition,uid,*,reason):
    """Resolve an exact, pre-existing native person; no population increment.

    This path is for a causal event or an instruction to an already identified
    background person. It is never invoked by read-only inspection.
    """
    if not c.in_transaction:raise ValueError('Background resolution requires a transaction')
    if type(partition) is not int or type(uid) is not int or partition<0 or uid<1 or not reason:
        raise ValueError('Stable population partition, UID and reason required')
    from engine import background_population as native, person_ecology, resolution_controller
    day=val(c,'select current_day from world_state where id=1')
    # Partition zero is the existing unlinked native latent namespace.
    # Resolve exactly the addressed singleton, not an interchangeable
    # background sample or another person from a multi-person latent record.
    if partition==0:
        reconcile_native_identities(c)
        registered=row(c,"select actor from sched_native_identities where origin='latent' and partition_id=0 and uid=?",(uid,))
        if registered is not None:
            actor=registered[0]
            if not row(c,"select 1 from actors where id=? and actor_type='character' and status not in ('dead','deceased','historical')",(actor,)):
                raise ValueError('Latent identity is deceased')
        else:
            if not native_singleton_latent_participants(c,uid=uid):
                raise ValueError('Unknown or unavailable native singleton latent identity')
            latent=row(c,'select * from latent_entities where id=?',(uid,))
            if latent['cohort_id'] is not None and row(c,'select 1 from sched_population_groups where cohort=?',(latent['cohort_id'],)):
                raise ValueError('Native latent identity overlaps ecological census')
            actor=resolution_controller._materialize_latent_person(c,latent,day,0.0,{'causal_resolution':1.0})
            if actor is None:raise ValueError('Native latent identity is not an individual')
            reconcile_native_identities(c)
        if not row(c,"select 1 from sched_native_identities where actor=? and origin='latent' and partition_id=0 and uid=?",(actor,uid)):
            raise ValueError('Native materialisation did not preserve permanent latent identity')
        verify_native_identity_links(c)
        return actor
    profile=row(c,'select * from background_person_profiles where partition_id=? and local_uid=?',(partition,uid))
    link=row(c,'select status,actor_id,latent_entity_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))
    if link is not None and link['actor_id'] is not None:
        actor=link['actor_id']
        if link['status'] in ('dead','retired') or not row(c,"""select 1 from actors a
            left join actor_life_profiles p on p.actor_id=a.id where a.id=?
            and a.status not in ('dead','deceased','historical') and coalesce(p.life_status,'living')<>'deceased'""",(actor,)):
            raise ValueError('Background identity is deceased')
        reconcile_native_identities(c)
        verify_native_identity_links(c)
        return actor
    record,state=native.load_partition(c,partition)
    implicit=uid>state.uid.size
    if implicit:
        if not background_uid_alive(c,partition,uid):
            raise ValueError('Implicit background identity is not living and allocated')
        if profile is None:profile=_implicit_background_profile(c,record,uid)
    elif not state.snapshot(uid)['alive']:
        raise ValueError('Background identity is not living and available')
    if (profile is not None and profile['status']!='background') or (link and link['status'] in ('dead','retired')):
        raise ValueError('Background identity is not living and available')
    # Unprofiled sample identities and adolescents use Caerness's other
    # native resolution ladder. PERSONECO01's direct resolver writes an
    # invalid adolescent stage in this pin; latent resolution uses youth.
    age=None if profile is None else (day-int(profile['birth_day']))//365
    latent_id=link['latent_entity_id'] if link else None
    name=person_ecology._unique_actor_name(c,profile) if profile is not None else None
    if implicit and row(c,'select 1 from actors where name=?',(name,)):
        name=f"{profile['given_name']} {profile['family_name']} [background {partition}:{uid}]"
    if latent_id is None and (profile is None or 13<=age<18):
        def promote():
            return native.promote_identity_to_latent(c,partition,uid,reason=reason,
                archetype=None if profile is None else f"resolved_{profile['occupation_domain']}")
        if implicit:
            # The native promotion kernel reads only one snapshot. Supply the
            # persistent sparse identity, never resize or replace its reservoir.
            def snapshot(addressed):
                if addressed!=uid:raise KeyError(addressed)
                return {'local_uid':uid,'age_days':day-int(profile['birth_day']),'alive':True,
                    'demographic_sex':profile['demographic_sex'],'exposure_score':0.0}
            with patch.object(native,'load_partition',return_value=(record,SimpleNamespace(snapshot=snapshot))):
                latent_id=promote()
        else:latent_id=promote()
        if profile is not None:
            # The pre-existing richer profile, not a new random draw, owns
            # these known facts. Project them to the native latent resolver.
            constraints=json.loads(val(c,'select constraints_json from latent_entities where id=?',(latent_id,)))
            constraints.update(name=name,birth_day=profile['birth_day'],
                demographic_sex=profile['demographic_sex'],open_core=bool(profile['open_core']),stage=profile['current_stage'])
            c.execute('update latent_entities set constraints_json=?,location_id=? where id=?',
                (dump(constraints),profile['current_location_id'],latent_id))
    if latent_id is not None:
        latent=row(c,"select * from latent_entities where id=? and status in ('latent','partially_crystallized')",(latent_id,))
        if latent is None:raise ValueError('Background identity has an inconsistent latent link')
        actor=resolution_controller._materialize_latent_person(c,latent,day,0.0,{'causal_resolution':1.0})
        if actor is None:raise ValueError('Native latent identity is not an individual')
    else:
        # The upstream resolver accepts a ranked candidate rather than a UID.
        # Supply exactly the validated native profile to the existing mutation
        # path; no copied person generator or alternate identity store.
        with patch.object(person_ecology,'find_background_candidate',return_value=profile), \
                patch.object(person_ecology,'_unique_actor_name',return_value=name):
            actor=person_ecology.resolve_background_person(c,reason=reason,demand_kind='causal_resolution')
        if actor is None:raise ValueError('Native background resolution failed')
    link=row(c,'select actor_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))
    if link is None or link['actor_id']!=actor:
        raise ValueError('Native materialisation did not preserve permanent background identity')
    duplicates=val(c,'select count(*) from background_population_identity_links where actor_id=?',(actor,))
    if duplicates!=1:raise ValueError('Native actor has multiple background identities')
    # The native household stage vocabulary includes infants; the older
    # materialisers do not distinguish them from children at creation.
    from engine import household_life
    life=row(c,'select birth_day,demographic_sex,life_stage from actor_life_profiles where actor_id=?',(actor,))
    if life is not None and life['birth_day'] is not None and life['life_stage']!=household_life._stage_for_age(day-life['birth_day']):
        household_life.set_life_profile(c,actor,birth_day=life['birth_day'],demographic_sex=life['demographic_sex'])
    reconcile_partition(c,partition,day)
    reconcile_native_identities(c)
    return actor


# Anonymous ecological groups use native cohorts, not the human POPBACK
# denominator. The native estimate includes living resolved members as well
# as anonymous ones. Membership is retained even after death.
GROUP_SCHEMA = """
create table if not exists sched_population_groups(
    cohort integer primary key references cohorts(id),
    model text not null references sched_biology(id),
    cadence_ticks integer not null check(cadence_ticks>0),
    next_tick integer not null,
    birth_ppm integer not null check(birth_ppm between 0 and 1000000),
    death_ppm integer not null check(death_ppm between 0 and 1000000),
    birth_carry integer not null default 0 check(birth_carry between 0 and 999999),
    death_carry integer not null default 0 check(death_carry between 0 and 999999));
create index if not exists sched_group_due on sched_population_groups(next_tick,cohort);
create table if not exists sched_group_identities(
    cohort integer not null references sched_population_groups(cohort),
    uid integer not null check(uid>0),
    reserved_actor_id integer not null unique check(reserved_actor_id>0),
    actor integer unique references actors(id),
    retired integer not null default 0 check(retired in (0,1)),
    check(actor is null or actor=reserved_actor_id),
    primary key(cohort,uid));
create table if not exists sched_group_execution_membership(
    cohort integer not null references sched_population_groups(cohort),
    payload text not null,
    first_uid integer not null check(first_uid>0),
    last_uid integer not null check(last_uid>=first_uid),
    observed_tick integer not null,
    primary key(cohort,first_uid));
create table if not exists sched_native_identities(
    actor integer primary key references actors(id),
    origin text not null check(origin in ('native','background','cohort','latent')),
    partition_id integer not null,
    uid integer not null check(uid>0),
    unique(origin,partition_id,uid));
create table if not exists sched_background_census(
    id integer primary key check(id=1),
    opening_day integer not null,
    world_population integer not null check(world_population>=0),
    life_event_highwater integer not null check(life_event_highwater>=0),
    movement_highwater integer not null check(movement_highwater>=0));
create table if not exists sched_census_source_opening(
    source integer primary key references background_population_sources(id),
    identity_population integer not null check(identity_population>=0),
    retired_sample_slots integer not null check(retired_sample_slots>=0),
    applied_excess_deaths real not null check(applied_excess_deaths>=0));
create table if not exists sched_native_life_cursor(
    id integer primary key check(id=1),
    last_event integer not null check(last_event>=0));
create table if not exists sched_native_life_receipts(
    event integer primary key references life_events(id),
    actor integer not null references sched_native_identities(actor),
    kind text not null check(kind in ('birth','death')),
    source integer references background_population_sources(id),
    anchor_location integer references locations(id),
    unique(actor,kind));
create trigger if not exists sched_native_life_receipt_immutable
before update on sched_native_life_receipts
begin select raise(abort,'Native life receipt cannot change'); end;
create trigger if not exists sched_native_life_receipt_no_delete
before delete on sched_native_life_receipts
begin select raise(abort,'Native life receipt cannot be deleted'); end;
create trigger if not exists sched_census_source_opening_immutable
before update on sched_census_source_opening
begin select raise(abort,'Opening source baseline cannot change'); end;
create trigger if not exists sched_census_source_opening_no_delete
before delete on sched_census_source_opening
begin select raise(abort,'Opening source baseline cannot be deleted'); end;
create table if not exists sched_named_opening_sources(
    actor integer primary key references sched_native_identities(actor),
    source integer not null references background_population_sources(id),
    anchor_location integer references locations(id),
    basis text not null check(basis in ('residence','current_location','explicit')));
create trigger if not exists sched_named_opening_source_immutable
before update on sched_named_opening_sources
begin select raise(abort,'Opening source attribution cannot change'); end;
create trigger if not exists sched_named_opening_source_no_delete
before delete on sched_named_opening_sources
begin select raise(abort,'Opening source attribution cannot be deleted'); end;
create trigger if not exists sched_named_opening_source_closed
before insert on sched_named_opening_sources
when exists(select 1 from sched_background_census)
begin select raise(abort,'Opening census already allocated'); end;
create trigger if not exists sched_background_census_immutable
before update on sched_background_census
begin select raise(abort,'Opening census cannot change'); end;
create trigger if not exists sched_background_census_no_delete
before delete on sched_background_census
begin select raise(abort,'Opening census cannot be deleted'); end;
create table if not exists sched_background_uid_ranges(
    partition_id integer not null references background_population_partitions(id),
    first_uid integer not null check(first_uid>0),
    last_uid integer not null check(last_uid>=first_uid),
    allocated_day integer not null,
    origin text not null check(origin in ('opening','birth')),
    primary key(partition_id,first_uid));
create table if not exists sched_background_retired_ranges(
    partition_id integer not null references background_population_partitions(id),
    first_uid integer not null check(first_uid>0),
    last_uid integer not null check(last_uid>=first_uid),
    primary key(partition_id,first_uid));
create trigger if not exists sched_background_range_no_overlap
before insert on sched_background_uid_ranges
when exists(select 1 from sched_background_uid_ranges r where r.partition_id=new.partition_id
    and r.first_uid<=new.last_uid and r.last_uid>=new.first_uid)
    or new.first_uid<=(select sample_size from background_population_partitions where id=new.partition_id)
begin select raise(abort,'Overlapping permanent background UID range'); end;
create trigger if not exists sched_background_range_immutable
before update on sched_background_uid_ranges
begin select raise(abort,'Permanent UID range cannot be changed'); end;
create trigger if not exists sched_background_range_no_delete
before delete on sched_background_uid_ranges
begin select raise(abort,'Permanent UID range cannot be deleted'); end;
create table if not exists sched_group_reviews(
    cohort integer references sched_population_groups(cohort), tick integer,
    anonymous_before integer not null, births integer not null, deaths integer not null,
    primary key(cohort,tick));
"""


def create_group(c, name, location, model, population, *, cadence_ticks, birth_ppm, death_ppm):
    """Declare an otherwise unmodelled population in the authoritative native registry.

    Rates per review are explicit configuration, not inferred from a name or
    supplied by a second world simulation. No stocks, territory or money are
    created here. Human population sources remain wholly native.
    """
    if not c.in_transaction:raise ValueError('Group creation requires a transaction')
    if not isinstance(name,str) or not name or type(population) is not int or population<1:
        raise ValueError('Group name and positive population required')
    if type(cadence_ticks) is not int or cadence_ticks<1 or any(type(v) is not int or not 0<=v<=1000000 for v in (birth_ppm,death_ppm)):
        raise ValueError('Explicit positive cadence and integer parts-per-million rates required')
    if not row(c,'select 1 from locations where id=?',(location,)):raise ValueError('Unknown native location')
    if not row(c,'select 1 from sched_biology where id=?',(model,)):raise ValueError('Unknown biology')
    if row(c,'select 1 from sched_biology_needs where model=? and initial_value is null',(model,)):
        raise ValueError('Group biology requires explicit initial needs')
    day,tick=val(c,'select current_day from world_state where id=1'),val(c,'select tick from explore_clock')
    from engine.continuity import create_cohort
    cohort=create_cohort(c,name,'ecological_population',location_id=location,
                         start_day=day,population_estimate=population,status='active')
    c.execute("""insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
        values(?,?,?,?,?,?)""",(cohort,model,cadence_ticks,tick+cadence_ticks,birth_ppm,death_ppm))
    initial=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(model,)))
    members=allocate_group_identities(c,cohort,population)
    store_identified_group_execution(c,cohort,[(members,{'needs':initial})],tick)
    return cohort


def allocate_group_identities(c,cohort,count):
    """Reserve native Caerness IDs at birth, never at observation.

    Caerness's actor-keyed randomness must not depend on extraction order.
    Reserve a contiguous block in the existing AUTOINCREMENT allocator,
    without inserting any native actors or changing the population estimate.
    """
    if not c.in_transaction or type(count) is not int or count<0:
        raise ValueError('Identity allocation requires a transaction and nonnegative count')
    if not count:return []
    if not row(c,"select 1 from sqlite_master where name='actors' and type='table' and upper(sql) like '%AUTOINCREMENT%'"):
        raise ValueError('Native actor reservation requires the Caerness AUTOINCREMENT allocator')
    c.execute('savepoint allocate_group_identities')
    try:
        first=1+val(c,'select coalesce(max(uid),0) from sched_group_identities where cohort=?',(cohort,))
        previous=row(c,"select seq from sqlite_sequence where name='actors'")
        high=max(previous[0] if previous else 0,val(c,'select coalesce(max(id),0) from actors'),
            val(c,'select coalesce(max(reserved_actor_id),0) from sched_group_identities'))
        last=high+count
        if last>9223372036854775807:raise ValueError('Native actor ID allocation exhausted')
        if previous is None:c.execute("insert into sqlite_sequence(name,seq) values('actors',?)",(last,))
        else:c.execute("update sqlite_sequence set seq=? where name='actors'",(last,))
        c.executemany('insert into sched_group_identities(cohort,uid,reserved_actor_id) values(?,?,?)',
            ((cohort,first+offset,high+offset+1) for offset in range(count)))
    except BaseException:
        c.execute('rollback to allocate_group_identities')
        c.execute('release allocate_group_identities')
        raise
    c.execute('release allocate_group_identities')
    return [(first,first+count-1)]


def verify_group_actor_reservations(c):
    """No ordinary native allocation may consume an unlinked reservation."""
    largest=val(c,'select coalesce(max(reserved_actor_id),0) from sched_group_identities')
    if not largest:return
    sequence=row(c,"select seq from sqlite_sequence where name='actors'")
    if sequence is None or sequence[0]<largest:
        raise ValueError('Native actor allocator lost population reservations')
    if row(c,"""select g.reserved_actor_id from sched_group_identities g
        join actors a on a.id=g.reserved_actor_id where g.actor is null limit 1"""):
        raise ValueError('Reserved population actor ID already allocated')


def verify_group_identities(c,cohort):
    view=group_view(c,cohort)
    if view['resolved']+view['anonymous']!=view['population_estimate']:
        raise ValueError('Permanent identity census mismatch')
    return view


# Ecological cohorts own permanent execution membership; other native cohorts
# address social members without adopting their biological execution ownership.
_COLLECTIVE_MEMBERS = """select m.cohort,m.actor from sched_group_identities m
    join actors a on a.id=m.actor where m.retired=0
    and a.actor_type='character' and a.status not in ('dead','deceased','historical')
    union all
    select m.cohort_id,m.actor_id from cohort_memberships m
    join cohorts g on g.id=m.cohort_id join actors a on a.id=m.actor_id
    where g.status in ('forming','active') and m.membership_status='member'
    and a.actor_type='character' and a.status not in ('dead','deceased','historical')
    and (m.joined_day is null or m.joined_day<=cast((select tick from explore_clock)/48 as integer))
    and (m.left_day is null or m.left_day>cast((select tick from explore_clock)/48 as integer))
    and not exists(select 1 from sched_population_groups p where p.cohort=m.cohort_id)"""


def group_view(c,cohort,*,include_social=False):
    """Read-only administrative census; promoted actors own their own locations."""
    group=row(c,"""select c.id,c.name,c.location_id,c.population_estimate,c.status,g.model,g.next_tick
        from cohorts c join sched_population_groups g on g.cohort=c.id where c.id=?""",(cohort,))
    if group is None:
        if not include_social:raise ValueError('Unknown ecological cohort')
        group=row(c,"""select id,name,location_id,population_estimate,status from cohorts where id=?""",(cohort,))
        if group is None:raise ValueError('Unknown cohort')
        members=val(c,f"select count(*) from ({_COLLECTIVE_MEMBERS}) m where m.cohort=?",(cohort,))
        return dict(group)|{'resolved':members,'anonymous':None,'scope':'known_native_members'}
    members,anonymous=c.execute("""select count(actor),count(*)-count(actor)
        from sched_group_identities where cohort=? and retired=0""",(cohort,)).fetchone()
    if members>group['population_estimate']:raise ValueError('Resolved members exceed native population')
    # Both identified representations are included in the native count.
    # Neither can be sampled a second time by anonymous mortality.
    aggregate=val(c,"""select count(*) from sched_group_identities m
        join sched_actor_detail d on d.actor=m.actor
        where m.cohort=? and m.retired=0 and d.mode='aggregate'""",(cohort,)) if schema_installed(c,'sched_actor_detail') else 0
    return dict(group)|{'resolved':members,'identified_aggregate':aggregate,'identified_detailed':members-aggregate,
        'anonymous':anonymous}


def reconcile_group_deaths(c,day,*,victims=None,adjust_census=True):
    """Retire permanent identities; demographic reviews settle their census in one batch."""
    dead=victims if victims is not None else c.execute("""select i.cohort,i.uid,i.actor
        from sched_group_identities i join actors a on a.id=i.actor
        left join actor_life_profiles p on p.actor_id=a.id
        where i.retired=0 and (a.status in ('dead','deceased') or p.life_status='deceased')
        order by i.cohort,i.uid""").fetchall()
    counts={}
    for cohort,uid,actor in dead:
        if not c.execute('update sched_group_identities set retired=1 where cohort=? and uid=? and retired=0',(cohort,uid)).rowcount:continue
        if actor is not None:
            if victims is not None:
                from engine.household_life import mark_actor_deceased
                mark_actor_deceased(c,actor,reason='ecological population mortality')
            from engine.continuity import add_cohort_member
            member=row(c,"select role,joined_day,significance,notes from cohort_memberships where cohort_id=? and actor_id=? and membership_status='member'",(cohort,actor))
            if member is not None:
                add_cohort_member(c,cohort,actor,role=member[0],joined_day=member[1],left_day=day,membership_status='former',significance=member[2],notes=member[3])
        if adjust_census:counts[cohort]=counts.get(cohort,0)+1
    for cohort,count in sorted(counts.items()):
        c.execute("""update cohorts set population_estimate=population_estimate-?,
            status=case when population_estimate=? then 'dissolved' else status end
            where id=?""",(count,count,cohort))


def advance_groups(c,tick,*,retained=()):
    """One aggregate event per due cohort, stable (due, ID) order.

    Integer residuals are persisted so splitting a review window or reopening
    does not introduce a process-dependent random draw. All living permanent identities
    participate regardless of execution representation. Results and allocations
    remain in the same transaction as the common frontier.
    """
    if not schema_installed(c,'sched_population_groups') or not row(c,'select 1 from sched_population_groups limit 1'):return
    if not c.in_transaction:raise ValueError('Population advancement requires a transaction')
    c.execute('savepoint population_demography')
    try:
        reconcile_group_deaths(c,tick//48)
        for g in c.execute("""select g.* from sched_population_groups g join cohorts c on c.id=g.cohort
                where c.status='active' and g.next_tick<=? order by g.next_tick,g.cohort""",(tick,)).fetchall():
            if g['next_tick']!=tick:raise ValueError('Overdue ecological population event')
            cohort=g['cohort'];view=group_view(c,cohort)
            n=view['resolved']+view['anonymous']
            if n!=view['population_estimate']:raise ValueError('Permanent identity census mismatch')
            births,bc=divmod(n*g['birth_ppm']+g['birth_carry'],1000000)
            deaths,dc=divmod(n*g['death_ppm']+g['death_carry'],1000000)
            if deaths>n:raise ValueError('Population mortality exceeds living identities')
            if deaths and cohort in retained:raise ValueError('Unqualified retained population mortality')
            # The mortality policy selects the lowest living permanent UIDs, not
            # storage ranks. A single cutoff covers both native and anonymous owners.
            cutoff=val(c,"select uid from sched_group_identities where cohort=? and retired=0 order by uid limit 1 offset ?",(cohort,deaths-1)) if deaths else 0
            if cutoff is None:raise ValueError('Insufficient living population identities')
            subsets=None
            if schema_installed(c,'sched_group_execution_membership'):
                identified,identity_tick=load_identified_group_execution(c,cohort)
                if identified and identity_tick!=tick:raise ValueError('Demographic identity frontier mismatch')
                subsets=identified if not deaths else [(survivors,state) for intervals,state in identified
                          if (survivors:=[(max(first,cutoff+1),last) for first,last in intervals if last>cutoff])]
            if deaths:
                native_victims=c.execute("""select cohort,uid,actor from sched_group_identities
                    where cohort=? and retired=0 and uid<=? and actor is not null order by uid""",(cohort,cutoff)).fetchall()
                anonymous=c.execute("""update sched_group_identities set retired=1
                    where cohort=? and retired=0 and uid<=? and actor is null""",(cohort,cutoff)).rowcount
                if anonymous+len(native_victims)!=deaths:raise ValueError('Insufficient living population identities')
                reconcile_group_deaths(c,tick//48,victims=native_victims,adjust_census=False)
            newborn_members=allocate_group_identities(c,cohort,births)
            if subsets is not None and newborn_members:
                newborn=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(g['model'],)))
                subsets.append((newborn_members,{'needs':newborn}))
            after=n+births-deaths
            if after==0:bc=dc=0
            c.execute("update cohorts set population_estimate=?,status=? where id=?",(after,'active' if after else 'dissolved',cohort))
            c.execute("""update sched_population_groups set next_tick=?,birth_carry=?,death_carry=? where cohort=?""",
                (tick+g['cadence_ticks'],bc,dc,cohort))
            c.execute('insert into sched_group_reviews values(?,?,?,?,?)',(cohort,tick,n,births,deaths))
            if subsets is not None and (births or deaths):
                store_identified_group_execution(c,cohort,subsets,tick)
            verify_group_identities(c,cohort)
    except BaseException:
        c.execute('rollback to population_demography')
        c.execute('release population_demography')
        raise
    c.execute('release population_demography')


def feed_execution_subsets(states,portions,recover):
    """Allocate scarce food without discarding activity or instruction state."""
    states=merge_execution_subsets(states)
    if type(portions) is not int or not 0<=portions<=sum(n for n,_ in states):
        raise ValueError('Invalid execution subset food allocation')
    result=[]
    for count,state in sorted(states,key=lambda pair:(-pair[1]['needs'].get('hunger',0),dump(pair[1]))):
        fed=min(count,portions)
        portions-=fed
        if count>fed:result.append((count-fed,state))
        if fed:
            updated=json.loads(dump(state))
            recover(updated['needs'])
            result.append((fed,updated))
    return merge_execution_subsets(result)


def merge_identity_intervals(intervals):
    """Canonical union of disjoint UID intervals; duplicate membership is an error."""
    result=[]
    for first,last in sorted(intervals):
        if type(first) is not int or type(last) is not int or not 0<first<=last:
            raise ValueError('Invalid permanent identity interval')
        if result and first<=result[-1][1]:
            raise ValueError('Duplicate permanent identity membership')
        if result and first==result[-1][1]+1:
            result[-1]=(result[-1][0],last)
        else:result.append((first,last))
    return result


def store_identified_group_execution(c,cohort,subsets,tick):
    """Persist exact membership, validating against the living anonymous census."""
    if not c.in_transaction:raise ValueError('Execution membership requires a transaction')
    subsets=merge_identified_execution_subsets(subsets)
    c.execute('savepoint identified_execution')
    try:
        c.execute('delete from sched_group_execution_membership where cohort=?',(cohort,))
        c.executemany('insert into sched_group_execution_membership values(?,?,?,?,?)',
            [(cohort,dump(state),first,last,tick) for members,state in subsets for first,last in members])
        load_identified_group_execution(c,cohort)
    except BaseException:
        c.execute('rollback to identified_execution')
        c.execute('release identified_execution')
        raise
    c.execute('release identified_execution')


def load_identified_group_execution(c,cohort):
    rows=c.execute('select payload,first_uid,last_uid,observed_tick from sched_group_execution_membership where cohort=? order by first_uid',(cohort,)).fetchall()
    ticks={r[3] for r in rows}
    if len(ticks)>1:raise ValueError('Execution membership has inconsistent frontiers')
    subsets=merge_identified_execution_subsets([([(first,last)],json.loads(payload)) for payload,first,last,_ in rows])
    actual=merge_identity_intervals([interval for members,_ in subsets for interval in members])
    expected=[(first,last) for first,last in c.execute("""select min(uid),max(uid) from
        (select uid,uid-row_number() over(order by uid) as island from sched_group_identities
         where cohort=? and retired=0 and actor is null)
        group by island order by min(uid)""",(cohort,))]
    if actual!=expected:raise ValueError('Execution membership differs from permanent identity census')
    return subsets,next(iter(ticks),None)


@dataclass(frozen=True)
class ExecutionParticipant:
    """Permanent identity membership and its current representation handle."""
    origin: str
    partition: int
    intervals: tuple
    representation: str
    handle: int | None


def universal_execution_participants(c,*,owners=None):
    """Inventory existing owners without creating actors or executing decisions."""
    participants=[
        ExecutionParticipant(origin,partition,intervals,
                             'actor' if actor is not None else 'counted',actor)
        for origin,partition,intervals,actor in (execution_participants(c) if owners is None else owners)]
    participants.extend(
        ExecutionParticipant(origin,partition,intervals,'background',None)
        for origin,partition,intervals,_ in unresolved_background_participants(c))
    participants.extend(
        ExecutionParticipant(origin,partition,intervals,'latent',latent)
        for origin,partition,intervals,latent in latent_background_participants(c)+native_singleton_latent_participants(c))
    validate_execution_ownership(participants)
    return sorted(participants,key=lambda p:(p.origin,p.partition,p.intervals,p.representation))


def verify_living_latent_coverage(c,participants):
    """Detect living native latent people omitted from execution membership.

    Unlinked native latent people are reported rather than assigned invented
    background identities. Multi-person latent records require separate coverage.
    """
    validate_execution_ownership(participants)
    if not schema_installed(c,'latent_entities'):return
    owners={p.handle:(p.origin,p.partition,p.intervals[0][0])
            for p in participants if p.representation=='latent'}
    for latent,count,partition,uid,actor,status,entity_status,crystallized in c.execute("""select e.id,e.count_estimate,
        l.partition_id,l.local_uid,l.actor_id,l.status,e.status,e.crystallized_entity_id
        from latent_entities e left join background_population_identity_links l on l.latent_entity_id=e.id
        where e.latent_kind='person' and e.status in ('latent','partially_crystallized')
        order by e.id,l.partition_id,l.local_uid"""):
        if actor is not None:continue
        if partition is None and count==1 and owners.get(latent)==('latent',0,latent):
            if entity_status!='latent' or crystallized is not None:
                raise ValueError(f'Native latent person {latent} has unsupported lineage')
            continue
        if count!=1 or partition is None or status!='latent':
            raise ValueError(f'Native latent person {latent} lacks supported permanent identity ownership')
        if owners.get(latent)!=('background',partition,uid):
            raise ValueError(f'Living latent person {latent} missing execution ownership')


def verify_living_actor_coverage(c,participants):
    """Every living native actor has its permanent singleton execution handle.

    Compressed physiological detail does not change the handle. Counted
    intervals are reserved for identities without a native actor.
    """
    validate_execution_ownership(participants)
    individual={p.handle:(p.origin,p.partition,p.intervals[0][0])
                for p in participants if p.representation=='actor'}
    for actor,origin,partition,uid in c.execute("""select a.id,i.origin,i.partition_id,i.uid
        from actors a left join sched_native_identities i on i.actor=a.id
        where a.actor_type='character' and a.status not in ('dead','deceased','historical')
        order by a.id"""):
        if origin is None or individual.get(actor)!=(origin,partition,uid):
            raise ValueError(f'Living actor {actor} missing execution ownership')


def verify_universal_execution_participants(c,participants=None):
    """Validate a participant snapshot against current authoritative owners.

    Checks existing providers and complete living native actor and latent coverage.
    Return the validated snapshot for callers that need to inspect it.
    """
    owners=execution_participants(c)
    participants=list(universal_execution_participants(c,owners=owners) if participants is None else participants)
    verify_execution_handles(c,participants,owners=owners)
    verify_compressed_execution_membership(c,participants,owners=owners)
    verify_living_actor_coverage(c,participants)
    verify_living_latent_coverage(c,participants)
    return participants


def verify_compressed_execution_membership(c,participants,*,owners=None):
    """Compare compressed ownership against native population membership."""
    validate_execution_ownership(participants)
    def canonical(entries):
        groups={}
        for origin,partition,intervals in entries:
            groups.setdefault((origin,partition),[]).extend(intervals)
        return {key:tuple(merge_identity_intervals(intervals))
                for key,intervals in groups.items()}
    expected=canonical(
        [(origin,partition,intervals) for origin,partition,intervals,actor
         in (execution_participants(c) if owners is None else owners) if actor is None]+
        [(origin,partition,intervals) for origin,partition,intervals,_
         in unresolved_background_participants(c)])
    actual=canonical((p.origin,p.partition,p.intervals) for p in participants
                     if p.representation in ('counted','background'))
    if actual!=expected:
        raise ValueError('Compressed execution membership differs from authoritative population')


def verify_execution_handles(c,participants,*,owners=None):
    """Check individual handles against existing authoritative identity owners."""
    validate_execution_ownership(participants)
    actors={p.handle:(p.origin,p.partition,p.intervals[0][0])
            for p in participants if p.representation=='actor'}
    latent={p.handle:(p.origin,p.partition,p.intervals[0][0])
            for p in participants if p.representation=='latent'}
    verify_native_identity_links(c)
    if actors:
        for origin,partition,intervals,actor in (execution_participants(c) if owners is None else owners):
            if actor is not None and actors.get(actor)==(origin,partition,intervals[0][0]):del actors[actor]
    if latent:
        for origin,partition,intervals,handle in latent_background_participants(c)+native_singleton_latent_participants(c):
            if latent.get(handle)==(origin,partition,intervals[0][0]):del latent[handle]
    if actors or latent:
        raise ValueError('Execution handle does not match authoritative identity owner')


def validate_execution_ownership(participants):
    """Reject duplicate permanent membership without expanding UID intervals."""
    namespaces={}
    handles=set()
    for participant in participants:
        if not participant.intervals:
            raise ValueError('Empty execution participant membership')
        representation=participant.representation
        if representation in ('actor','latent'):
            if type(participant.handle) is not int or participant.handle<=0:
                raise ValueError('Invalid execution participant handle')
            if len(participant.intervals)!=1 or participant.intervals[0][0]!=participant.intervals[0][1]:
                raise ValueError('Individual execution participant requires singleton membership')
            key=(representation,participant.handle)
            if key in handles:raise ValueError(f'Duplicate {representation} execution handle')
            handles.add(key)
        elif representation in ('counted','background'):
            if participant.handle is not None:
                raise ValueError('Compressed execution participant cannot have an individual handle')
        else:
            raise ValueError('Unknown execution participant representation')
        if (representation=='background' and participant.origin!='background') or (representation=='latent' and participant.origin not in ('background','latent')):
            raise ValueError('Invalid background execution participant origin')
        if representation=='counted' and participant.origin!='cohort':
            raise ValueError('Invalid counted execution participant origin')
        namespaces.setdefault((participant.origin,participant.partition),[]).extend(participant.intervals)
    for namespace,intervals in sorted(namespaces.items()):
        try:
            merge_identity_intervals(intervals)
        except ValueError as exc:
            raise ValueError(f'Invalid execution ownership in {namespace}: {exc}') from exc



def execution_participants(c):
    """Read enrolled individual and counted cohort owners without resolving actors.

    Membership intervals are permanent UIDs within an origin and partition.
    Native background reservoirs not yet enrolled are deliberately not included.
    """
    participants=[]
    for actor,origin,partition,uid in c.execute("""select i.actor,i.origin,i.partition_id,i.uid
        from sched_native_identities i join sched_roster r on r.actor=i.actor
        join actors a on a.id=i.actor
        where a.status not in ('dead','deceased','historical')
        order by i.origin,i.partition_id,i.uid"""):
        participants.append((origin,partition,((uid,uid),),actor))
    for cohort, in c.execute("""select cohort from sched_group_execution_membership
        union select cohort from sched_group_identities where retired=0 and actor is null
        order by cohort"""):
        subsets,_=load_identified_group_execution(c,cohort)
        for intervals,_ in subsets:
            participants.append(('cohort',cohort,tuple(intervals),None))
    return sorted(participants,key=lambda p:p[:3])


def merge_identified_execution_subsets(subsets):
    """Canonical execution equivalence with exact UID membership in one partition."""
    merged={};all_intervals=[]
    for intervals,state in subsets:
        intervals=merge_identity_intervals(intervals)
        if not intervals:raise ValueError('Empty identified execution subset')
        if not isinstance(state,dict) or not isinstance(state.get('needs'),dict):
            raise ValueError('Execution subset requires physiological needs')
        all_intervals.extend(intervals)
        merged.setdefault(dump(state),[]).extend(intervals)
    merge_identity_intervals(all_intervals)
    return [(merge_identity_intervals(intervals),json.loads(key))
            for key,intervals in sorted(merged.items())]


def transform_identified_execution_subsets(subsets,transform):
    """Apply a counted activity transition while retaining exact UID ownership.

    The transition receives one equivalent subset and returns ordered
    (count,state) outcomes. Its order explicitly determines which members
    receive scarce resources; it cannot create or remove identities.
    """
    result=[]
    for intervals,state in merge_identified_execution_subsets(subsets):
        count=sum(last-first+1 for first,last in intervals)
        remaining=intervals
        for quantity,outcome in transform(count,json.loads(dump(state))):
            if type(quantity) is not int or quantity<=0:
                raise ValueError('Invalid execution outcome quantity')
            selected,remaining=split_identity_intervals(remaining,quantity)
            result.append((selected,outcome))
        if remaining:raise ValueError('Execution transition lost permanent identities')
    return merge_identified_execution_subsets(result)


def extract_identified_execution_member(subsets,uid):
    """Transfer the exact member's complete execution state."""
    if type(uid) is not int or uid<1:raise ValueError('Invalid permanent UID')
    remaining=[];selected=None
    for intervals,state in merge_identified_execution_subsets(subsets):
        if any(first<=uid<=last for first,last in intervals):
            selected=json.loads(dump(state))
            intervals=extract_identity_interval_member(intervals,uid)
        if intervals:remaining.append((intervals,state))
    if selected is None:raise ValueError('Permanent identity is not an execution member')
    return selected,remaining


def extract_identity_interval_member(intervals,uid):
    """Remove exactly the requested permanent identity, not its current rank."""
    if type(uid) is not int or uid<1:raise ValueError('Invalid permanent UID')
    result=[];found=False
    for first,last in merge_identity_intervals(intervals):
        if first<=uid<=last:
            found=True
            if first<uid:result.append((first,uid-1))
            if uid<last:result.append((uid+1,last))
        else:result.append((first,last))
    if not found:raise ValueError('Permanent identity is not a member')
    return result


def split_identity_intervals(intervals,count):
    """Split ordered permanent UID intervals without expanding individuals."""
    if type(count) is not int or count<0:raise ValueError('Invalid identity split count')
    selected=[];remaining=[];previous=0
    for first,last in intervals:
        if type(first) is not int or type(last) is not int or not previous<first<=last:
            raise ValueError('Invalid or overlapping permanent identity intervals')
        previous=last
        take=min(count,last-first+1)
        if take:selected.append((first,first+take-1))
        if first+take<=last:remaining.append((first+take,last))
        count-=take
    if count:raise ValueError('Identity split exceeds population')
    return selected,remaining


def merge_execution_subsets(states):
    """Canonical counted execution states; merge only complete equivalence.

    Each state includes needs and may include activity, instruction progress,
    location and other decision inputs. Counts are not part of equivalence.
    """
    merged={}
    for count,state in states:
        if type(count) is not int or count<=0:raise ValueError('Positive subset count required')
        if not isinstance(state,dict) or not isinstance(state.get('needs'),dict):
            raise ValueError('Execution subset requires physiological needs')
        key=dump(state)
        merged[key]=merged.get(key,0)+count
    return [(count,json.loads(key)) for key,count in sorted(merged.items())]


def advance_execution_subsets(states,before,after,awake,sleep,awake_scale=1,sleep_scale=1,*,sleep_threshold=None):
    """Advance independent running activities without erasing execution state."""
    if after<=before:raise ValueError('Execution subset requires a forward frontier')
    from .characters import project_need_quantities,need_reconsider_crossed
    result=[]
    for count,state in merge_execution_subsets(states):
        activity=state.get('activity')
        if activity and activity['due_tick']<after:
            raise ValueError('Activity completion must be processed at its frontier')
        sleeping=bool(activity and activity['kind']=='sleep' and activity['started_tick']<=before)
        hours=(after-before)/2*(sleep_scale if sleeping else awake_scale)
        opening=state['needs']
        state['needs']=project_need_quantities(opening,hours,sleep if sleeping else awake)
        if 'reconsider_due_tick' in state:
            if sleep_threshold is None or activity is not None:
                raise ValueError('Idle reconsideration requires a configured biology and no activity')
            if need_reconsider_crossed(opening,state['needs'],sleep_threshold):
                state.pop('reconsider_due_tick')
        result.append((count,state))
    return merge_execution_subsets(result)


def advance_group_needs(c,before,after,awake,sleep):
    """Advance anonymous physiology with the same awake kernel as identified minds."""
    if not schema_installed(c,'sched_group_execution_membership'):return
    for cohort,model,scale,sleep_scale,threshold in c.execute("""select g.cohort,g.model,b.awake_scale,b.sleep_scale,b.sleep_threshold
        from sched_population_groups g join sched_biology b on b.id=g.model
        join cohorts x on x.id=g.cohort where x.status='active'
        and exists(select 1 from sched_group_identities i where i.cohort=g.cohort and i.retired=0 and i.actor is null)
        order by g.cohort""").fetchall():
        identified,frontier=load_identified_group_execution(c,cohort)
        if frontier!=before:raise ValueError('Subset physiology frontier mismatch')
        transformed=transform_identified_execution_subsets(identified,
            lambda count,state:advance_execution_subsets([(count,state)],before,after,awake,sleep,scale,sleep_scale,sleep_threshold=threshold))
        store_identified_group_execution(c,cohort,transformed,after)


def resolve_group_member(scheduler,c,cohort,ordinal,*,deferred_inheritance=None,opening_state=None,opening_view=None):
    """Link an unregistered permanent identity to its native actor atomically.

    Batch enrolment owns the outer savepoint and immutable opening membership.
    A direct request must not leave a partial actor if inheritance fails.
    """
    if not c.in_transaction:raise ValueError('Group resolution requires a transaction')
    if (deferred_inheritance is None)!=(opening_state is None) or (opening_state is None)!=(opening_view is None):
        raise ValueError('Batch resolution requires opening state, census and deferred inheritance')
    if deferred_inheritance is not None:
        return _resolve_group_member(scheduler,c,cohort,ordinal,deferred_inheritance,opening_state,opening_view)
    c.execute('savepoint resolve_group_member')
    try:
        actor=_resolve_group_member(scheduler,c,cohort,ordinal,None,None,None)
    except BaseException:
        c.execute('rollback to resolve_group_member')
        c.execute('release resolve_group_member')
        raise
    c.execute('release resolve_group_member')
    return actor


def _resolve_group_member(scheduler,c,cohort,ordinal,deferred_inheritance,opening_state,opening_view):
    if type(ordinal) is not int or ordinal<1:raise ValueError('Positive member ordinal required')
    identity=row(c,'select actor,retired,reserved_actor_id from sched_group_identities where cohort=? and uid=?',(cohort,ordinal))
    if identity is None or identity['retired']:raise ValueError('Unknown or retired group identity')
    if identity['actor'] is not None:
        if deferred_inheritance is not None:raise ValueError('Batch opening identity already has native execution ownership')
        # Permanent native identity, not the mutable social cohort role, is
        # the execution handle. Repeated observation must not allocate again.
        if not row(c,"select 1 from actors where id=? and status not in ('dead','deceased','historical')",(identity['actor'],)):
            raise ValueError('Group identity is deceased or inactive')
        if deferred_inheritance is None:scheduler.refresh_collective_instructions(c)
        return identity['actor']
    tick=val(c,'select tick from explore_clock')
    if opening_state is None:reconcile_group_deaths(c,tick//48)
    view=verify_group_identities(c,cohort) if opening_view is None else opening_view
    if view['id']!=cohort or view['status']!='active' or view['anonymous']<1:raise ValueError('No remaining anonymous member')
    if opening_state is not None:
        selected,survivors=json.loads(dump(opening_state)),None
    else:
        identified,identity_tick=load_identified_group_execution(c,cohort)
        if identity_tick!=tick:raise ValueError('Resolution requires current identity membership')
        selected,survivors=extract_identified_execution_member(identified,ordinal)
    if set(selected)-{'needs','mind','activity','activity_receipts','reconsider_due_tick','memory'}:
        raise ValueError('Unsupported counted execution state would be lost during enrolment')
    model=view['model']
    name=f"{view['name']} [{cohort}:{ordinal}]"
    actor=identity['reserved_actor_id']
    if row(c,'select 1 from actors where id=?',(actor,)):
        raise ValueError('Reserved population actor ID already allocated')
    c.execute("""insert into actors(id,name,actor_type,subtype,home_location_id,current_location_id,status)
        values(?,?,'character',?,?,?,'active')""",(actor,name,model,view['location_id'],view['location_id']))
    from engine.continuity import add_cohort_member
    add_cohort_member(c,cohort,actor,role=f'resolved:{ordinal}',joined_day=tick//48)
    c.execute('update sched_group_identities set actor=? where cohort=? and uid=?',(actor,cohort,ordinal))
    linked=row(c,'select actor from sched_group_identities where cohort=? and uid=?',(cohort,ordinal))
    if linked is None or linked[0]!=actor:
        raise ValueError('Native execution fallback did not preserve identity link')
    if opening_view is None:verify_group_identities(c,cohort)
    # Direct and batch resolution register permanent origins during roster refresh.
    if survivors is not None:store_identified_group_execution(c,cohort,survivors,tick)
    scheduler.bind_biology(c,actor,model,initial_needs=selected['needs'],
        initial_mind_fields=selected.get('mind'),aggregate=opening_state is not None)
    if deferred_inheritance is None:
        scheduler.refresh_roster(c)
        scheduler.inherit_subset_execution(c,cohort,actor,selected)
    else:deferred_inheritance.append((cohort,actor,selected))
    return actor
