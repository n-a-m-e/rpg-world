# Universal population execution — primary architectural priority

**Representation independence is the highest architectural priority for RPG World.** An individual is a population of one. This supersedes the objective of completing separate counted/individual ownership transfers, and governs priorities across autonomy, action execution, determinism, feedback loops, external control and subjective knowledge. Caerness remains authoritative; reuse upstream implementations before adding custom logic.

The success criterion is unchanged: ChatGPT translates intentions into inputs and reports verified outcomes. The simulation determines what happens, regardless of which characters are observed or the level of detail used to store them.

## Invariants

- Permanent identity, one clock, one decision and activity lifecycle for every character, including humans, animals, monsters and externally controlled characters.
- Population size affects batching only, not behavioral rules. Batch only when equivalent to ordered singleton execution, including resource contention and identity-keyed randomness.
- Share state losslessly; split before divergent effects and merge only equivalent state. Preserve identity-specific knowledge, relationships, possessions, instructions and activity progress.
- No execution ownership transfer in the target architecture. Observation detail is independent of execution.
- Deterministic replay and rollback must preserve authoritative outcomes across batching choices.

## Project priority order

This is a dependency order, not a collection of independent demonstrations.
A continuous autonomous campaign must exercise the first seven priorities together.

| Priority | Milestone | Acceptance objective |
| --- | --- | --- |
| 1 | Representation-independent simulation | Equal logical opening state, seed and instructions produce equal identity-level simulation outcomes under different population partitions, materialisation orders and observation detail. |
| 2 | Universal autonomy | Every character independently decides, acts and experiences consequences through the common mechanisms. |
| 3 | Complete action execution | Every admitted intention uses a qualified executor and produces a real consequence, verified failure or interruption. |
| 4 | Determinism and rollback | Identical inputs reproduce the same outcomes; every committed point can be restored exactly. |
| 5 | Closed simulation feedback loops | Economy, ecology, psychology, relationships, knowledge and conflict affect subsequent autonomous decisions. |
| 6 | Universal character control | Any identity or population receives normal instructions without special player rules or disabling autonomy. |
| 7 | Subjective knowledge and perception | Decisions are limited to accessible evidence; narration distinguishes observations from objective truth. |
| 8 | Complete population participation | All background identities, animals and monsters participate, not just reserved or observable members. |
| 9 | Conversational gameplay interface | ChatGPT supplies structured intentions and narrates actual receipts and perceptions. |
| 10 | Lossless population compression | Proven-equivalent state and work are shared without unnecessary individual expansion. |
| 11 | Event-driven advancement | Skip unnecessary processing without changing decision or event times. |
| 12 | Performance optimisation | Scale to large populations and centuries without weakening any preceding invariant. |

## Implementation order

1. Audit Caerness native agency, decisions, lifecycle and process scheduling; identify reusable singleton execution primitives.
2. Consolidate runtime.py activity selection and settlement: complete_actor_activity, complete_basic_activity, finish_subset_activity, schedule_subset_activities and settle_activity_frontier. Use a common identity-based execution contract; eliminate duplicate behavioral dispatch rather than adding more counted-specific handlers.
3. Route all participants through the common scheduler, initially allowing singleton fallback for any non-equivalent batch. Preserve permanent ordering and effect receipts.
4. Consolidate population.py state representation and identity membership. Replace resolve_group_member and runtime materialise/dematerialise ownership transitions with lossless state splitting/merging. Keep native actor linkage and authoritative state; reserve counted membership exclusively for identities without a native actor.
5. Reuse native Caerness lifecycle, presence and resource effects; remove obsolete duplicate paths and schema. No backwards compatibility layer required.
6. Add differential tests comparing singleton and compressed execution, mixed species, external instructions, active activities, scarce resources, mortality, split/merge, rollback and replay. Run GitHub CI before claiming completion.

Do not introduce another authoritative engine or parallel scheduler. Defer additional upstream integrations until these invariants hold. This document specifies the target, not a claim that it is implemented.

## Required qualification

Use the existing production scheduler and pinned upstream engines, with the
same logical opening world, permanent identities, seed, time and normalized
instructions. Compare an ordered native singleton reference against multiple
population splits, merging orders and observation/detail changes, including
mid-activity changes. Apply comparable individual and collective instructions
to the same target identity set. Include different species, native reviews,
social and environmental interactions, resource contention, interrupted and
infeasible actions, births and deaths, and subjective information transfer.

- Match identity-level selected intentions, activity timing, random outcomes,
  verified receipts, physiology, knowledge, learning, relationships,
  possessions, native life events and other world consequences. Compare a
  canonical logical projection rather than representation-specific storage
  metadata. Do not exclude authoritative values to make the comparison pass.
- Advance across native day and subday boundaries, then independently replay
  and restore checkpoints in both directions. Require exact per-run state
  restoration including allocation and scheduler state.
- Demonstrate that the compressed run actually retains eligible identities in
  compressed execution and does not merely expand everyone. Unqualified
  candidates fall back to the native reference, not an approximate simulator.
- Draw no equivalence conclusion from isolated kernels, a census, a change of
  client focus alone, or passing CI without the paired production campaign.

No new feature or optimisation may make the two paths semantically diverge.

## Current implementation boundary

- Bounded, isolated sleep and idle execution passed the pinned-native [singleton, compressed, mixed extraction and exact replay qualification](https://github.com/n-a-m-e/rpg-world/actions/runs/52989094121). The base production scheduler uses the same physiological wake gates, bounded reconsideration deadline, genuine explicit idle completion and native handoff of the deadline. Admission remains limited to physical capabilities, no unrelated colocated character or ecological cohort, no unsupported instruction, no exploration observers or unqualified layer hooks, and no native day or ecological review at the closing frontier. A waiting member with an unconsumed collective request falls back to the native scheduler with its original deadline; request projection across all unlinked idle periods is not qualified.
- Subset-level admission now retains exact qualified identity spans when another state in the same cohort must use native singleton execution. The atomic extraction path validates retained spans against the permanent census and expands only their complement in permanent UID order. Cohort-wide environmental and lifecycle gates still require native fallback for all affected identities; closing advancement validates every survivor. A paired native campaign tests disjoint retained spans, individual fallback, mid-activity extraction and rollback.
- Individual and collective instruction admission uses the same validation and normalized request fields. Equal-priority requests are ordered by their original request identities, not projection-specific member receipt IDs. New and inherited native activities use the same persisted activity record writer.
- Activity starts, interruptions and settlements use permanent identity ordering. The counted-to-native handoff accepts the canonical running activity, preserves its opening location and original interval, and requires the saved opening decision for specialist activities. A specialist effect is settled only through the native handler, without replaying elapsed physiology.
- The redundant mutable execution-owner column is removed. A permanent identity with a native actor always uses the native roster, physiology and activity lifecycle, including aggregate detail. Unlinked identities retain exact counted intervals and are enrolled once; participant validation rejects missing or duplicate counted membership. Population-wide instructions and detail policies use the permanent census, not mutable social memberships. Direct enrolment is atomic and fails closed if its preserved execution state is incomplete.
- The counted state can preserve the complete subjective activity mind (including preferences, traits, recent decisions and other mind fields) separately from needs. It uses the same mind constructor and physiological projection as native actors. Extraction refuses unsupported top-level execution fields instead of dropping them. Pure Aevum activity-duration calculations share a cache across representations and ignore presentation-only names.
- Ecological identities reserve their eventual native actor IDs at creation or birth through Caerness's existing AUTOINCREMENT namespace. Extraction uses the reserved ID without claiming a new key; retired reservations are never reused. This makes the pinned actor-keyed random streams independent of ecological member reveal order. It does not yet guarantee equality of all world effects across different reveal timings.
- Counted activity settlement now uses the same temporal/location completion gate as individual settlement. Counted history records original start, due and closing ticks, closing needs, interruptions and per-member outcomes; inherited receipts use the native activity key and do not resettle resources or invent a completion at the extraction tick. Completed one-shot requests are derived from actual recorded effects. Counted meal settlement now uses the same Aevum need/recent-action update and Maxim observation kernel as native meals. Exact upstream memory bytes are retained with a checksum in the counted execution payload, and historical learning receipts and the final snapshot are restored on extraction without learning again. Scarce food splits the state before rewarding successful identities. The pinned-native [settlement differential passed](https://github.com/n-a-m-e/rpg-world/actions/runs/53020561442). Production admission now includes authorized native possession feeding in bounded subday frontiers. It preserves canonical opening decisions and learned preferences, uses the same grant and need feasibility at closing, wakes indefinite idle deadlines using the native grant signal, and retains exact per-identity outcomes after scarcity. Only explicitly recorded grant owners with qualified physical capabilities may be external colocated characters. Continuous singleton/counted/mixed differential cases cover scarce autonomous meals, collective instructions, subsequent decisions and replay; qualification for this new admission is pending CI.
- Next gate: verify the production feeding admission, then qualify grant changes, interruption, interaction and lifecycle boundaries without introducing a separate counted engine. Keep singleton fallback wherever external effects, knowledge, learning, events or native reviews cannot be preserved.
