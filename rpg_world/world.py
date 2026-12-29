"""Native population, settlement and political changes on the campaign database.

External models may supply inputs, but their standalone clocks and populations
are never installed as alternate authoritative state.
"""
from __future__ import annotations
import math
from .state import val


def transfer_population(c, population, source, target, amount, *, reason, external_id):
    """Apply a native movement and verify both sides, not merely the total."""
    if not c.in_transaction:
        raise ValueError('Population movement requires an active transaction')
    if source == target or not math.isfinite(amount) or amount <= 0:
        raise ValueError('Invalid population movement')
    def counts():
        return [val(c, 'select population_estimate from background_population_sources where id=?', (i,))
                for i in (source, target)]
    before = counts()
    if amount > before[0]:
        raise ValueError('Insufficient source population')
    movement = population.transfer_population(c, source, target, amount, reason=reason,
                                               metadata={'external_id': external_id})
    after = counts()
    expected = (before[0]-amount, before[1]+amount)
    if not all(math.isclose(x,y,rel_tol=0,abs_tol=1e-6) for x,y in zip(after,expected)):
        raise AssertionError('Native population movement did not conserve the requested allocation')
    return dict(source_ids=[source,target], before=before, after=after, movement=movement,external_id=external_id)


def import_external_buildings(c, civilian_life, location, world_seed, buildings):
    """Register an explicit external layout in native settlement records."""
    if not c.in_transaction:
        raise ValueError('Building import requires an active transaction')
    ids = [civilian_life.create_building(c,b['name'],'other',location_id=location,
           metadata={'external_world_seed':world_seed,'external_building_index':i,'original':b})
           for i,b in enumerate(buildings)]
    if len(set(ids)) != len(ids):
        raise AssertionError('Duplicate native building IDs')
    return ids


def register_instability_pressure(c, politics, polity, pressure, *, rate_scale=20,
                                  threshold=10, cadence_days=30, notes='External pressure projection'):
    """Schedule native political change; do not advance a second world clock."""
    if not c.in_transaction:
        raise ValueError('Political process requires an active transaction')
    if not all(math.isfinite(x) and x >= 0 for x in (pressure,rate_scale)):
        raise ValueError('Invalid instability pressure')
    rate = -rate_scale*pressure
    politics.add_political_process(c,polity,'stability',rate_per_30_days=rate,
                                   threshold=threshold,cadence_days=cadence_days,notes=notes)
    return rate


def register_site_layout(c,parent,name,raw):
    """Register exact layout bytes in the native location registry, caller commits."""
    site=c.execute('insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)',
                   (name,'site',parent,raw)).lastrowid
    assert val(c,'select notes from locations where id=?',(site,))==raw
    return site

def file_entitlement_case(c,law,claim,*,location,claimant,respondent,amount,claim_text):
    """Register a disputed item assessment as evidence, not a finding of guilt."""
    if not isinstance(claim['latent_claim_violation'],bool):raise AssertionError('Entitlement flag must be boolean')
    case=law.file_case(c,location_id=location,matter_kind='property',claim_text=claim_text,
                       claimant_enterprise_id=claimant,respondent_enterprise_id=respondent,amount_claimed=amount)
    law.add_case_evidence(c,case,'provenance','Item entitlement assessment',
                          strength=100 if claim['latent_claim_violation'] else 25,metadata=claim)
    return case
