"""Resolution handoff for Caerness's existing population owners.

Aggregate age cohorts retain headcount authority. A sampled UID can resolve
to one actor without creating another person. Resolved slots are archival;
native actor life state alone determines subsequent survival.
"""
from unittest.mock import patch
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


def reconcile_native_identities(c):
    """Register native actors at the transaction frontier, preserving origin links."""
    if not schema_installed(c,'sched_native_identities'):return
    background=schema_installed(c,'background_population_identity_links')
    for actor, in c.execute("""select id from actors where actor_type='character'
        and not exists(select 1 from sched_native_identities i where i.actor=actors.id)
        order by id""").fetchall():
        links=c.execute('select partition_id,local_uid from background_population_identity_links where actor_id=? order by partition_id,local_uid',(actor,)).fetchall() if background else []
        group=c.execute('select cohort,uid from sched_group_identities where actor=?',(actor,)).fetchall()
        if len(links)+len(group)>1:raise ValueError('Actor has multiple permanent origins')
        origin,partition,uid=('background',*links[0]) if links else (('cohort',*group[0]) if group else ('native',0,actor))
        c.execute('insert into sched_native_identities values(?,?,?,?)',(actor,origin,partition,uid))


def reserve_background_uids(c,partition,count):
    """Reserve an append-only interval without materialising profiles or arrays.

    Reservation is not demographic creation; callers must reconcile the native
    population denominator and existing tracked people before allocating.
    """
    if not c.in_transaction or type(count) is not int or count<1:
        raise ValueError('UID reservation requires a transaction and positive count')
    sample=val(c,'select sample_size from background_population_partitions where id=?',(partition,))
    if sample is None:raise ValueError('Unknown native identity partition')
    high=val(c,'select coalesce(max(last_uid),0) from sched_background_uid_ranges where partition_id=?',(partition,))
    first=max(sample,high)+1
    last=first+count-1
    c.execute('insert into sched_background_uid_ranges values(?,?,?)',(partition,first,last))
    return first,last


def plan_background_identity_coverage(c):
    """Calculate opening reservation requirements, without inventing births.

    Existing named actors without a reservoir link must be assigned to a
    source before its residual population can be reserved safely.
    """
    if not schema_installed(c,'background_population_sources'):return []
    result=[]
    for entry in background_identity_coverage(c):
        source=entry['source_id']
        partition=entry['partition_id']
        reserved=val(c,'select coalesce(sum(last_uid-first_uid+1),0) from sched_background_uid_ranges where partition_id=?',(partition,))
        source_location=val(c,'select location_id from background_population_sources where id=?',(source,))
        named=val(c,"""select count(*) from actors a join sched_native_identities i on i.actor=a.id
            where i.origin='native' and a.status not in ('dead','deceased','historical')
            and a.current_location_id=?""",(source_location,)) if source_location is not None else 0
        retired=val(c,'select coalesce(sum(last_uid-first_uid+1),0) from sched_background_retired_ranges where partition_id=?',(partition,))
        retired+=val(c,"""select count(*) from background_population_identity_links l
            where l.partition_id=? and l.status in ('dead','retired')
            and exists(select 1 from sched_background_uid_ranges u where u.partition_id=l.partition_id
                and l.local_uid between u.first_uid and u.last_uid)
            and not exists(select 1 from sched_background_retired_ranges d where d.partition_id=l.partition_id
                and l.local_uid between d.first_uid and d.last_uid)""",(partition,))
        residual=entry['population']-entry['allocated_slots']+entry['retired_slots']-reserved+retired-named
        result.append({**entry,'reserved_slots':reserved,'retired_implicit_slots':retired,'unlinked_local_actors':named,
            'provisional_residual':residual})
    return result


def verify_background_identity_coverage(c):
    """Strict census check for worlds with completed opening allocation."""
    plan=plan_background_identity_coverage(c)
    for entry in plan:
        if entry['partition_id'] is None or entry['provisional_residual']!=0:
            raise ValueError(f"Population source {entry['source_id']} has inconsistent permanent identity coverage: {entry['provisional_residual']}")
    return plan


def reserve_opening_background_identities(c):
    """Reserve opening residuals only when every source is unambiguous.

    This is deliberately an explicit operation, not a daily net-growth
    calculation: net growth cannot distinguish births from migration.
    """
    if not c.in_transaction:raise ValueError('Opening reservation requires a transaction')
    plan=plan_background_identity_coverage(c)
    if any(p['partition_id'] is None or p['provisional_residual']<0 for p in plan):
        raise ValueError('Native source identity denominator is unresolved')
    if row(c,"""select a.id from actors a join sched_native_identities i on i.actor=a.id
        where i.origin='native' and a.status not in ('dead','deceased','historical')
        and (select count(*) from background_population_sources s
             where s.location_id=a.current_location_id)<>1 limit 1"""):
        raise ValueError('Native character has no unique population source')
    if any(p['retired_slots'] or p['reserved_slots'] for p in plan):
        raise ValueError('Opening allocation requires pristine identity reservoirs')
    for p in plan:
        if p['provisional_residual']:
            reserve_background_uids(c,p['partition_id'],p['provisional_residual'])
    return verify_background_identity_coverage(c)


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
    if births:reserve_background_uids(c,partition,births)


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
            where l.partition_id=p.id and l.status='dead' and l.local_uid<=p.sample_size),0) as retired_slots,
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
    if row(c,"""select g.actor from sched_group_identities g join sched_native_identities i on i.actor=g.actor
        where i.origin<>'cohort' or i.partition_id<>g.cohort or i.uid<>g.uid limit 1"""):
        raise ValueError('Cohort actor registered under a different permanent identity')
    if row(c,"""select i.actor from sched_native_identities i where i.origin='cohort' and not exists(
        select 1 from sched_group_identities g where g.actor=i.actor and g.cohort=i.partition_id
        and g.uid=i.uid) limit 1"""):
        raise ValueError('Native cohort identity link changed')


def resolve_background(c,partition,uid,*,reason):
    """Resolve an exact, pre-existing native person; no population increment.

    This path is for a causal event or an instruction to an already identified
    background person. It is never invoked by read-only inspection.
    """
    if not c.in_transaction:raise ValueError('Background resolution requires a transaction')
    if type(partition) is not int or type(uid) is not int or partition<1 or uid<1 or not reason:
        raise ValueError('Stable background partition, UID and reason required')
    from engine import background_population as native, person_ecology, resolution_controller
    day=val(c,'select current_day from world_state where id=1')
    profile=row(c,'select * from background_person_profiles where partition_id=? and local_uid=?',(partition,uid))
    link=row(c,'select status,actor_id,latent_entity_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))
    if link is not None and link['actor_id'] is not None:
        actor=link['actor_id']
        if not row(c,"select 1 from actors where id=? and status not in ('dead','deceased')",(actor,)):
            raise ValueError('Background identity is deceased')
        reconcile_native_identities(c)
        verify_native_identity_links(c)
        return actor
    _,state=native.load_partition(c,partition)
    if uid>state.uid.size:
        if not background_uid_alive(c,partition,uid):
            raise ValueError('Implicit background identity is not living and allocated')
        raise NotImplementedError('Implicit identity requires a persistent native materialisation provider')
    if not state.snapshot(uid)['alive'] or (profile is not None and profile['status']!='background') or (link and link['status'] in ('dead','retired')):
        raise ValueError('Background identity is not living and available')
    # Unprofiled sample identities and adolescents use Caerness's other
    # native resolution ladder. PERSONECO01's direct resolver writes an
    # invalid adolescent stage in this pin; latent resolution uses youth.
    age=None if profile is None else (day-int(profile['birth_day']))//365
    latent_id=link['latent_entity_id'] if link else None
    if latent_id is None and (profile is None or 13<=age<18):
        latent_id=native.promote_identity_to_latent(c,partition,uid,reason=reason,
            archetype=None if profile is None else f"resolved_{profile['occupation_domain']}")
        if profile is not None:
            # The pre-existing richer profile, not a new random draw, owns
            # these known facts. Project them to the native latent resolver.
            constraints=json.loads(val(c,'select constraints_json from latent_entities where id=?',(latent_id,)))
            constraints.update(name=person_ecology._unique_actor_name(c,profile),birth_day=profile['birth_day'],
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
        with patch.object(person_ecology,'find_background_candidate',return_value=profile):
            actor=person_ecology.resolve_background_person(c,reason=reason,demand_kind='causal_resolution')
        if actor is None:raise ValueError('Native background resolution failed')
    link=row(c,'select actor_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))
    if link is None or link['actor_id']!=actor:
        raise ValueError('Native materialisation did not preserve permanent background identity')
    duplicates=val(c,'select count(*) from background_population_identity_links where actor_id=?',(actor,))
    if duplicates!=1:raise ValueError('Native actor has multiple background identities')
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
create table if not exists sched_group_subsets(
    cohort integer not null references sched_population_groups(cohort),
    payload text not null, count integer not null check(count>0),
    observed_tick integer not null, primary key(cohort,payload));
create table if not exists sched_group_identities(
    cohort integer not null references sched_population_groups(cohort),
    uid integer not null check(uid>0),
    actor integer unique references actors(id),
    retired integer not null default 0 check(retired in (0,1)),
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
    origin text not null check(origin in ('native','background','cohort')),
    partition_id integer not null,
    uid integer not null check(uid>0),
    unique(origin,partition_id,uid));
create table if not exists sched_background_uid_ranges(
    partition_id integer not null references background_population_partitions(id),
    first_uid integer not null check(first_uid>0),
    last_uid integer not null check(last_uid>=first_uid),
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
    cohort=c.execute("""insert into cohorts(name,cohort_type,location_id,start_day,population_estimate,status)
        values(?,'ecological_population',?,?,?,'active')""",(name,location,day,population)).lastrowid
    c.execute("""insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
        values(?,?,?,?,?,?)""",(cohort,model,cadence_ticks,tick+cadence_ticks,birth_ppm,death_ppm))
    initial=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(model,)))
    allocate_group_identities(c,cohort,population)
    store_execution_subsets(c,cohort,[(population,{'needs':initial})],tick)
    store_identified_group_execution(c,cohort,[([(1,population)],{'needs':initial})],tick)
    return cohort


def allocate_group_identities(c,cohort,count):
    """Allocate permanent local UIDs in the native cohort namespace."""
    if not c.in_transaction or type(count) is not int or count<0:
        raise ValueError('Identity allocation requires a transaction and nonnegative count')
    first=1+val(c,'select coalesce(max(uid),0) from sched_group_identities where cohort=?',(cohort,))
    c.executemany('insert into sched_group_identities(cohort,uid) values(?,?)',
        ((cohort,uid) for uid in range(first,first+count)))


def reconcile_group_identities(c,cohort,births,deaths):
    """Retire existing unresolved identities before allocating newborns."""
    victims=c.execute("""select uid from sched_group_identities
        where cohort=? and actor is null and retired=0 order by uid limit ?""",(cohort,deaths)).fetchall()
    if len(victims)!=deaths:raise ValueError('Insufficient living unresolved identities')
    c.executemany('update sched_group_identities set retired=1 where cohort=? and uid=?',
        ((cohort,uid) for uid, in victims))
    allocate_group_identities(c,cohort,births)


def verify_group_identities(c,cohort):
    view=group_view(c,cohort)
    living=val(c,'select count(*) from sched_group_identities where cohort=? and retired=0',(cohort,))
    unresolved=val(c,'select count(*) from sched_group_identities where cohort=? and retired=0 and actor is null',(cohort,))
    if living!=view['population_estimate'] or unresolved!=view['anonymous']:
        raise ValueError('Permanent identity census mismatch')


def group_view(c,cohort):
    """Read-only administrative census; promoted actors own their own locations."""
    group=row(c,"""select c.id,c.name,c.location_id,c.population_estimate,c.status,g.model,g.next_tick
        from cohorts c join sched_population_groups g on g.cohort=c.id where c.id=?""",(cohort,))
    if group is None:raise ValueError('Unknown ecological cohort')
    members=val(c,"select count(*) from cohort_memberships where cohort_id=? and membership_status='member'",(cohort,))
    if members>group['population_estimate']:raise ValueError('Resolved members exceed native population')
    # Both identified representations are included in the native count.
    # Neither can be sampled a second time by anonymous mortality.
    aggregate=val(c,"""select count(*) from cohort_memberships m
        join sched_actor_detail d on d.actor=m.actor_id
        where m.cohort_id=? and m.membership_status='member' and d.mode='aggregate'""",(cohort,)) if schema_installed(c,'sched_actor_detail') else 0
    return dict(group)|{'resolved':members,'identified_aggregate':aggregate,'identified_detailed':members-aggregate,
        'anonymous':group['population_estimate']-members}


def reconcile_group_deaths(c,day):
    """A detailed actor's native death is accounted once, never sampled again."""
    dead=c.execute("""select m.cohort_id,m.actor_id from cohort_memberships m
        join sched_population_groups g on g.cohort=m.cohort_id join actors a on a.id=m.actor_id
        left join actor_life_profiles p on p.actor_id=a.id
        where m.membership_status='member' and (a.status in ('dead','deceased') or p.life_status='deceased')
        order by m.cohort_id,m.actor_id""").fetchall()
    for cohort,actor in dead:
        c.execute('update sched_group_identities set retired=1 where cohort=? and actor=?',(cohort,actor))
        c.execute("""update cohort_memberships set membership_status='former',left_day=?
            where cohort_id=? and actor_id=?""",(day,cohort,actor))
        c.execute("""update cohorts set population_estimate=population_estimate-1,
            status=case when population_estimate=1 then 'dissolved' else status end
            where id=?""",(cohort,))


def advance_groups(c,tick):
    """One aggregate event per due cohort, stable (due, ID) order.

    Integer residuals are persisted so splitting a review window or reopening
    does not introduce a process-dependent random draw. Only anonymous
    members participate in aggregate births/deaths. Results and allocations
    remain in the same transaction as the common frontier.
    """
    if not schema_installed(c,'sched_population_groups') or not row(c,'select 1 from sched_population_groups limit 1'):return
    reconcile_group_deaths(c,tick//48)
    for g in c.execute("""select g.* from sched_population_groups g join cohorts c on c.id=g.cohort
            where c.status='active' and g.next_tick<=? order by g.next_tick,g.cohort""",(tick,)).fetchall():
        if g['next_tick']!=tick:raise ValueError('Overdue ecological population event')
        cohort=g['cohort'];view=group_view(c,cohort);n=view['anonymous']
        births,bc=divmod(n*g['birth_ppm']+g['birth_carry'],1000000)
        deaths,dc=divmod(n*g['death_ppm']+g['death_carry'],1000000)
        if deaths>n:raise ValueError('Population mortality exceeds anonymous members')
        subsets=None
        if schema_installed(c,'sched_group_subsets') and row(c,'select 1 from sched_group_subsets where cohort=?',(cohort,)):
            states,frontier=load_execution_subsets(c,cohort)
            if frontier!=tick:raise ValueError('Demographic subset frontier mismatch')
            newborn=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(g['model'],)))
            identified,identity_tick=load_identified_group_execution(c,cohort)
            if identity_tick!=tick:raise ValueError('Demographic identity frontier mismatch')
            victims={uid for uid, in c.execute('select uid from sched_group_identities where cohort=? and actor is null and retired=0 order by uid limit ?',(cohort,deaths))}
            subsets=[]
            for intervals,state in identified:
                for uid in sorted(victims):
                    if any(a<=uid<=b for a,b in intervals):
                        intervals=extract_identity_interval_member(intervals,uid)
                if intervals:subsets.append((intervals,state))
            if births:
                first=1+val(c,'select coalesce(max(uid),0) from sched_group_identities where cohort=?',(cohort,))
                subsets.append(([(first,first+births-1)],{'needs':newborn}))
        reconcile_group_identities(c,cohort,births,deaths)
        after=view['population_estimate']+births-deaths
        if n+births-deaths==0:bc=dc=0
        c.execute("update cohorts set population_estimate=?,status=? where id=?",(after,'active' if after else 'dissolved',cohort))
        c.execute("""update sched_population_groups set next_tick=?,birth_carry=?,death_carry=? where cohort=?""",
            (tick+g['cadence_ticks'],bc,dc,cohort))
        c.execute('insert into sched_group_reviews values(?,?,?,?,?)',(cohort,tick,n,births,deaths))
        if subsets is not None:
            store_identified_group_execution(c,cohort,subsets,tick)
            store_execution_subsets(c,cohort,[(sum(b-a+1 for a,b in members),state) for members,state in subsets],tick)
        verify_group_identities(c,cohort)


def load_physiological_subsets(c,cohort):
    """Read counted states, validating against the native anonymous denominator."""
    records=c.execute('select count,payload,observed_tick from sched_group_subsets where cohort=? order by payload',(cohort,)).fetchall()
    if not records:raise ValueError('No counted physiological states')
    if len({r[2] for r in records})!=1:raise ValueError('Subset frontier mismatch')
    states=[(r[0],json.loads(r[1])) for r in records]
    if sum(n for n,_ in states)!=group_view(c,cohort)['anonymous']:
        raise ValueError('Subset headcount differs from native population')
    return states,records[0][2]


def store_physiological_subsets(c,cohort,states,tick):
    """Atomically replace a partition, never altering native population."""
    if not c.in_transaction:raise ValueError('Subset replacement requires a transaction')
    states=partition_physiology(states,0,lambda needs:None)
    if sum(n for n,_ in states)!=group_view(c,cohort)['anonymous']:
        raise ValueError('Subset headcount differs from native population')
    c.execute('savepoint physiological_subsets')
    try:
        c.execute('delete from sched_group_subsets where cohort=?',(cohort,))
        c.executemany('insert into sched_group_subsets(cohort,payload,count,observed_tick) values(?,?,?,?)',
            [(cohort,dump(needs),count,tick) for count,needs in states])
    except BaseException:
        c.execute('rollback to physiological_subsets')
        c.execute('release physiological_subsets')
        raise
    c.execute('release physiological_subsets')


def partition_physiology(states, portions, recover):
    """Pure deterministic partition of anonymous physiological states.

    Input entries are (count, needs). Feed the most hungry first, with
    canonical state as the tie-breaker. Equal resulting states merge.
    No native population or inventory is changed by this projection.
    """
    if type(portions) is not int or portions<0:raise ValueError('Nonnegative whole portions required')
    merged={}
    for count,needs in states:
        if type(count) is not int or count<=0:raise ValueError('Positive subset count required')
        key=dump(needs)
        merged[key]=merged.get(key,0)+count
    total=sum(merged.values())
    if portions>total:raise ValueError('Portions exceed anonymous population')
    result={}
    def add(count,needs):
        if count:
            key=dump(needs)
            result[key]=result.get(key,0)+count
    remaining=portions
    for key,count in sorted(merged.items(),key=lambda pair:(-json.loads(pair[0]).get('hunger',0),pair[0])):
        needs=json.loads(key)
        fed=min(count,remaining)
        remaining-=fed
        add(count-fed,needs)
        if fed:
            recovered=json.loads(key)
            recover(recovered)
            add(fed,recovered)
    return [(count,json.loads(key)) for key,count in sorted(result.items())]


def extract_physiological_member(states,ordinal=1):
    """Remove one member from a canonical counted partition.

    Ordinal is relative to the current anonymous partition, not a native
    actor identifier. Return an independent needs record and survivors.
    """
    if type(ordinal) is not int or ordinal<1:raise ValueError('Positive subset ordinal required')
    states=partition_physiology(states,0,lambda needs:None)
    if ordinal>sum(n for n,_ in states):raise ValueError('Subset ordinal exceeds anonymous population')
    survivors=[]
    selected=None
    for count,needs in states:
        if selected is None and ordinal<=count:
            selected=json.loads(dump(needs))
            count-=1
        elif selected is None:
            ordinal-=count
        if count:survivors.append((count,needs))
    return selected,survivors


def reconcile_physiological_subsets(states,births,deaths,newborn_needs):
    """Distribute native demographic deltas without introducing mortality draws.

    Allocate deaths proportionally using largest remainders and canonical
    state ordering for ties. Newborns enter their explicitly supplied state.
    """
    if any(type(n) is not int or n<0 for n in (births,deaths)):
        raise ValueError('Nonnegative integer demographic deltas required')
    states=partition_physiology(states,0,lambda needs:None)
    total=sum(n for n,_ in states)
    if deaths>total:raise ValueError('Deaths exceed anonymous population')
    allocations=[divmod(n*deaths,total) for n,_ in states] if total else []
    removed=[q for q,_ in allocations]
    remaining=deaths-sum(removed)
    for i in sorted(range(len(states)),key=lambda i:(-allocations[i][1],dump(states[i][1])))[:remaining]:
        removed[i]+=1
    survivors=[(n-removed[i],needs) for i,(n,needs) in enumerate(states) if n>removed[i]]
    if births:survivors.append((births,newborn_needs))
    return partition_physiology(survivors,0,lambda needs:None)


def load_execution_subsets(c,cohort):
    """Read complete execution states from the existing counted partition."""
    states,tick=load_physiological_subsets(c,cohort)
    return merge_execution_subsets(states),tick


def store_execution_subsets(c,cohort,states,tick):
    """Persist full equivalence keys using the common transactional storage."""
    store_physiological_subsets(c,cohort,merge_execution_subsets(states),tick)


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


def reconcile_execution_subsets(states,births,deaths,newborn_state):
    """Apply native demographic deltas without losing survivor execution state."""
    states=merge_execution_subsets(states)
    if any(type(n) is not int or n<0 for n in (births,deaths)):
        raise ValueError('Nonnegative integer demographic deltas required')
    total=sum(n for n,_ in states)
    if deaths>total:raise ValueError('Deaths exceed anonymous population')
    allocations=[divmod(n*deaths,total) for n,_ in states] if total else []
    removed=[q for q,_ in allocations]
    remaining=deaths-sum(removed)
    for i in sorted(range(len(states)),key=lambda i:(-allocations[i][1],dump(states[i][1])))[:remaining]:
        removed[i]+=1
    result=[(n-removed[i],state) for i,(n,state) in enumerate(states) if n>removed[i]]
    if births:result.append((births,newborn_state))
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
    intervals=merge_identity_intervals([interval for members,_ in subsets for interval in members])
    expected=merge_identity_intervals([(uid,uid) for uid, in c.execute(
        'select uid from sched_group_identities where cohort=? and retired=0 and actor is null order by uid',(cohort,))])
    if intervals!=expected:raise ValueError('Execution membership differs from permanent identity census')
    c.execute('savepoint identified_execution')
    try:
        c.execute('delete from sched_group_execution_membership where cohort=?',(cohort,))
        c.executemany('insert into sched_group_execution_membership values(?,?,?,?,?)',
            [(cohort,dump(state),first,last,tick) for members,state in subsets for first,last in members])
    except BaseException:
        c.execute('rollback to identified_execution')
        c.execute('release identified_execution')
        raise
    c.execute('release identified_execution')


def load_identified_group_execution(c,cohort):
    rows=c.execute('select payload,first_uid,last_uid,observed_tick from sched_group_execution_membership where cohort=? order by first_uid',(cohort,)).fetchall()
    ticks={r[3] for r in rows}
    if len(ticks)>1:raise ValueError('Execution membership has inconsistent frontiers')
    return merge_identified_execution_subsets([([(first,last)],json.loads(payload)) for payload,first,last,_ in rows]),next(iter(ticks),None)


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


def extract_execution_member(states,ordinal=1):
    """Transfer a complete execution record without duplicating a member."""
    states=merge_execution_subsets(states)
    if type(ordinal) is not int or not 1<=ordinal<=sum(n for n,_ in states):
        raise ValueError('Invalid anonymous execution ordinal')
    result=[]
    selected=None
    for count,state in states:
        if selected is None and ordinal<=count:
            selected=json.loads(dump(state))
            count-=1
        elif selected is None:ordinal-=count
        if count:result.append((count,state))
    return selected,result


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


def advance_execution_subsets(states,before,after,awake,sleep,awake_scale=1,sleep_scale=1):
    """Advance independent running activities without erasing execution state."""
    if after<=before:raise ValueError('Execution subset requires a forward frontier')
    result=[]
    for count,state in merge_execution_subsets(states):
        activity=state.get('activity')
        if activity and activity['due_tick']<after:
            raise ValueError('Activity completion must be processed at its frontier')
        sleeping=bool(activity and activity['kind']=='sleep' and activity['started_tick']<=before)
        hours=(after-before)/2*(sleep_scale if sleeping else awake_scale)
        state['needs']=advance_physiological_subsets([(count,state['needs'])],hours,sleep if sleeping else awake)[0][1]
        result.append((count,state))
    return merge_execution_subsets(result)


def advance_physiological_subsets(states,hours,kernel):
    """Apply the same biological kernel once per equivalent counted state."""
    if hours<0:raise ValueError('Cannot advance physiology backwards')
    states=partition_physiology(states,0,lambda needs:None)
    updated=[]
    for count,needs in states:
        enabled=set(needs)
        mind={'needs':needs}
        kernel(mind,hours)
        updated.append((count,{k:v for k,v in mind['needs'].items() if k in enabled}))
    return partition_physiology(updated,0,lambda needs:None)


def advance_stored_physiological_subsets(c,cohort,before,after,hours,kernel):
    """Advance an existing counted partition on the shared frontier."""
    if after<=before:raise ValueError('Physiology requires a forward frontier')
    states,tick=load_physiological_subsets(c,cohort)
    if tick!=before:raise ValueError('Subset physiology frontier mismatch')
    store_physiological_subsets(c,cohort,advance_physiological_subsets(states,hours,kernel),after)


def advance_group_needs(c,before,after,awake,sleep):
    """Advance anonymous physiology with the same awake kernel as identified minds."""
    if not schema_installed(c,'sched_group_subsets'):return
    for cohort,model,scale,sleep_scale in c.execute("""select g.cohort,g.model,b.awake_scale,b.sleep_scale
        from sched_population_groups g join sched_biology b on b.id=g.model
        join cohorts x on x.id=g.cohort where x.status='active' order by g.cohort""").fetchall():
        if not group_view(c,cohort)['anonymous']:continue
        states,frontier=load_execution_subsets(c,cohort)
        if frontier!=before:raise ValueError('Subset physiology frontier mismatch')
        updated=advance_execution_subsets(states,before,after,awake,sleep,scale,sleep_scale)
        if schema_installed(c,'sched_group_execution_membership'):
            identified,identity_tick=load_identified_group_execution(c,cohort)
            projected=merge_execution_subsets([(sum(last-first+1 for first,last in intervals),state)
                for intervals,state in identified])
            if identity_tick==before and projected==states:
                transformed=transform_identified_execution_subsets(identified,
                    lambda count,state:advance_execution_subsets([(count,state)],before,after,awake,sleep,scale,sleep_scale))
                store_identified_group_execution(c,cohort,transformed,after)
        store_execution_subsets(c,cohort,updated,after)


def resolve_group_member(scheduler,c,cohort,ordinal):
    """Reveal one anonymous member, then retain its native actor identity.

    UIDs are allocated at population creation or birth, never at resolution.
    Counted execution states still require explicit identity membership. This function does not grant food,
    knowledge, abilities, or an independent clock.
    """
    if not c.in_transaction:raise ValueError('Group resolution requires a transaction')
    if type(ordinal) is not int or ordinal<1:raise ValueError('Positive member ordinal required')
    view=group_view(c,cohort)
    role=f'resolved:{ordinal}'
    old=row(c,'select actor_id from cohort_memberships where cohort_id=? and role=? order by actor_id',(cohort,role))
    if old:
        identity=row(c,'select actor,retired from sched_group_identities where cohort=? and uid=?',(cohort,ordinal))
        if identity is None or identity['actor']!=old[0]:raise ValueError('Cohort identity link mismatch')
        if identity['retired'] or not row(c,"select 1 from actors where id=? and status not in ('dead','deceased')",(old[0],)):
            raise ValueError('Group identity is deceased')
        return old[0]
    tick=val(c,'select tick from explore_clock')
    reconcile_group_deaths(c,tick//48)
    view=group_view(c,cohort)
    if view['status']!='active' or view['anonymous']<1:raise ValueError('No remaining anonymous member')
    identity=row(c,'select actor,retired from sched_group_identities where cohort=? and uid=?',(cohort,ordinal))
    if identity is None or identity['retired']:raise ValueError('Unknown or retired group identity')
    if identity['actor'] is not None:return identity['actor']
    partition=None
    if schema_installed(c,'sched_group_subsets') and row(c,'select 1 from sched_group_subsets where cohort=?',(cohort,)):
        states,frontier=load_execution_subsets(c,cohort)
        if frontier!=tick:raise ValueError('Resolution requires current subset physiology')
        identified,identity_tick=load_identified_group_execution(c,cohort)
        if identity_tick!=tick:raise ValueError('Resolution requires current identity membership')
        partition=extract_identified_execution_member(identified,ordinal)
    model=view['model']
    name=f"{view['name']} [{cohort}:{ordinal}]"
    actor=c.execute("""insert into actors(name,actor_type,subtype,home_location_id,current_location_id,status)
        values(?,'character',?,?,?,'active')""",(name,model,view['location_id'],view['location_id'])).lastrowid
    c.execute("""insert into cohort_memberships(cohort_id,actor_id,role,joined_day,membership_status)
        values(?,?,?,?,'member')""",(cohort,actor,role,tick//48))
    c.execute('update sched_group_identities set actor=? where cohort=? and uid=?',(actor,cohort,ordinal))
    verify_group_identities(c,cohort)
    reconcile_native_identities(c)
    initial=dict(c.execute('select need,initial_value from sched_biology_needs where model=? order by need',(model,)))
    if partition is not None:
        selected,survivors=partition
        initial=selected['needs']
        store_identified_group_execution(c,cohort,survivors,tick)
        store_execution_subsets(c,cohort,[(sum(b-a+1 for a,b in members),state) for members,state in survivors],tick)
    scheduler.bind_biology(c,actor,model,initial_needs=initial)
    scheduler.refresh_roster(c)
    if partition is not None:scheduler.inherit_subset_execution(c,cohort,actor,selected)
    return actor
