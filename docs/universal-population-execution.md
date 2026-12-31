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
4. Consolidate population.py state representation and identity membership. Replace resolve_group_member and runtime materialise/dematerialise ownership transitions with lossless state splitting/merging. Keep native actor linkage and authoritative state; reserve counted membership exclusively for identities without a native actor.
5. Reuse native Caerness lifecycle, presence and resource effects; remove obsolete duplicate paths and schema. No backwards compatibility layer required.
6. Add differential tests comparing singleton and compressed execution, mixed species, external instructions, active activities, scarce resources, mortality, split/merge, rollback and replay. Run GitHub CI before claiming completion.

Do not introduce another authoritative engine or parallel scheduler. Defer additional upstream integrations until these invariants hold. This document specifies the target, not a claim that it is implemented.

## Current implementation boundary

- Native autonomous scheduling uses a correctness-first singleton fallback for counted cohort members; that is not yet lossless compressed execution. Do not claim behavioural equivalence from pure-kernel tests alone.
- Individual and collective instruction admission uses the same validation and normalized request fields. Equal-priority requests are ordered by their original request identities, not projection-specific member receipt IDs. New and inherited native activities use the same persisted activity record writer.
- Activity starts, interruptions and settlements use permanent identity ordering. The counted-to-native handoff accepts the canonical running activity, preserves its opening location and original interval, and requires the saved opening decision for specialist activities. A specialist effect is settled only through the native handler, without replaying elapsed physiology.
- The redundant mutable execution-owner column is removed. A permanent identity with a native actor always uses the native roster, physiology and activity lifecycle, including aggregate detail. Unlinked identities retain exact counted intervals and are enrolled once; participant validation rejects missing or duplicate counted membership. Population-wide instructions and detail policies use the permanent census, not mutable social memberships. Direct enrolment is atomic and fails closed if its preserved execution state is incomplete.
- The counted state can preserve the complete subjective activity mind (including preferences, traits, recent decisions and other mind fields) separately from needs. It uses the same mind constructor and physiological projection as native actors. Extraction refuses unsupported top-level execution fields instead of dropping them. Pure Aevum activity-duration calculations share a cache across representations and ignore presentation-only names.
- Ecological identities reserve their eventual native actor IDs at creation or birth through Caerness's existing AUTOINCREMENT namespace. Extraction uses the reserved ID without claiming a new key; retired reservations are never reused. This makes the pinned actor-keyed random streams independent of ecological member reveal order. It does not yet guarantee equality of all world effects across different reveal timings.
- Counted activity settlement now uses the same temporal/location completion gate as individual settlement. Counted history records original start, due and closing ticks, closing needs, interruptions and per-member outcomes; inherited receipts use the native activity key and do not resettle resources or invent a completion at the extraction tick. Completed one-shot requests are derived from actual recorded effects. This is necessary for compression, but native specialist effects and learning still require native execution.
- Next gate: exercise specialist enrolment with real native decisions and effects in an integrated campaign, then compare identity-level outcomes across population partitions. The counted planner still only admits basic actions; do not add a separate specialist counted action engine.
