"""Resolution handoff for Caerness's existing population owners.

Aggregate age cohorts retain headcount authority. A sampled UID can resolve
to one actor without creating another person. Resolved slots are archival;
native actor life state alone determines subsequent survival.
"""
from unittest.mock import patch
from .state import row, val, schema_installed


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
        if uid in resolved:raise ValueError('Duplicate background resolution')
        slot=int(uid)-1
        state.snapshot(uid)  # validate the native UID rather than guessing a slot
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
    if profile is None:raise ValueError('Unknown background identity')
    link=row(c,'select status,actor_id,latent_entity_id from background_population_identity_links where partition_id=? and local_uid=?',(partition,uid))
    if link is not None and link['actor_id'] is not None:
        actor=link['actor_id']
        if not row(c,"select 1 from actors where id=? and status not in ('dead','deceased')",(actor,)):
            raise ValueError('Background identity is deceased')
        return actor
    _,state=native.load_partition(c,partition)
    if not state.snapshot(uid)['alive'] or profile['status']!='background' or (link and link['status'] in ('dead','retired')):
        raise ValueError('Background identity is not living and available')
    if link and link['latent_entity_id'] is not None:
        latent=row(c,"select * from latent_entities where id=? and status in ('latent','partially_crystallized')",(link['latent_entity_id'],))
        if latent is None:raise ValueError('Background identity has an inconsistent latent link')
        actor=resolution_controller._materialize_latent_person(c,latent,day,0.0,{'causal_resolution':1.0})
        if actor is None:raise ValueError('Native latent identity is not an individual')
    else:
        # The upstream resolver accepts a ranked candidate rather than a UID.
        # Supply exactly the validated native profile to the existing mutation
        # path; no copied person generator or alternate identity store.
        age=(day-int(profile['birth_day']))//365
        if 13<=age<18:raise ValueError('Pinned native person resolver has no valid adolescent life stage')
        with patch.object(person_ecology,'find_background_candidate',return_value=profile):
            actor=person_ecology.resolve_background_person(c,reason=reason,demand_kind='causal_resolution')
        if actor is None:raise ValueError('Native background resolution failed')
    reconcile_partition(c,partition,day)
    return actor
