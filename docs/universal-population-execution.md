# Universal population execution — primary architectural priority

An individual is a population of one. This supersedes the objective of completing separate counted/individual ownership transfers. Caerness remains authoritative; reuse upstream implementations before adding custom logic.

## Invariants

- Permanent identity, one clock, one decision and activity lifecycle for every character, including humans, animals, monsters and externally controlled characters.
- Population size affects batching only, not behavioral rules. Batch only when equivalent to ordered singleton execution, including resource contention and identity-keyed randomness.
- Share state losslessly; split before divergent effects and merge only equivalent state. Preserve identity-specific knowledge, relationships, possessions, instructions and activity progress.
- No execution ownership transfer in the target architecture. Observation detail is independent of execution.
- Deterministic replay and rollback must preserve authoritative outcomes across batching choices.

## Implementation order

1. Audit Caerness native agency, decisions, lifecycle and process scheduling; identify reusable singleton execution primitives.
2. Consolidate runtime.py activity selection and settlement: complete_actor_activity, complete_basic_activity, finish_subset_activity, schedule_subset_activities and settle_activity_frontier. Use a common identity-based execution contract; eliminate duplicate behavioral dispatch rather than adding more counted-specific handlers.
3. Route all participants through the common scheduler, initially allowing singleton fallback for any non-equivalent batch. Preserve permanent ordering and effect receipts.
4. Consolidate population.py state representation and identity membership. Replace resolve_group_member and runtime materialise/dematerialise ownership transitions with lossless state splitting/merging. Keep native actor linkage and authoritative state; remove execution_owner only after all consumers are migrated.
5. Reuse native Caerness lifecycle, presence and resource effects; remove obsolete duplicate paths and schema. No backwards compatibility layer required.
6. Add differential tests comparing singleton and compressed execution, mixed species, external instructions, active activities, scarce resources, mortality, split/merge, rollback and replay. Run GitHub CI before claiming completion.

Do not introduce another authoritative engine or parallel scheduler. Defer additional upstream integrations until these invariants hold. This document specifies the target, not a claim that it is implemented.

## Current implementation boundary

- Native autonomous scheduling uses a correctness-first singleton fallback for counted cohort members; that is not yet lossless compressed execution. Do not claim behavioural equivalence from pure-kernel tests alone.
- Individual and collective instruction admission uses the same validation and normalized request fields. Equal-priority requests are ordered by their original request identities, not projection-specific member receipt IDs. New and inherited native activities use the same persisted activity record writer.
- Next gate: carry every supported running activity and its complete decision/effect context across representation changes, then exercise real native execution with different population partitions and compare identity-level outcomes. Do not add a specialist counted action engine.
