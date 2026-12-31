"""Composition of native actors; no second actor or population registry.

Social membership remains in Caerness institution_memberships. Computational
population backing refers to the existing native cohort and does not confer
biological execution ownership.
"""
from .state import row, schema_installed

ACTOR_COMPOSITION_SCHEMA = """
create table if not exists sched_actor_population_backing(
    actor integer primary key references actors(id) on delete cascade,
    cohort integer not null unique references cohorts(id) on delete restrict
);
"""


def bind_population_actor(c, actor, cohort):
    """Bind an existing native actor to an existing cohort, without copying counts."""
    if not c.in_transaction:
        raise ValueError('Population binding requires a transaction')
    if not row(c, 'select 1 from actors where id=?', (actor,)):
        raise ValueError('Unknown native actor')
    if not row(c, 'select 1 from cohorts where id=?', (cohort,)):
        raise ValueError('Unknown native cohort')
    if schema_installed(c, 'sched_roster') and row(c, 'select 1 from sched_roster where actor=?', (actor,)):
        raise ValueError('Population backing cannot duplicate an enrolled biological actor')
    if not schema_installed(c, 'sched_population_groups') or not row(c, 'select 1 from sched_population_groups where cohort=?', (cohort,)):
        raise ValueError('Population backing requires an enrolled cohort')
    existing = row(c, 'select cohort from sched_actor_population_backing where actor=?', (actor,))
    if existing is not None:
        if existing[0] != cohort:
            raise ValueError('Actor already has population backing')
        return
    c.execute('insert into sched_actor_population_backing values(?,?)', (actor, cohort))


def actor_composition(c, actor):
    """Read native actor composition without expanding counted identities."""
    native = row(c, 'select actor_type from actors where id=?', (actor,))
    if native is None:
        raise ValueError('Unknown native actor')
    backing = row(c, """select b.cohort,p.population_estimate
        from sched_actor_population_backing b join cohorts p on p.id=b.cohort
        where b.actor=?""", (actor,)) if schema_installed(c, 'sched_actor_population_backing') else None
    members = tuple(x[0] for x in c.execute("""select distinct member_actor_id
        from institution_memberships where institution_actor_id=? and status='active'
        order by member_actor_id""", (actor,)))
    memberships = tuple(x[0] for x in c.execute("""select distinct institution_actor_id
        from institution_memberships where member_actor_id=? and status='active'
        order by institution_actor_id""", (actor,)))
    return {'actor': actor, 'native_type': native[0],
            'cohort': backing[0] if backing else None,
            'population_count': backing[1] if backing else (1 if native[0]=='character' else None),
            'social_members': members, 'social_memberships': memberships}


def state_subject(c, actor, scope, member=None):
    """Resolve explicit native state subjects; never infer biological ownership."""
    composition = actor_composition(c, actor)
    if scope == 'collective' and member is None:
        return actor
    if scope == 'personal' and member is None and composition['cohort'] is None and composition['native_type']=='character':
        return actor
    if scope == 'per_member' and member in composition['social_members']:
        return member
    raise ValueError('State scope requires an explicit valid native subject')


def validate_actor_composition(c):
    if not schema_installed(c, 'sched_actor_population_backing'):
        return
    if row(c, """select b.actor from sched_actor_population_backing b
        left join actors a on a.id=b.actor left join cohorts p on p.id=b.cohort
        where a.id is null or p.id is null limit 1"""):
        raise ValueError('Invalid native actor population backing')


def actor_execution_participants(c, actor, *, participants=None):
    """Resolve native actor targets to existing owners, never to new identities.

    A population backing selects its entire permanent cohort namespace,
    including promoted members. Social membership alone grants no ownership.
    A caller resolving multiple targets may reuse one inventory snapshot.
    """
    from .population import universal_execution_participants
    if not row(c, 'select 1 from actors where id=?', (actor,)):
        raise ValueError('Unknown native actor')
    backing = row(c, 'select cohort from sched_actor_population_backing where actor=?',
                  (actor,)) if schema_installed(c, 'sched_actor_population_backing') else None
    inventory = universal_execution_participants(c) if participants is None else participants
    if backing is not None:
        return tuple(p for p in inventory if p.origin == 'cohort' and p.partition == backing[0])
    return tuple(p for p in inventory if p.representation == 'actor' and p.handle == actor)


def actor_execution_targets(c, actors):
    """Resolve multiple native targets as a union of existing execution owners.

    Selecting both a cohort actor and a promoted member must not execute that
    member twice. No UID interval is expanded.
    """
    from .population import universal_execution_participants, validate_execution_ownership
    inventory = universal_execution_participants(c)
    selected = {}
    for actor in sorted(set(actors)):
        for p in actor_execution_participants(c, actor, participants=inventory):
            key = (p.origin, p.partition, p.intervals, p.representation, p.handle)
            selected[key] = p
    result = tuple(selected[k] for k in sorted(selected))
    validate_execution_ownership(result)
    return result


def actor_execution_count(c, actor, *, participants=None):
    """Count actual enrolled living participants, not social memberships."""
    return sum(last-first+1
               for p in actor_execution_participants(c, actor, participants=participants)
               for first,last in p.intervals)


def bound_execution_inventory(c):
    """Resolve all bound population targets once against authoritative owners.

    Return None when no bindings exist, preserving the ordinary scheduler's
    cost for worlds that have not adopted native population targets.
    """
    if not schema_installed(c, 'sched_actor_population_backing'):
        return None
    bindings = c.execute('select actor,cohort from sched_actor_population_backing order by actor').fetchall()
    if not bindings:
        return None
    from .population import universal_execution_participants
    inventory = universal_execution_participants(c)
    by_cohort = {}
    individual_handles = set()
    for p in inventory:
        if p.origin == 'cohort':
            by_cohort.setdefault(p.partition, []).append(p)
        if p.representation == 'actor':
            individual_handles.add(p.handle)
    for actor, cohort in bindings:
        if actor in individual_handles:
            raise ValueError('Population actor also owns an independent biological identity')
        if not row(c, 'select 1 from sched_population_groups where cohort=?', (cohort,)):
            raise ValueError('Population actor lost its enrolled cohort')
        expected = row(c, 'select count(*) from sched_group_identities where cohort=? and retired=0', (cohort,))[0]
        actual = sum(hi-lo+1 for p in by_cohort.get(cohort, ()) for lo,hi in p.intervals)
        if actual != expected:
            raise ValueError('Native population actor execution coverage mismatch')
    return inventory


def frontier_actor_keys(c):
    """Reuse existing permanent identity keys for the native frontier.

    For bound worlds validate ownership against the same inventory used by
    actor target resolution, without expanding counted intervals.
    """
    inventory = bound_execution_inventory(c)
    if inventory is not None:
        return {p.handle:(p.origin,p.partition,p.intervals[0][0])
                for p in inventory if p.representation == 'actor'}
    if not schema_installed(c, 'sched_native_identities'):
        return {}
    return {actor:(origin,partition,uid) for actor,origin,partition,uid in c.execute(
        'select actor,origin,partition_id,uid from sched_native_identities')}


def population_actor_for_cohort(c, cohort):
    """Read the native address of an enrolled population, if assigned."""
    if not schema_installed(c, 'sched_actor_population_backing'):
        return None
    result = row(c, 'select actor from sched_actor_population_backing where cohort=?', (cohort,))
    return result[0] if result else None


def ensure_population_actor(c, cohort):
    """Assign a stable native collective address without creating a biological member."""
    if not c.in_transaction:
        raise ValueError('Population actor creation requires a transaction')
    existing = population_actor_for_cohort(c, cohort)
    if existing is not None:
        return existing
    from .population import group_view
    view = group_view(c, cohort)
    if not schema_installed(c, 'sched_actor_population_backing'):
        c.execute(ACTOR_COMPOSITION_SCHEMA.strip().rstrip(';'))
    name = f"Population cohort {cohort}: {view['name']}"
    while row(c, 'select 1 from actors where name=?', (name,)):
        name += ' [population]'
    c.execute('savepoint native_population_actor')
    try:
        cursor = c.execute("""insert into actors(name,actor_type,subtype,home_location_id,current_location_id,status)
            values(?,'institution','population',?,?,'active')""",
            (name, view['location_id'], view['location_id']))
        actor = cursor.lastrowid
        bind_population_actor(c, actor, cohort)
        c.execute('release native_population_actor')
        return actor
    except BaseException:
        c.execute('rollback to native_population_actor')
        c.execute('release native_population_actor')
        raise


def create_population_actor(c, name, location, model, population, **rates):
    """Create a native population target using the existing cohort lifecycle."""
    if not c.in_transaction:
        raise ValueError('Population creation requires a transaction')
    from .population import create_group
    c.execute('savepoint create_native_population')
    try:
        cohort = create_group(c, name, location, model, population, **rates)
        actor = ensure_population_actor(c, cohort)
        c.execute('release create_native_population')
        return actor
    except BaseException:
        c.execute('rollback to create_native_population')
        c.execute('release create_native_population')
        raise
