# Upstream reuse and consolidation inventory

The [representation-independent simulation architecture](universal-population-execution.md)
governs the implementation priority and acceptance criteria. The historical
inventory below is source evidence and candidate dispositions, not an
alternative priority order or a claim that its blockers remain unchanged.

**Current architecture note:** The implementation history below includes the former mutable execution-owner flag and linked-counted branches. These are superseded by permanent native actor linkage: a linked identity always uses the native execution path, and only unlinked identities occupy counted intervals. See [Universal population execution](universal-population-execution.md) for the current contract.

Baseline: [2203191](https://github.com/n-a-m-e/rpg-world/commit/2203191b6295f29ee4dd807624c5e6a11e3d9a7a). Pinned Caerness: [b1185903](https://github.com/ferreiracade-dotcom/Caerness/tree/b1185903d6a23cbe1ba49bb5755d1a42a762582a). Source review uses the exact revisions (not changing default branches). No upstream sources are vendored.

This is a **source-indexed consolidation inventory**, not a claim that every candidate is behaviourally equivalent. All active Python implementation modules and schema declarations were indexed, the pinned Caerness engine file tree and sources were retrieved, and priority APIs were compared. Rows grouped by shared ownership describe candidate dispositions; each replacement needs a targeted full behaviour/call-site comparison and real pinned-native tests. A classification is not permission to delete a unique feature. Report unverified candidates as such.

## Baseline and measurements

| Metric | Baseline |
|---|---:|
| Python implementation modules (including package/CLI) | 13 |
| Physical Python implementation lines (comments/blanks included) | 7,784 |
| Nine previously identified modules | 7,412 |
| Additional modules (`supply.py`, `world.py`, package/CLI) | 372 |
| Top-level and class-scope function/class declarations (lexical count, includes nested same-indent definitions) | 601 |
| Custom CREATE TABLE declarations in implementation modules | 75 (56 IF NOT EXISTS) |
| Caerness native schema CREATE TABLE IF NOT EXISTS declarations | 327 |
| Routine unittest suite at baseline | 353 passed, 0 failed |
| Push workflows at baseline | 3 passed, 0 failed |

Baseline CI: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52880667614), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52880667639), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52880667661). Native instruction replay and actual specialist-frontier qualifications passed in the Python integration job. A successful workflow does not demonstrate universal representation equivalence.

There are two time scales, not two independent calendars: native day scheduling and the half-hour shared frontier. Five scheduler layer classes currently expose scheduling-related hooks (Scheduler, WorkScheduler, StoryScheduler, SupplyScheduler, NewsScheduler), plus the exploration Loop. They do not all own independent clocks, but their direct step/advance and candidate selection paths require consolidation. Caerness's default registry already registers 32 native day-domain owners and interleaves actor, clock, interaction, expiry and camera processing. Do not add a second registry.

| Module | Lines |
|---|---:|
| `rpg_world/characters.py` | 664 |
| `rpg_world/economy.py` | 880 |
| `rpg_world/environment.py` | 574 |
| `rpg_world/information.py` | 660 |
| `rpg_world/population.py` | 940 |
| `rpg_world/runtime.py` | 2071 |
| `rpg_world/state.py` | 439 |
| `rpg_world/story.py` | 473 |
| `rpg_world/supply.py` | 296 |
| `rpg_world/upstream.py` | 711 |
| `rpg_world/world.py` | 71 |
| `rpg_world/__init__.py` + `__main__.py` | 5 |

## Priority decisions and blockers

| Priority | Evidence and smallest next action | Required negative and parity verification |
|---|---|---|
| 1 — scheduling | Native `simulation.advance_connection` already calls `advance_connection_registry` and constructs a fresh default ProcessRegistry. Its persisted one-off tasks are day-granular, registered handlers are ephemeral, missing handlers are silently marked done, and the native loop uses fixed blocks of registry keys. Do not graft a separate subday scheduler into that API blindly. Keep one half-hour frontier; first fix `RegionalSupplyOperations.advance` not forwarding `settle_actors`; then remove redundant stage/advance wrappers only after exact lifecycle parity. | All layers forward settlement, earlier owner scheduling same-day work is respected, no completed action twice, one duration vs split durations, rollback. |
| 2 — instructions | `synchronize_native_goals` already links native goals rather than shadowing progress. Native `competence.add_intention`/obligation, `seeking` and `timeskip` are reusable but their day/trigger semantics cannot represent all subday or counted requests. Some generic intentions and focus can advance on time alone. Keep external constraints/receipts; replace only where native status is consequence-based. | Cancellation, deadline, blocked/infeasible request, once semantics, counted materialisation, replay; elapsed time alone cannot fulfil. |
| 3 — decisions | `native_instruction_decision` calls native generate/choose/record/apply but currently patches the selector and generator. `decision_runtime.register_provider` is additive; it cannot constrain the final candidate set or replace the RNG. `decisions.decide_actor(..., provider=...)` already accepts a DecisionProvider with `choose`; the native review callback does not provide that parameter, and the default chooser still generates its own candidate set. `choose_candidate` uses tier-specific temperature and actor-ID RNG. A minimal upstream extension needs explicit candidate filtering/selector, permanent-identity draw and native action execution; merely adding a provider does not meet constraints. | Same circumstances/identity with different representation, same player focus vs none, native domain action effects and audit, empty feasible set. |
| 4 — identities | `person_ecology.resolve_background_person`, `background_population.promote_identity_to_latent`, `resolution_controller._materialize_latent_person` already create linked actors, but exact UID targeting needs a selector and implicit UID resolver is explicitly unimplemented. `dematerialise_group_member` changes detail/needs compression, not execution ownership. `allocate_group_identities` still writes a row per ecological UID. `reserve_opening_background_identities` and `apply_background_identity_demography` have no live call sites, so complete opening/demographic implicit coverage is not integrated. `refresh_roster` removes counted-owned actors from the roster, but `Scheduler.check` requires all living actors to be rostered, and `advance_actor_minds` reads all `explore_minds`, not only individual owners. These are blockers to real ownership transfer, not just display glitches. Replace native cohort inserts with native continuity API first; design compressed ownership, not new actor registry. | Complete allocation, no duplicate owner, promotion/demotion across an active activity, birth/death/migration conservation, exact rollback of allocator. |
| 5 — demographics | Native `household_life.register_birth` and `mark_actor_deceased` update relations/services/treatment/authority. The native registry's civilian owner calls `next_household_life_due_day` and `process_due_household_life` (which invokes the aggregate population life course); the sampled `step_partition_month` is not called by upstream production scheduling, so the integration's explicit due partition reconciliation is currently necessary. `advance_groups` currently chooses anonymous victims by UID order and marks group identity retired; linked counted actor death is not necessarily routed through the native handler. A retired but still-native-living actor can become eligible for roster enrolment again because the counted-owner filter excludes retired identities; this must be fixed before enabling bidirectional owner transfer. Do not apply both sampled and native deaths to one identity. `background_population.transfer_population` updates aggregate ownership but does not by itself move permanent execution membership. | Living/dead status and native consequences, no double decrement, linked victims, partition transfer, identical mortality under both representations. |
| 6 — presence | Native `presence.assess_presence` recognizes in-transit absence and distinguishes habitual probability from exact scene; `actor_is_present_candidate` draws deterministic plausible contact, not objective proof. `actors_colocated`/ `actor_present_at` currently use anchor equality; local message eligibility differs from precise contact. Review callers instead of replacing with probabilistic truth. | Same large city is not contact; moving actor not at stale endpoint; exact scene present/absent; no unearned knowledge. |
| 7 — economy | Native merchant, craft, logistics, seeking, opportunity provide settlement, production, supplier discovery, and offers. `transfer_cash` handles exact wages/escrow, unlike private `merchant._settle_contract` and law's partial judgment. A generic native transfer primitive is missing, so do not fake trade contracts for wages. Replace direct SQL only on proven equivalent APIs. | Exact balance/stock conservation, rejection and atomic rollback, production inputs/output and actual wages. |
| 8 — social/information | Native relationships, interaction resolution, actor beliefs/access, memory, education and attention already exist. `local_contact_responses` patches recipient perspective and compares anchor locations; needs native interaction fix with explicit contact semantics. Preserve specialist learning/provenance, not independent truth. | Asymmetric relationship, recipient refusal/delay, exact access lineage, no omniscient pattern leak, no remote perception. |
| 9 — resolution | Native resolution controller changes actor simulation cadence and tier (as do native interaction delays and decision temperature). Use only representation signals/caching until behavioural parity is established. Ethosutra LazyTable uses rate/version mechanics; not a drop-in for arbitrary Aevum non-linear/recovery needs. | All representation choices yield equivalent outcomes; independent replay, wake/sleep/drift/threshold rounding. |

## Native and specialist source checks

All 25 dependency identifiers and immutable revisions are listed in `configuration/engines.json`. All 25 exact pinned Git tree references resolved successfully; no revision was substituted. All currently have `execution_enabled: false`; this does not mean native qualification did not run: current CI explicitly downloads and exercises selected reviewed pins. Do not turn the registry flag on without qualification. Source existence and CI exercise are separate evidence.

| Native module(s) | Verified entry points or architectural constraint |
|---|---|
| simulation, process_registry | `advance_connection_registry`, `build_default_process_registry`, `ProcessRegistry.schedule_once/cancel/next_checkpoint/run_due`; eager SQL requery is production-safe. |
| decision_runtime, decisions, domain_actions | `generate_candidates`, `choose_candidate`, `record_external_selection`, `register_provider`, `apply_decision`, `domain_action_options`, `execute_domain_action`; additive provider and tier/ID-dependent selection. |
| competence, seeking | `add_intention`, `add_obligation`, `suspend_intention`, `resume_intention`, `process_competence`, `active_matters`, `register_offering`, `process_seek_intent`, `process_due_seeking`; existing intention and provider ownership. |
| agency, actions, timeskip, player, embodiment | `persist_checkpoint`, `request_interrupt`, `begin_player_action/finalize_player_action`, `prepare_time_skip/resolve_time_skip`, `build_scene_packet`, `build_embodiment_packet`; player-specific wrappers not universal execution equivalents. |
| background_population, person_ecology, population_reconciliation, continuity, resolution_controller | `create_partition`, `load_partition/save_partition/step_partition_month`, `promote_identity_to_latent`, `resolve_background_person`, `route_aware_transfer`, `create_cohort/add_cohort_member`, `review_entity/process_due_resolution`; preserve identity but incomplete bidirectionality. |
| household_life, health, scale, ecology, route_network, presence | `register_birth/mark_actor_deceased/process_due_household_life`, `process_due_health`, `build_health_packet`, `find_route_path/evaluate_route_leg/start_travel/cancel_travel`, `assess_presence`, `actors_plausibly_present`; regional routes and probabilistic presence are native. |
| merchant, craft, civilian, agriculture, logistics, business, aggregate_trade | `create_trade_offer/create_trade_contract/dispatch_trade_contract`, `create_production_order/process_order`, `create_enterprise/add_production_site`, `arrange_stock_shipment`, `resolve_business_cycle`; no generic exact cash transfer found in pinned sources. |
| relationships, interactions, belief, information, memory, psych, motives | `relationship_view/record_relationship_effect`, `resolve_interaction/process_due_interactions`, `ensure_claim/add_claim_evidence/observe_claim/recompute_actor_belief`, `process_information/actor_knowledge`, `process_due_memory`, `record_psychological_stressor`, `derive_actor_motives`; native beliefs/access and memory are not interchangeable with specialist learning weights. |
| education, teaching_ecology, opportunity, adaptive_planning, attention, turns | `enroll/process_due_education`, `grant_knowledge_access`, `refresh_teacher_market`, `ensure_provider_for_seek_intent`, `create_proposal/present_proposal/accept_proposal/create_search/discover_search`, `adapt_and_propose_talent`, `create_attention_case`, `build_narration_envelope/resolve_turn_state`; reuse domain providers before custom education/teaching/social policy. |

Specialists: verified exact pinned source tree paths for the candidates below. These are inspection targets, not claims of semantic equivalence or full execution qualification.

| Dependency | Source entry points / next comparison |
|---|---|
| Ethosutra | `src/ethosutra/v3/lazy.py`: LazyTable value/set_rate/rebase and threshold helpers; `v3/engine.py`: World.push/rebuild_schedule/run_until with versioned event validity. Whole World owns a different state/calendar; reuse lazy pure kernels only if equivalence established. |
| Aevum | `src/aevum/axiom/resolution.py`, `character/decision.py`: already used for physiology and scoring. |
| PopSim | `src/popsim/planning.py`, `resources.py`, `decisions.py`: BoundedPlanner and Economy; actual planner exercised by specialist frontier. |
| Questless | `src/questless/contracts/engine.py`, `contracts/needs.py`, `sim/ledger.py`: board/needs/ledger projections; native settlement remains Caerness. |
| One Sim / Maxim | `sim/onesim/rumors.py`, `world/schedule.py`, `src/maxim/agents/working_memory.py`, `src/maxim/decisions/nac.py`: selective psychological/learning use, do not install second population. |
| Autonomous World / BAKERRRR | `game/systems/population.py`, `sim_decisions.py`, `daily_schedule.py`; BAKERRRR `game/population.py`, `engine/events.py`: compare grouping/attention before adding competing policy. |
| Adventure / Brileta | Pinned tree confirmed Python sources, including Adventure `worldgeneration.py`, Brileta `brileta/game/game_world.py` and `game/resolution/`: retain unique cartography and tile access. |
| Age of Scribes / Emergent RPG | `rumor_engine.py`; `src/emergent_rpg/engine/objective_schedules.py`, `domain/events.py`, `memory/models.py`: compare rumor chain and objective verification to native information. |
| Loom | `python/loom_engine/world_session.py`, `event_chain.py`, `world_snapshot.py`: use bounded action resolution, not independent clock. |
| MediTrader / World History Simulator / Genesis Engine | `sim/ledger.py`, `sim/world.py`; `worldsim/engine.py`, `systems.py`; `runtime/engine/physiology.py`, `global_world.py`: specialist benchmarks/kernels only while native authority stays shared. |
| DoltLite | `configuration/locks/doltlite.txt`, state.py, and offline CI; preserve exact checkpoint history and deterministic logical hashes. |

## Function and class inventory

Each module below uses the baseline source line ranges (not promises of stable line numbers across future edits). Methods of a class are included in their source order. Tests cited are current test locations to extend; not all have full parity coverage. REUSE/COMPOSE/ADAPT/EXTEND/KEEP/DELETE denote the intended smallest disposition, provisional unless change/test evidence is stated.

### `rpg_world/runtime.py`

Tests: `tests/test_runtime.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **COMPOSE, L87–210**: `allowed_activity`, `capability_decision`, `active_native_travel`, `same_meal_intention`, `urgent_choice`, `choose_frontier_activity`, `frontier_activity`, `instruction_cancelled`, `activity_earns_receipt`, `frontier_completion_status`, `frontier_physiology_kernels`, `wrap`, `activity_interruption`.
  - Upstream: Aevum resolution/decision; Caerness ecology and domain_actions.
  - Preserve/verify: Keep subday feasibility, capability, outcome and interruption gates; reconcile common activity semantics.
- **EXTEND, L211–303**: `select_instruction`, `instruction_selection`, `within_location`, `synchronize_native_goals`, `enforce_stay_constraints`.
  - Upstream: Caerness competence.add_intention/add_obligation; seeking; decisions goals.
  - Preserve/verify: Native intents are day-granular and some complete without consequences. Preserve external priority, expiry/window, counted targeting, actual stay constraints and cancellation.
- **EXTEND, L304–374**: `release_native_camera`, `native_decision_candidates`, `native_instruction_decision`, `advance_native_with_instructions`.
  - Upstream: Caerness decisions.decide_actor/apply_decision; decision_runtime.generate_candidates/choose_candidate/record_external_selection; player.
  - Preserve/verify: Native provider registration is additive (cannot remove or force candidates); pin needs filter/selector injection, permanent-identity RNG and camera-independent review. Replace scoped monkey-patches only with equivalent tests.
- **EXTEND, L375–428**: `pending_detail_instructions`, `urgent_food_access`, `auto_detail_mode`, `synchronize_detail`.
  - Upstream: Caerness resolution_controller.review_entity/process_due_resolution; attention; BAKERRRR.
  - Preserve/verify: Compute-only policy must not change decision cadence, probability or objectives.
- **EXTEND, L429–917**: `InstructionOperations`, `install_default_biologies`, `refresh_roster`, `define_biology`, `bind_biology`, `ensure_enrolled`, `set_detail`, `set_collective_detail`, `_set_resolved_detail`, `set_background_detail`, `instruct`, `instruct_collective`, `refresh_collective_instructions`, `collective_outcomes`, `observe_collective_frontier`, `_instruct_resolved`, `instruct_background`, `cancel_instruction`, `resume_autonomy`, `outcomes`, `native_view`, `native_choices`, `_native_projection`.
  - Upstream: Caerness actor/profile registry, interests/intentions, household_life, person_ecology, competence, seeking, player.build_scene_packet.
  - Preserve/verify: Consolidate registrations, instructions, goal links and views. Preserve non-character rejection, biology, external idempotence, counted targeting, receipts, read-only views.
- **EXTEND, L918–981**: `Scheduler`, `__init__`, `instruct_group`, `set_group_detail`, `materialise_group_member`, `dematerialise_group_member`, `resolve_instruction_member`, `inherit_subset_execution`, `transfer_subset_activity`.
  - Upstream: Caerness background_population/promote_identity_to_latent, person_ecology.resolve_background_person, continuity; Aevum.
  - Preserve/verify: Transfer ownership, not just need-state compression; avoid generated duplicate receipts. Keep native ID continuity.
- **ADAPT, L982–1068**: `configure_activity_kernels`, `install`, `bind_account`, `check`, `advance_checkpointed`, `prepare_frontier`, `close_frontier`, `finish_frontier_action`.
  - Upstream: Caerness simulation.advance_connection/ProcessRegistry; Aevum; PopSim; Questless; DoltLite.
  - Preserve/verify: Dependency composition, atomic install/checkpoint and layer hooks. No second day scheduler.
- **COMPOSE, L1069–1245**: `waking_duration`, `activity_duration`, `frontier_duration`, `basic_activity_candidates`, `score_activity_candidates`, `select_subset_activity`, `complete_actor_activity`, `complete_basic_activity`, `finish_subset_activities`, `schedule_subset_activities`, `start_collective_activities`.
  - Upstream: Aevum apply_sleep_need_recovery/resolve_self_directed_action, PopSim BoundedPlanner; native domain_actions.
  - Preserve/verify: Unify eligibility, durations, interruption, resource settlement and instruction completion for singleton and counted states.
- **EXTEND, L1246–1403**: `simulate_tick`, `settle_frontier_actor`, `settle_activity_frontier`, `interrupt_frontier_actor`, `schedule_frontier_actor`, `schedule_activity_frontier`, `_simulate_tick`, `advance`.
  - Upstream: Caerness simulation.advance_connection_registry; Ethosutra v3.lazy / engine.World scheduling.
  - Preserve/verify: One subday frontier, native day boundary, deterministic settlement ordering. Current specialist advance chain must forward settlement; no second clock or event executor.
- **COMPOSE, L1404–1624**: `accounts`, `meal_view`, `market_filter`, `decide`, `collective_food_grants`, `collective_food_candidates`, `authorize_collective_food`, `revoke_collective_food`, `debit_food_possession`, `settle_food_possession`, `consume_inherited_food`, `consume_possession`, `consume_owned_stock`, `meal`, `family`, `finish_family`.
  - Upstream: Caerness merchant/craft/competence possessions, household_life; Aevum; PopSim; Questless.
  - Preserve/verify: Keep physical stock/food authorization and native effects; avoid separate family/economic policy paths and count-specific selection.
- **ADAPT, L1625–1731**: `action_exists`, `action_receipt`, `register_action`, `complete_action`, `step`.
  - Upstream: Caerness decisions/apply_decision; Aevum; native activity effects.
  - Preserve/verify: External command receipts/idempotency must reflect actual effects; eliminate direct-action bypass of frontier where possible.
- **ADAPT, L1732–2071**: `_later_layer_command`, `daily_meal_probe`, `request_meal`, `scheduler_summary`, `scheduler_cli`, `open_campaign`, `summary`, `main`, `selected_plan_step`, `perceived_state`, `selected_recipe_names`.
  - Upstream: Caerness agency/player/timeskip; DoltLite; PopSim planning.
  - Preserve/verify: CLI, diagnostics and transaction orchestration; preserve rollback, read-only view and deterministic replay.

### `rpg_world/population.py`

Tests: `tests/test_runtime.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **EXTEND, L12–99**: `reconcile_partition`, `reconcile_population`, `reconcile_native_identities`.
  - Upstream: Caerness background_population.load_partition/save_partition/step_partition_month, population_reconciliation.
  - Preserve/verify: Keep protection of resolved identity; native life-course/disjoint mortality reconciliation; avoid actor-ID mirrors if native links cover them.
- **EXTEND, L100–281**: `reserve_background_uids`, `plan_background_identity_coverage`, `verify_background_identity_coverage`, `reserve_opening_background_identities`, `retire_background_uid_range`, `apply_background_identity_demography`, `background_uid_alive`, `background_uid_reserved`, `background_identity_coverage`, `verify_native_identity_links`.
  - Upstream: Caerness background_population.create_partition, native identity links; scale.
  - Preserve/verify: Implicit coverage and retired ranges are missing upstream; continue compression and migration semantics.
- **EXTEND, L282–410**: `resolve_background`.
  - Upstream: Caerness person_ecology.resolve_background_person; background_population.promote_identity_to_latent; resolution_controller._materialize_latent_person.
  - Preserve/verify: Exact UID materialisation needs upstream selector argument; implicit UID not implemented; adolescent stage mismatch; no new generator.
- **REUSE, L411–480**: `create_group`, `allocate_group_identities`, `reconcile_group_identities`, `verify_group_identities`, `group_view`.
  - Upstream: Caerness continuity.create_cohort/add_cohort_member; native cohorts and memberships.
  - Preserve/verify: Creation/registration already replaced in 998151b; keep identity allocation and count consistency. One row per ecological UID is a scalability blocker.
- **EXTEND, L481–547**: `reconcile_group_deaths`, `advance_groups`.
  - Upstream: Caerness household_life.mark_actor_deceased/register_birth; background_population and population_reconciliation; Ethosutra mortality.
  - Preserve/verify: Anonymous deterministic ppm rates currently use identity order, not identity mortality model; linked counted victims must run native death consequences once.
- **DELETE, L548–557**: `load_physiological_subsets`, `store_physiological_subsets`.
  - Upstream: Current load_execution_subsets/store_execution_subsets.
  - Preserve/verify: Unused aliases; no callers even in tests.
- **COMPOSE, L558–590**: `partition_physiology`, `add`.
  - Upstream: Aevum kernel; current identified execution partition.
  - Preserve/verify: Pure counted physiology helper still used by advance_physiological_subsets; combine only after matching deterministic rounding.
- **DELETE, L591–632**: `extract_physiological_member`, `reconcile_physiological_subsets`.
  - Upstream: Current identity-aware extract_identified_execution_member and reconcile_group_identities.
  - Preserve/verify: Obsolete relative-ordinal/proportional allocation helpers; no callers in repository.
- **ADAPT, L633–680**: `load_execution_subsets`, `store_execution_subsets`, `feed_execution_subsets`, `reconcile_execution_subsets`.
  - Upstream: Current identity membership; Aevum physiology.
  - Preserve/verify: Count projection and allocation, not second state; feed/reconcile count-only helpers need caller audit (some routine fixtures).
- **KEEP, L681–804**: `merge_identity_intervals`, `store_identified_group_execution`, `load_identified_group_execution`, `merge_identified_execution_subsets`, `transform_identified_execution_subsets`, `extract_identified_execution_member`, `extract_identity_interval_member`, `split_identity_intervals`.
  - Upstream: Caerness native partition IDs; no verified upstream compressed counted-execution ownership equivalent.
  - Preserve/verify: Identity interval membership and lossless split/merge; enforce canonical invariants.
- **COMPOSE, L805–864**: `extract_execution_member`, `merge_execution_subsets`, `advance_execution_subsets`, `advance_physiological_subsets`.
  - Upstream: Aevum resolution, current identified execution membership.
  - Preserve/verify: Counted state kernels; pure tests and common duration parity.
- **DELETE, L865–874**: `advance_stored_physiological_subsets`, `transition`.
  - Upstream: advance_group_needs + current identified transform.
  - Preserve/verify: Unused alternate advancement wrapper; no callers.
- **EXTEND, L875–940**: `advance_group_needs`, `resolve_group_member`.
  - Upstream: Caerness continuity.add_cohort_member, person_ecology and resolution_controller.
  - Preserve/verify: Direct membership now reused. Group actor generation and handoff remain incomplete; dematerialisation does not return execution ownership.

### `rpg_world/state.py`

Tests: `tests/test_state.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **ADAPT, L5–19**: `dump`, `sha`, `digest`, `row`, `val`, `data`, `actor_location`.
  - Upstream: Python sqlite3; Caerness domain_actions._current_location / seeking._actor_location.
  - Preserve/verify: Canonical serialization and exact native reads; keep missing-row contract.
- **EXTEND, L42–199**: `detail_record`, `shared_needs`, `intern_needs`, `prune_need_states`, `move_need_members`, `validate_detail_storage`, `actor_mind_payload`, `actor_mind`, `persist_actor_mind`, `actor_detail`, `transition_detail`.
  - Upstream: Caerness resolution_controller; Aevum physiological state; Ethosutra lazy.
  - Preserve/verify: Interned need values are computational storage only; preserve all state and ownership.
- **ADAPT, L200–251**: `exploration_time`, `advance_subday_clock`, `schema_installed`, `begin_layer_install`.
  - Upstream: Caerness simulation.current_day/advance_connection, native schema.
  - Preserve/verify: Single subday extension and layer transaction checks.
- **KEEP, L252–304**: `connect`, `backup`, `assert_database_integrity`, `integrity`, `gameplay_digest`.
  - Upstream: DoltLite standard sqlite3 API.
  - Preserve/verify: Connection, backup, integrity and canonical logical hashes (audit exclusion explicit).
- **COMPOSE, L305–349**: `install_world_clock`, `advance_native_day`, `verified_json`, `advance_to_native_day`, `database_integrity_report`.
  - Upstream: Caerness advance_connection; SQLite deterministic timestamp.
  - Preserve/verify: Clock binding and integrity adapters; advance_to_native_day can pass arbitrary duration so test partition equivalence.
- **ADAPT, L350–439**: `commit_world_tick`, `restore_sequence_allocators`, `branch_world_tick`, `world_tick_commit`, `rollback_world_tick`, `checkpointed_tick`.
  - Upstream: DoltLite commits/branches/history.
  - Preserve/verify: Checkpoint and restore exact allocator state, verify rollback/forward/replay.

### `rpg_world/characters.py`

Tests: `tests/test_characters.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **ADAPT, L9–92**: `learning_clock`, `restore_memory`, `actor_memory_record`, `persist_memory`, `observe_memory_snapshot`, `supplier_allocation_feedback`, `score_named_actions`, `best_scored_action`, `historical_procurement_scores`.
  - Upstream: Maxim NAc, Aevum score_self_directed_action.
  - Preserve/verify: Native learning snapshot serialization/reliability; no parallel truth.
- **ADAPT, L93–128**: `attitude`, `Person`, `__init__`, `friends`, `dislikes`, `likes`, `relationship_people`, `Town`, `__init__`, `businesses_of_type`.
  - Upstream: Caerness relationships.relationship_view; Talktown recognition.
  - Preserve/verify: Read-only adapter of directed native relationship edges.
- **COMPOSE, L129–183**: `CharacterOperations`, `partners`, `learn`, `reward_need`, `memory`, `memory_bias`, `score_action`, `planning_person`, `load_memory`, `store_memory`, `observe_outcome`.
  - Upstream: Aevum need/action recording; Maxim NAc; PopSim planning.
  - Preserve/verify: Keep learning and need projections; replace custom need reward with native kernel where semantics match.
- **EXTEND, L184–208**: `local_contact_responses`, `response`.
  - Upstream: Caerness interactions._social_response, resolve_interaction; relationships.relationship_view; presence.assess_presence.
  - Preserve/verify: Scoped local message patch fixes recipient perspective but not scene presence. Extend native response; retain provenance and no leakage.
- **COMPOSE, L209–289**: `health_capacity`, `health_adjusted_preferences`, `loom_state`, `loom_check_spec`, `roll_in_state`, `capacity_check`, `record_expedition_injury`, `health_consequences`, `learned_activity_preferences`, `expedition_action_values`, `weighted_expectation`, `partner_expectation`.
  - Upstream: Caerness health.build_health_packet; Loom resolution; Maxim NAc.
  - Preserve/verify: Native health and observed learning as capacity/expectation; keep specialist resolution and explicit uncertainty.
- **ADAPT, L290–422**: `procurement_candidates`, `rank`, `disclosure_scores`, `read_actor_memory`, `record_actor_outcome`, `learn_observed_outcome`, `learn_search_outcome`, `learn_mediation_outcome`, `historical_social_character`, `historical_social_action`, `historical_health_scores`, `historical_social_scores`, `observe_historical_social_response`, `observe_historical_search`, `learn_memory_snapshot`.
  - Upstream: Aevum scoring; Maxim NAc; Caerness merchant/opportunity.
  - Preserve/verify: Scenario adapters and projections, not another world policy. Check scenario-only helpers before removal.
- **ADAPT, L423–488**: `apply_native_decision`, `resolved_social_outcomes`, `native_decision_options`, `native_social_request`, `apply_tracked_decision`, `tracked_social_outcomes`, `select_active_actors`, `observe_result`.
  - Upstream: Caerness decisions, model_gateway, interactions; Maxim.
  - Preserve/verify: Native requests/decision outcomes with actor-specific learning; preserve evidence and receipts.
- **COMPOSE, L489–546**: `advance_actor_minds`, `integrate`, `apply_daily_need_cycle`.
  - Upstream: Aevum awake/sleep kernels; state.actor_mind; PopSim.
  - Preserve/verify: Physiological integration across representations; remove extra daily-cycle path once scenario parity proven.
- **ADAPT, L547–645**: `report_preference_scores`, `social_character`, `social_tradeoff`, `social_option_scores`, `local_informant_scores`, `colocated_kin`, `resolve_family_activity`, `preparation_scores`, `validate_actor_memories`, `experiment_action_scores`.
  - Upstream: Aevum score; Caerness relationships and household_life; Maxim; Loom.
  - Preserve/verify: Specialist scoring, explicit family actions, memory and scenario projections; native presence gate needed.
- **COMPOSE, L646–664**: `start_native_care`, `health_social_tradeoff`.
  - Upstream: Caerness health.request_care/add_treatment/build_health_packet; Aevum.
  - Preserve/verify: Native care and specialist health-aware decision; preserve outcomes.

### `rpg_world/economy.py`

Tests: `tests/test_economy.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **EXTEND, L25–66**: `native_cash`, `native_stock_quantity`, `transfer_cash`, `procurement_balances`, `verify_procurement_ledger`.
  - Upstream: Caerness merchant._settle_contract; law legal judgment settlement; civilian account tables.
  - Preserve/verify: No generic exact transfer API found; merchant/law settle specific transactions (not arbitrary wage/escrow). Keep exact transfers and ledger until upstream generic primitive; test conservation.
- **COMPOSE, L67–152**: `fulfil_historical_procurement`, `create_dispatch_trade`, `dispatch_trade`, `offer_and_dispatch_trade`, `project_ledger_purchase`, `ledger_entries`, `write_action_economy_journal`, `pair_totals`, `conditional_joint_purchase`.
  - Upstream: Questless Board/Ledger; Caerness merchant.create_trade_offer/create_trade_contract/dispatch_trade_contract.
  - Preserve/verify: Already use native settlement. Validate exact economic consequences; do not install specialist ledger as authority.
- **ADAPT, L153–202**: `local_actor_sellers`, `local_market_lot`, `AccountOperations`, `accounts`, `meal_view`.
  - Upstream: Caerness merchant.authorized_enterprises, market reports, seeking offering; native stock.
  - Preserve/verify: Food availability is not independent inventory; ensure observer-accessible market options.
- **COMPOSE, L203–415**: `WorkScheduler`, `__init__`, `cfg`, `cash`, `qty`, `stock`, `transfer`, `event`, `install_work`, `market_filter`, `board`, `save`, `projection`, `sync_ledger`, `raw_available`, `raw_budget`, `eligible`, `refresh`, `work_plan`, `decide`, `job_action`, `prepare_frontier`, `advance`, `step`, `check`, `summary`.
  - Upstream: Caerness craft.create_production_order/process_order, merchant, opportunity, seeking; Questless contract engine.
  - Preserve/verify: Work scheduler refresh/step/advance hooks and policy duplicate native job provider partially; preserve paid-work causal edges, reservations, actual output and contract idempotency.
- **ADAPT, L416–478**: `main`, `material_aging_checkpoint`, `persist_material_aging`, `advance_material_aging`.
  - Upstream: Genesis Engine aging worker; native assets.
  - Preserve/verify: Unique material-aging projection and CLI; keep provenance.
- **COMPOSE, L479–546**: `council_settlement`, `balances`, `metallurgy_order`, `metallurgy_progress`, `buyer_offer_scores`, `competitive_procurement`.
  - Upstream: Caerness merchant, craft, opportunity; specialist council worker; Aevum.
  - Preserve/verify: Native paid settlement/crafting/proposals plus specialized voting/valuation.
- **ADAPT, L547–636**: `reservation_operation`, `reserve_procurement`, `reject_reservation_conflicts`, `historical_reservation_probe`, `reconcile_procurement`, `restore_reservations`, `persist_reservations`, `expire_reservations`.
  - Upstream: PopSim Economy reservation; native craft reservations and stock.
  - Preserve/verify: Inventory allocation must avoid double reservation; preserve atomic conflicts and expiry.
- **COMPOSE, L637–691**: `reconcile_work_lifecycle`, `fulfil_work_job`, `start_work_job`.
  - Upstream: Caerness craft.process_order, merchant/civilian native cash and stock; Questless lifecycle.
  - Preserve/verify: Work lifecycle tied to native production and ledger; preserve output/wage proof.
- **ADAPT, L692–822**: `historical_market_stat`, `historical_need_world`, `historical_procurement_world`, `refresh_need_contracts`, `historical_procurement_observation`, `local_stock_projection`, `post_external_procurement`, `present_procurement`, `open_procurement_contracts`, `advance_quest_projection`, `save_quest_projection`, `advance_procurement_projection`, `project_procurement_terminal`, `procurement_shortfall`.
  - Upstream: Questless contracts/needs/market; Caerness opportunity proposals; PopSim.
  - Preserve/verify: Historical scenario projections not native authority; audit call sites before dropping.
- **COMPOSE, L823–880**: `register_craft_order`, `production_consumed`, `production_produced`, `production_totals`, `register_aging_assets`, `native_asset_quality_search`.
  - Upstream: Caerness craft/create_production_order/process_order, opportunity.register_asset/create_search/discover_search.
  - Preserve/verify: Production/quality observations via authoritative owner; Genesis aging distinct.

### `rpg_world/environment.py`

Tests: `tests/test_environment.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **KEEP, L16–74**: `navigation_mask`, `actor_navigation_mask`, `public_room_mask`, `verified_public_room_mask`, `validate_navigation_path`.
  - Upstream: Brileta navigation and Autonomous World object layout.
  - Preserve/verify: Validate interior access and path/diagonal constraints; Caerness has regional routes, not tile-level geometry.
- **COMPOSE, L75–86**: `RegionalNavigation`, `route`.
  - Upstream: Caerness ecology.find_route_path/evaluate_route_leg/start_travel.
  - Preserve/verify: Already native route evaluation; preview must match native per-leg replanning and ceiling; no separate pathfinder.
- **ADAPT, L87–150**: `exploration_trace`, `stage`, `finish`, `leave_interior`, `Loop`, `__init__`, `enable_exploration`, `witness_account`, `compare_witness_accounts`, `discover_materials`, `worker`.
  - Upstream: Caerness ecology, belief; upstream worker; Brileta/Adventure.
  - Preserve/verify: Specialist layout and trace adapters; validate evidence and native travel.
- **EXTEND, L152–177**: `init`, `clock`, `advance`.
  - Upstream: Caerness simulation.advance_connection; Aevum.
  - Preserve/verify: Exploration setup fixture and subday clock; remove standalone advancement path once shared frontier can serve it.
- **COMPOSE, L178–353**: `layout`, `mask`, `path`, `find_room`, `move`, `perceive`, `map`, `create_claim`, `publish_evidence`, `run`, `verify_objective`, `retry`.
  - Upstream: Brileta pathfinding, Adventure cartography, Caerness belief/claims, Emergent RPG evidence.
  - Preserve/verify: Unique interior movement and cartographic causal evidence; keep exact permission and perception checks.
- **COMPOSE, L354–417**: `main`, `start_expedition`, `expedition_progress`, `expedition_role_checks`.
  - Upstream: Caerness ecology.start_travel/travel_plans; Loom checks.
  - Preserve/verify: CLI and travel/expedition projections; use native travel and health effects.
- **KEEP, L418–463**: `visible_path_objects`, `record_path_knowledge`, `known_objects`, `register_environmental_condition`.
  - Upstream: Brileta/Adventure/Autonomous World; Caerness ecology.add_environmental_condition.
  - Preserve/verify: Specialist tile/object perception and environmental condition adapter.
- **EXTEND, L464–482**: `current_actor_location`, `actors_colocated`, `start_report_guided_travel`.
  - Upstream: Caerness presence.assess_presence/actor_is_present_candidate, ecology.start_travel.
  - Preserve/verify: Settlement equality is not confirmed physical co-presence; existing callers include local message eligibility. Separate location-anchor, plausible contact and actual observed scene.
- **ADAPT, L483–534**: `validated_rooms`, `rooms_containing`, `layout_objects`, `property_projection`, `room_navigation_preview`, `move_actor_verified`.
  - Upstream: Brileta room/permission kernel; Caerness ecology._move_subject.
  - Preserve/verify: Interior projections and verification; no second world coordinates when regional.
- **EXTEND, L535–574**: `advance_until_actor_location`, `advance_travel_until_terminal`, `actor_present_at`, `colocated_pairs`, `note_local_actor`.
  - Upstream: Caerness ecology/process_due_ecology, presence.assess_presence; information.
  - Preserve/verify: Bounded native advancement and physical evidence; current actor_present_at/colocated_pairs overclaim precise presence. Require tracked encounter, exact scenes or probabilistic candidate only.

### `rpg_world/information.py`

Tests: `tests/test_information.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **COMPOSE, L6–38**: `EvidenceOperations`, `publish_evidence`, `create_claim`, `record_reply`.
  - Upstream: Caerness belief.ensure_claim/add_claim_evidence/grant_evidence/recompute_actor_belief.
  - Preserve/verify: Direct reply provenance with recipient access; shared evidence owner.
- **COMPOSE, L39–230**: `NewsScheduler`, `__init__`, `installed_news`, `install_news`, `origins`, `known`, `fresh_reports`, `news_candidates`, `exchange_bias`, `decide`, `news_action`, `advance`, `candidate_report`, `transmit`, `collect_news`, `scene`, `pending_news_cues`, `prepare_frontier`, `close_frontier`, `step`, `check`, `snapshot`, `summary_news`, `main`.
  - Upstream: Caerness information.process_information/expose_actor_to_rumour/actor_knowledge, interactions, belief; Age of Scribes and Maxim.
  - Preserve/verify: News scheduler is mostly specialist provenance, but native rumor/access already exists. Replace duplicate diffusion with native evidence + lineage; preserve receipt-derived work origin and no remote knowledge.
- **COMPOSE, L231–294**: `transmit_policy_report`, `read_espionage_state`, `advance_espionage`, `publish_correction`.
  - Upstream: Caerness belief, Age of Scribes rumor engine; Voidnodes specialist mission worker.
  - Preserve/verify: Maintain evidence/mission causal provenance, no independent clock.
- **COMPOSE, L295–449**: `transmit_map_report`, `search_replan`, `map_verification_objective`, `verification_check`, `loom_verification_preview`, `objective_decision`, `reconstruct_received_map`, `register_map_objective`, `pending_map_objectives`, `verify_map_with_evidence`, `infer_map_verification`, `accepts_claim`, `objective_actions`, `carry_rumor`.
  - Upstream: Caerness belief/claim evidence; Adventure cartography; Emergent RPG objective/knowledge; Aevum/Loom.
  - Preserve/verify: Unique verification objectives and cartographic evidence; avoid duplicated accepted-claim state.
- **COMPOSE, L450–504**: `record_claim_evidence`, `observe_testimony`, `publish_rumor_claim`, `publish_location_lead`, `observed_injury_inference`.
  - Upstream: Caerness belief.observe_claim and information; Age of Scribes; Emergent RPG.
  - Preserve/verify: Compare existing evidence grant/recompute wrappers with observe_claim; preserve reliability and provenance.
- **ADAPT, L505–660**: `assign_pending_investigation`, `assign`, `verify_pending_mission`, `synchronize_pending_mission`, `verify`, `infer_known_facts`, `anonymous_native_account`, `note_anonymous_observation`, `identity_reliability`, `publish_identity_allegation`, `claim_belief_envelopes`, `unverified_policy_vote`, `completed_anonymous_mission`, `mission_identity_review`, `anonymous_report_inference`, `observed_anonymous_report`.
  - Upstream: Caerness opportunity/claims/belief, specialist mission and inference workers.
  - Preserve/verify: Identity uncertainty and inference only from known observations; preserve no truth leakage.

### `rpg_world/story.py`

Tests: `tests/test_story.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **ADAPT, L24–110**: `StoryScheduler`, `__init__`, `story_installed`, `install_story`, `recognizer`, `world_projection`, `patterns`, `refresh_patterns`.
  - Upstream: Talktown native recognition; Caerness relationships, household, commercial_stock.
  - Preserve/verify: Specialist derived narrative patterns; no authoritative relationship table.
- **COMPOSE, L111–158**: `mood`, `learning_bias`, `candidates`, `decide`, `social_action`.
  - Upstream: One Sim emotion, Aevum; Caerness interactions.create_interaction, presence, decision_runtime.
  - Preserve/verify: Use actor-specific preferences + native interactions; replace competing social decision candidate path without losing appraisal.
- **ADAPT, L159–280**: `advance`, `collect_replies`, `visible_cues`, `scene`, `packet`, `finish_frontier_action`, `step`, `check`, `verify_full`, `summary_story`, `main`.
  - Upstream: Caerness interactions/turns.build_narration_envelope; One Sim and Maxim.
  - Preserve/verify: Story layer hook, reply evidence/appraisals and narrative observation; keep receipts, not new scheduler.
- **COMPOSE, L281–379**: `register_ritual_obligation`, `register_ritual`, `ritual_consequences`, `mediation_consequences`, `discovery_encounters`, `rivalry_mediation_decision`, `resolve_rivalry`, `mediation_feedback`, `apply_mediation_relationship_effects`.
  - Upstream: Caerness religion/relationships.record_relationship_effect/record_relationship_pair_effect; Aevum and Maxim.
  - Preserve/verify: Ritual obligation and native mediation effects; preserve observed rather than invented social results.
- **ADAPT, L380–473**: `manor_report_projection`, `manor_policy_snapshot`, `apply_manor_policy`, `present_joint_invitation`, `recognize_relationships`, `relationship_projection`, `social_interaction_candidates`, `resolve_dream_projection`, `knowledge_gated_encounters`, `match_discovery`, `observed_discovery_claim`.
  - Upstream: Caerness opportunity, relationships, belief; Talktown, Emergent RPG and specialist models.
  - Preserve/verify: Scenario projections, invitations, recognition and knowledge-gated encounters.

### `rpg_world/supply.py`

Tests: `tests/test_supply.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **COMPOSE, L26–111**: `RegionalSupplyOperations`, `__init__`, `supply_installed`, `supply_cfg`, `supply_event`, `install_supply`, `raw_budget`, `market_filter`, `subscribe`, `demand`, `move_money`, `procure`, `collect_supply`.
  - Upstream: Caerness merchant/logistics/seeking/aggregate_trade; Questless Board.
  - Preserve/verify: Regional supply policy and native shipments; avoid independent order/inventory/state before checking native equivalence.
- **COMPOSE, L112–219**: `market_signal`, `no_local_seller`, `delivery_offer`, `food_delivery`, `aid_offer`, `aid_action`, `decide`, `market_bid`, `tracker`, `tracker_payload`, `daily_needs`.
  - Upstream: Caerness merchant/market observation, logistics, health; Questless NeedTracker; Aevum.
  - Preserve/verify: Aid, food delivery, market bids and rolling demand observations; retain exact native settlement.
- **ADAPT, L220–278**: `advance`, `prepare_frontier`, `close_frontier`, `step`, `check`, `summary_supply`, `reconcile_supply_shipments`, `SupplyScheduler`.
  - Upstream: Shared Scheduler.advance/prepare_frontier/close_frontier; Caerness logistics/merchant.
  - Preserve/verify: Forward settlement flag through supply mixin; layer hooks, no independent scheduler.
- **ADAPT, L279–296**: `eligible_caravan_contracts`, `bounded_demand_offset`.
  - Upstream: Questless quote; validated demand projection.
  - Preserve/verify: Bounded specialist request only; no authoritative consumption.

### `rpg_world/upstream.py`

Tests: `tests/test_upstream.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **ADAPT, L5–150**: `source`, `run_worker`, `item_entitlement`, `material_aging_worker`, `majority_tally`, `mediation_challenge`, `compare_identity_accounts`, `identity_transmission_series`, `load_discovery_graph`.
  - Upstream: Pinned engine entry points, Python subprocess.
  - Preserve/verify: Source selection, isolated workers and material aging/identity/recognition adapters.
- **ADAPT, L151–436**: `main`, `repo`.
  - Upstream: Existing upstream specialist workers.
  - Preserve/verify: Dispatch to existing entry points; no independent implementation; measure genuinely used modes.
- **ADAPT, L437–484**: `load_cartography_api`, `cartography_owner`, `seeded_cartography`, `load_story_recognizer`.
  - Upstream: Adventure/Cartography, Talktown.
  - Preserve/verify: Load actual upstream algorithms; preserve RNG restoration and Python syntax conversion, not vendoring.
- **KEEP, L485–657**: `plan_source`, `worker_environment`, `run_bounded`, `archive_members`, `prepare_reviewed_sources`.
  - Upstream: Pinned archives, Python process and zip APIs.
  - Preserve/verify: Provenance, bounded execution, safe archive validation and dependency prep.
- **ADAPT, L658–711**: `object_codes_from_source`, `property_access_matrix`, `Sim`, `make_sim`, `install_engine_environments`.
  - Upstream: BAKERRRR property evaluation, Python venv.
  - Preserve/verify: Native property access adapter and isolated dependencies.

### `rpg_world/world.py`

Tests: `tests/test_supply.py` plus relevant scenario drivers and `tests/qualify_specialist_frontier.py`; replay/identity checks in `tests/qualify_universal_native.py`.

- **COMPOSE, L11–31**: `transfer_population`, `counts`.
  - Upstream: Caerness background_population.transfer_population; population_reconciliation.route_aware_transfer.
  - Preserve/verify: Already upstream movement; validate requested transfer both sides and extend identity membership before claiming complete migration.
- **COMPOSE, L32–56**: `import_external_buildings`, `register_instability_pressure`.
  - Upstream: Caerness civilian_life.create_building, politics.add_political_process.
  - Preserve/verify: Already native mutations; preserve external source metadata and transaction.
- **ADAPT, L57–71**: `register_site_layout`, `file_entitlement_case`.
  - Upstream: Native locations/law.file_case and law.add_case_evidence.
  - Preserve/verify: Layout bytes and entitlement evidence; no proven generic location creation API.

## Table ownership inventory

The 75 custom declarations are all in the same database, but shared storage does not prove single logical authority. Each group below is a current ownership decision and a deletion/normalization candidate; declarations may be repeated in tests by fixtures. Native tables are not to be deleted merely because their custom projection is removed.

| Custom table(s) | Disposition | Owner / overlap and verification gate |
|---|---|---|
| `explore_clock`, `sched_clock_events` | EXTEND / ADAPT | Native `world_state.current_day` plus half-hour remainder; event crossings are audit. Ensure one time authority, exact split advance, SQL timestamp parity. |
| `sched_biology`, `sched_biology_capabilities`, `sched_biology_needs`, `sched_biology_subtypes`, `sched_actor_biology` | EXTEND | Native actor types/life/health are authoritative; Aevum needs and capability configuration supplement them. No duplicate biological facts. |
| `sched_roster`, `sched_reconsider`, `sched_config` | EXTEND / ADAPT | Native actors/simulation_profiles and current subday due state; roster is an enrollment/clock projection. Delete mirror when query/receipt parity proved. |
| `sched_instructions`, `sched_collective_members`, `sched_collective_outcomes`, `sched_constraint_events` | EXTEND | Native goals/intentions/obligations/interactions own native progress. Custom external targeting, subday validity, identity receipts and constraints only. Collective member clone rows are a scalability/semantics risk. |
| `sched_activities`, `sched_actions` | EXTEND | Individual subday execution and receipt; native decisions/actions and counted payload activities overlap. The obsolete whole-cohort columns and fallback are removed in the current-schema patch; counted activities use actual subset membership/receipts. Full singleton/counted parity still required. |
| `sched_accounts`, `sched_collective_food_access`, `sched_economy_journal` | ADAPT | Native enterprises/possessions/stock/cash transfer own resources; mappings, permission and causally derived receipt only. No shadow balance. |
| `sched_learning`, `sched_perceptions`, `explore_memory`, `explore_learning` | ADAPT / COMPOSE | Native belief/access/memory and specialist Maxim/Aevum learning; keep learned reliability/outcome linkage, retire duplicate objective facts or timestamps. |
| `sched_population_groups`, `sched_group_reviews` | EXTEND | Native cohorts own census; custom schedule/explicit species rates and receipt. Replace independent mortality with representation-invariant lifecycle. |
| `sched_group_identities`, `sched_group_execution_membership`, `sched_native_identities`, `sched_background_uid_ranges`, `sched_background_retired_ranges` | EXTEND | Native background partitions/identity links and cohort memberships own native origins; custom range and ownership extension only. Eliminate row-per-UID and duplicated actor registry where equivalent; prove no identity loss. |
| `sched_need_states`, `sched_need_values`, `sched_actor_detail`, `sched_detail_events`, `explore_minds` | EXTEND | Aevum needs and compressed detail storage; native health/psych/embodiment own native conditions. Prove mode transitions preserve complete state and one owner. |
| `explore_sites`, `explore_rooms`, `explore_objects`, `explore_position` | KEEP | Unique bounded interior geometry and tile positions, linked to native locations; no parallel regional location. |
| `explore_runs`, `explore_stages`, `explore_visits`, `explore_maps`, `explore_reports`, `explore_objectives`, `explore_checks` | ADAPT / KEEP | Specialist trace, cartographic evidence and verification; native claims/access and opportunities remain authority for general knowledge and objectives. |
| `work_config`, `work_sites`, `work_contracts`, `work_jobs`, `work_events`, `work_cooldowns` | COMPOSE / EXTEND | Questless contract terms and local paid-work calibration, native craft orders, enterprises and transfer receipts; remove duplicated contract status only after preserving contract-specific obligations, wages and retry behavior. |
| `procurement_reservations` | ADAPT | PopSim reservations vs native craft reservations/commercial stock; prove no double reservation or resource use. |
| `material_aging_state`, `material_aging_assets` | KEEP / ADAPT | Genesis Engine material state linked to native assets; no duplicate objective quality authority. |
| `story_config`, `story_patterns`, `story_pattern_changes`, `story_contacts`, `story_appraisals`, `story_packets`, `story_deliveries` | ADAPT | Talktown/One Sim derived recognition/appraisal and delivery audit; native interactions/relationships/beliefs own objective social effects. Avoid duplicated state and separate lifecycle. |
| `supply_config`, `supply_listings`, `supply_orders`, `supply_events`, `supply_need_days`, `supply_tracker`, `supply_aid` | COMPOSE | Native merchant offers/trade contracts, logistics shipments, possessions, enterprises; Questless persistent needs projection and observed aid only. Compare status, due dates and quantity fields before removing overlap. |
| `news_config`, `news_origins`, `news_contacts`, `news_access`, `news_deliveries` | COMPOSE / EXTEND | Native information_claims, claim_evidence, actor_evidence_access, actor_beliefs and interactions already own access; specialist lineage/hops, receipt provenance and dedup only. |
| `espionage_state` | ADAPT | Specialist mission state scoped to common tick; native evidence must be published only on observed outcome. |

No authoritative table has yet been deleted. Do not remove actual state or weaken integrity checks to achieve a metric.

## First consolidation and next verification gates

1. Commit `998151b4b3139281729032c06e3bb2ee4616162e` replaces two custom native SQL registration operations with `engine.continuity.create_cohort` and `engine.continuity.add_cohort_member`. Native defaults match pinned schema (empty shared context, active status, significance .5, null left day); group identity allocation still stays with the integration. The specialist-frontier qualification asserts the native cohort values and the single stable membership on repeated resolution. All three workflows passed on this commit: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52882252162), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52882252160), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52882252222). 353 routine tests passed. Two native registration APIs reused; implementation line count increased by one physical line; zero custom tables removed.
2. The next patch fixes supply-layer settlement forwarding with a regression through supply and news cooperative dispatch. This is a functional bug, not a new scheduler. All three workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52883209623), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52883209591), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52883209585). 354 routine tests passed, including the new forwarding regression. No new scheduler or state table.
3. This patch deletes five unreferenced obsolete population helpers (`load_physiological_subsets`, `store_physiological_subsets`, `extract_physiological_member`, `reconcile_physiological_subsets`, `advance_stored_physiological_subsets`) and drops three otherwise unused imports from runtime.py. Exact all-repository call-site searches found no callers of the five helpers. 62 physical implementation lines removed, 0 added; 7,723 total implementation lines. Current identity-aware membership and physiology kernels, including production-used pure partition functions and all existing tests, remain intact. All three workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52884149139), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52884149202), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52884149247). 354 routine tests passed.
4. Remove the obsolete whole-cohort activity row and fallback. Counted activity ownership is already in `sched_group_execution_membership`; counted instruction selection now requires subset receipts. The regression uses real membership, scheduling, physiology advancement and completion; one subset earns a receipt and the other is still eligible, then rollback/replay reproduces the same state. The current schema drops obsolete cohort/instruction columns and cohort uniqueness index from `sched_activities`; no legacy migration. Six physical runtime lines removed, 7,717 total implementation lines. All three workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52885081872), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52885081857), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52885081938). 354 routine tests passed; native instruction replay and actual specialist-frontier qualifications passed.
5. Replace explicit two-stage grant/recompute in `EvidenceOperations.record_reply` with native `belief.observe_claim` (same exact reason/day/weight), preserving both participants' accessible evidence.
6. Extend native candidate filtering and permanent-identity randomness; then migrate counted and identified execution ownership. Do not claim universal behaviour before actual parity tests pass.

Required regression gates: deterministic independent replay; long vs split advance; counted vs singleton execution effects; active activity handoff in both directions; viewpoint independence; conservation and exactly-once mortality/migration; external requests survive representation; rollback of state/allocator; resource transfer conservation; no knowledge without accessible evidence. Add negative fixtures for failure, interruption, unavailable actors/resources and impossible presence.

5. Replace `EvidenceOperations.record_reply`'s duplicated evidence grant and belief recomputation with pinned Caerness `belief.observe_claim`, which calls the same native functions with identical day, reason, access kind and weight. Belief updates are no longer inside the assertion. Add a focused routine test verifying evidence provenance and observation for both participants. No implementation line delta; 7,717 total implementation lines (net −67 from baseline), five unused functions removed, three direct native APIs reused, no custom tables or scheduling classes added or removed. All three workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52885834307), [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52885834246), [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/52885834202).

6. Prevent individual physiology from advancing living counted-owned materialised actors. `advance_actor_minds` reads the existing authoritative execution owner; `Scheduler.check` permits roster absence for counted owners and rejects duplicate roster ownership. Regression verifies exclusion and re-enrolment when ownership changes. This establishes one physiology owner, not full native review ownership or a bidirectional handoff. All workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52887073192), [portable](https://github.com/n-a-m-e/rpg-world/actions/runs/52887073191), [DoltLite](https://github.com/n-a-m-e/rpg-world/actions/runs/52887073099); 356 routine tests passed.

7. Settle due individual activities and counted contiguous identity spans in one frontier ordered by `(origin,partition_id,uid)`. Use the shared basic outcome handler and native resource debit. Partial portions are awarded to the earliest permanent identities; merge equivalent states only after settlement. Regression exercises a materialised UID between two counted UIDs competing for a real scarce grant, partial receipts and rollback. This does not yet unify candidate generation or all specialist actions. All workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52887920528), [portable](https://github.com/n-a-m-e/rpg-world/actions/runs/52887920570), [DoltLite](https://github.com/n-a-m-e/rpg-world/actions/runs/52887920025).

8. Route counted mortality for permanently linked native actors through pinned `household_life.mark_actor_deceased`, retain batched retirement and mark native cohort membership former. The same census delta retires the identity exactly once. Actual native qualification exercises linked counted death, one native life event, removal of the native review profile, zero final population and rollback. This does not yet make mortality hazard independent of representation. Includes a single-query join to retrieve permanent identity keys at the settlement frontier instead of one lookup per due actor. All workflows passed: [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52889005895), [portable](https://github.com/n-a-m-e/rpg-world/actions/runs/52889005891), [DoltLite](https://github.com/n-a-m-e/rpg-world/actions/runs/52889005822). The native specialist qualification executed the linked mortality fixture without failure.

9. Distinguish a pending action from an earned one-shot instruction receipt. Pending action records reserve selection without setting `consumed_action`; only explicit successful outcomes set the receipt, and unfilled/invalidated/interrupted or unknown statuses do not. Reuse existing `sched_actions`, with an indexed in-flight lookup. Native conditional-sleep qualification waits for actual completion; direct resource-debit regression verifies a successful effect after failed attempts; autonomous counted activity handoff no longer requires a collective instruction. Native generic competence/time-skip completion and native decision-domain proof still need upstream qualification before reuse. CI pending.

This document is intended to be updated with commit SHA, actual CI results, lines removed/added (not merely estimated), functions/classes and tables removed, native APIs reused, and outstanding limitations after each verified small change.
