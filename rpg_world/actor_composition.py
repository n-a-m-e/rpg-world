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
