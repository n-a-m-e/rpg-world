# Deferred Caerness patch register

No patches approved or introduced by this baseline. Entries are potential blockers, not proof that a patch is necessary. Verify against the pinned source and try native interfaces, configuration, composition and additive schema first. Do not use monkey patches or duplicate simulation mechanisms as substitutes. Continue independent work.

| ID | Potential blocker | Candidate source | Patch-free avenue to investigate | Status |
|---|---|---|---|---|
| PATCH-01 | Configurable native scheduler and subday coordination | simulation.py, process_registry.py | Existing registry and native process interfaces | deferred |
| PATCH-02 | Resolution-dependent review deadlines | resolution_controller.py | Preserve authoritative deadlines through existing interfaces | deferred |
| PATCH-03 | Population-capable activity participation | decisions.py, domain handlers | Native collective operations and shared participant execution | deferred |
| PATCH-04 | Representation-dependent outcome randomness | Native action and lifecycle handlers | Stable permanent native IDs and existing deterministic keys | deferred |
| PATCH-05 | Atomic permanent identity lifecycle | household_life.py, background_population.py, population_reconciliation.py | Existing lifecycle receipts and reconciliation | deferred |
| PATCH-06 | Remaining player-dependent functionality | simulation.py, player.py, embodiment.py and consumers | Leave player unset and reuse actor-independent interfaces | deferred |

For each proven blocker record exact pinned revision, function and source location, affected tracker IDs, required behaviour, alternatives attempted and evidence, smallest proposed change, regression tests and approval status. Do not implement patches until all practical patch-free migration work is exhausted and remaining blockers are reviewed.
