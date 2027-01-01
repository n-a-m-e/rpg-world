# Universal actor implementation roadmap and tracker

See [architecture](universal-actor-architecture.md).

Inventory: 180 capability and qualification goals. Keep active IDs stable; merge overlapping goals without losing requirements. Pending means unassessed for porting, not absent native functionality. Implementation and qualification are independent; never wait for qualification to continue.

Mandatory constraints: no new modules, execution engines, duplicate functions, abstraction layers, duplicate state, compatibility wrappers, upstream patches or speculative functionality. Modify existing code and callers, remove superseded code, minimise code growth. Do not introduce replacement architecture. No backward compatibility, legacy APIs, schemas, commands, fixtures, migration paths or historical reference implementations are required. Remove obsolete paths and references rather than preserving them; retain current functional and deterministic replay coverage. Exact rollback of worlds produced by the current implementation remains mandatory. Record blockers rather than bypassing these constraints.

## Primary objective and universal protagonist roadmap

Create a deterministic, autonomous world in which any individual or group can become the currently controlled protagonist, with access to all applicable native capabilities of Caerness and complementary integrated engines through representation-independent execution.

Caerness remains authoritative for world state. RPG World is a minimal integration and orchestration layer connecting the existing engines, not a simulation engine. Reuse applicable functionality from all integrated engines, with Caerness retaining authoritative state and timeline. Prefer direct native calls; use existing integration code only to connect inputs, outputs, targeting, state ownership and scheduling. Reimplement engine functionality only when absolutely necessary: first inspect all applicable integrated engines, establish the concrete missing capability or incompatibility, and document why direct reuse or generalising existing integration cannot satisfy it. Any unavoidable implementation must be minimal, within existing code and constraints, and must not create competing authority. If impossible, record a blocker. An individual is a population of one. Capabilities depend on actual species, attributes, skills, resources, knowledge, circumstances and authority, never on storage representation or camera selection. Resolution changes computational detail, not behavioural rules or capability access. Observation and instruction are independent; any number of eligible targets may receive instructions simultaneously while all participants retain autonomy. One permanent identity, one execution owner, one authoritative timeline. Identical initial state, configuration, seed and ordered inputs must reproduce identical canonical outcomes; restore any historical tick and branch reproducibly. These are requirements, not claims of current implementation.

The seven batches below define implementation priorities, not rigid gates. Implement related cross-batch goals together whenever needed to complete native functionality, avoid temporary code or reduce duplication. Goal IDs remain stable. Continue existing work without restarting. Each step is an entire substantial functional batch combining related goals, native capability integration and removal of superseded paths, not isolated micro-changes. Implement as much of the batch as dependencies permit. Port and consolidate together; consolidation alone is not the objective. Integrate native domain capabilities as soon as their essential dependencies exist. Do not turn Batches 1 and 2 into prolonged architecture-only phases: deliver real gameplay capabilities as vertical slices across batches, resolving only the prerequisites they actually need. Prioritise native entry points and universal targeting, permanent identity and atomic ownership, autonomous decisions and physiological scheduling, native action effects, and deterministic persistence. Expand capability coverage and remove redundant RPG World code concurrently. Ownership, determinism, representation independence, lossless continuity and avoidance of unnecessary expansion are requirements throughout, not deferred milestones. Track elapsed execution time, peak memory, participant expansions and workload size throughout; compare equivalent workloads and investigate regressions without waiting for benchmarks.

### Engine responsibilities and authority

The following are candidate responsibilities, not claims of installed or working integration. At the start of each relevant batch, verify actual integrated engine inventory, pinned revisions, callable native entry points and state/execution ownership. Replace candidate assignments with confirmed sources as capabilities are integrated; do not claim an engine is integrated merely because it is listed. Verify pinned engine availability and exact native operations before assigning a capability. Prefer Caerness where it already supplies equivalent functionality; do not introduce another engine merely to duplicate it.

| Engine | Candidate responsibility |
|---|---|
| Caerness | Authoritative world, identity, timeline, decisions, actions, economy, relationships and lifecycle |
| Autonomous World | Complementary population, animal, monster and settlement mechanisms |
| BAKERRRR | Adaptive attention and computational urgency |
| Ethosutra | Deterministic event scheduling mechanisms |
| World History Simulator | Efficient population processing |
| DoltLite | Persistence, rollback and branching |
| RPG World | Minimal input/output, targeting and coordination glue |

For every integrated capability establish one execution owner and one authoritative state owner; reuse native data and operations, not mirrored simulation state. All participating engines must share the authoritative causal timeline, stable identity ordering and reproducible random inputs. Coordinate native effects atomically using existing transactions and persistence; restore all outcome-relevant engine state, pending events and random state on rollback. If an engine cannot participate deterministically without competing authority, do not enable it; record the concrete blocker. No new coordinator, abstraction or persistence layer.

### Non-blocking CI and qualification policy

Check latest relevant CI results once before each batch. Ignore queued or running checks and proceed immediately; never wait for, repeatedly poll, or synchronously monitor tests, CI, builds or qualification. Trigger validation asynchronously where available and continue implementation without waiting. Fix unresolved completed failures, including pre-existing failures, before unrelated work; disregard superseded failures resolved by later successful runs. Never disable tests, weaken assertions or bypass validation. If a failure cannot be resolved within constraints, record the blocker and continue independent work where safe. Review completed results at the next batch boundary. No standalone CI restoration milestone or exhaustive intermediate qualification gate; pending qualification is not verification.

### Standard porting procedure

1. Audit applicable capabilities across pinned integrated engines; identify native source, inputs, effects and authoritative state. Match them to existing goals and add only confirmed missing applicable capabilities.
2. Start from native execution, not existing RPG World implementations. Use native functionality directly wherever possible. Generalise existing integration only where required for universal targeting, autonomy or representation independence. For each touched RPG World function classify it as necessary glue (retain and minimise), native equivalent (replace with direct native call), duplicate state or behaviour (remove), unnecessary abstraction (remove), obsolete functionality (delete), or essential native gap (justify minimal necessary code or record blocker). Do this during porting, not as a separate exhaustive audit.
3. Connect native execution to the existing authoritative clock, identity, transactions and receipts; never duplicate engine behaviour or state. If native functionality cannot be reused, document the concrete necessity before implementing the smallest possible integration-specific change within existing constraints.
4. Preserve deterministic continuity and actual consequences. Use native individual execution when compressed equivalence is unproven; optimise equivalent compressed execution without changing outcomes.
5. Remove superseded code and obsolete references as part of delivering each capability; do not preserve compatibility or reference implementations.
6. Trigger applicable qualification asynchronously and record current evidence and blockers; continue without waiting.

Use direct remote GitHub access only; never materialise, download, extract or automatically attach files.

### Qualification and tracking

Compare complete canonical logical state, not necessarily raw storage bytes: identities, needs, resources, skills, memories, relationships, instructions, activities, deadlines, events and receipts. Test singleton versus population of one; N singletons versus counted N; mixed representation; promotion and demotion mid-activity; group versus equivalent individual instructions; autonomous versus instructed identical action effects; camera independence; stable participant ordering; time-increment independence; scarcity; combat and mortality; restart; rollback/replay and reproducible branching. Qualify scale and long-duration operation. Track current native source, individual/group execution, autonomous/instructed invocation, compression equivalence, replay qualification and blockers independently. Keep only current functionality, remaining work and latest applicable validation evidence; no historical commit narratives or legacy reference requirements. For each goal distinguish native functionality identified, integrated, individual/group support, autonomous/instructed support, representation equivalence, deterministic replay and superseded code removal; record each as applicable with evidence, pending or blocked rather than inferring verification. Documentation, native source discovery and custom code volume are not functional progress. Measure delivered native capabilities accessible through universal targeting, autonomous and instructed execution, real authoritative consequences, eliminated duplicate simulation logic and equivalent-workload resource usage. Record current evidence of the actual entry point and state/execution owner; do not upgrade implementation status merely for discovering a native function.

Final acceptance campaign: control a farmer travelling to town, a trading caravan, a hunting wolf, an army defending territory and a settlement managing supplies in the same world. Advance one month while everyone remains autonomous. Observe a soldier's actual injuries, memories, skills and relationships; return to army control without state loss. Roll back before battle, replay identical instructions and verify identical outcomes, then branch with a changed instruction.

## Tracking rules

Each goal appears once in its primary batch. Cross-batch dependencies use goal IDs. The status and evidence in each row are authoritative; no separate checklist or status copy. Implementation: pending, in progress, implemented, blocked, or not applicable (with reason). For each goal record native availability in its dedicated field: available directly, integration required, native gap, unassessed, or not applicable (qualification-only goals). A native gap requires evidence from applicable engines; do not assume a gap from missing RPG World code. Directly available functionality counts as implemented only when accessible through the required universal execution path. Qualification: not started, pending, running, passed, failed, blocked, or not applicable. Mark implemented only when applicable native functionality is integrated; mark passed only with sufficient current evidence. Partial regression passes do not establish full qualification. Audit pinned native capabilities across all integrated engines and actor types against this inventory as part of each batch; add missing applicable goals with stable IDs, not speculative features. Record specific prerequisite IDs and actionable blockers where known. Native module names are investigation targets, not proof of functionality. Removal of duplicate code is part of capability delivery, not an independent development phase. Investigate upstream limitations only when they block required functionality. Record upstream limitations rather than inventing parallel implementations.

## Batch 1 — Engine integration and universal characters

**Permanent identity and ownership (P0).** Reuse background_population, person_ecology, population_reconciliation, resolution_controller and household_life; allocate permanent identities at birth, retire at death, transfer ownership atomically, prevent duplicate execution and order by permanent identity. Every living character has exactly one identity and execution owner.

**Universal capabilities and targeting (P0).** Admit individuals, groups and subsets using actual capabilities and authority; deduplicate overlapping membership. Reuse native embodiment and capability admission; use native singleton execution for unqualified compressed effects. Representation alone never rejects an otherwise feasible action.

**Remove privileged player behaviour (P0).** Investigate player, actions, turns, simulation, memory, interactions and embodiment; remove player-specific autonomy, memory, interaction and combat exceptions; generalise existing action entry points. Changing observation alone leaves authoritative outcomes unchanged.

**Lossless adaptive resolution (P0 throughout).** Reuse native promotion/demotion and existing engine compression before considering minimal necessary integration changes; preserve needs, memory, skills, relationships, activities, instructions, deadlines and randomness. Split only when meaningful state diverges; recombine equivalent states losslessly. Avoid unnecessary expansion; use native detailed execution when compressed equivalence is unproven. Representation changes preserve canonical outcomes.

Current continuation: confirm actual engine inventory and native entry points for the next capability; investigate existing engine identity, resolution and ownership mechanisms before changing RPG World census or scheduling. Resolve linked counted membership, native review exclusion and atomic reverse ownership transfer (A09, G10, G11) using native operations wherever possible. Connect universal targeting (C02, C03) and receipt lineage to native execution. Retain native singleton fallback and deliver applicable native gameplay capabilities concurrently.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| A01 | Remove designated player dependency | Candidate: Caerness: identity, embodiment, population | unassessed | in progress | pending | Native player release at installation and advancement exists; remove remaining privileged behaviour and qualify restoration. Delivery requires remove obsolete player-specific integration.  |
| A02 | Universal actor identity | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A03 | Permanent character identities | Candidate: Caerness: identity, embodiment, population | unassessed | in progress | pending | Permanent native actor link verification moved into existing authoritative member resolver for both direct and batch materialisation. |
| A04 | Population-capable actors | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A05 | Nested actor membership | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A06 | Overlapping social membership | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A07 | Universal actor capabilities | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A08 | Separate social identity from computational membership | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| A09 | Exclusive biological execution ownership | Candidate: Caerness: identity, embodiment, population | unassessed | in progress | pending | Shared inventory validates unique handles and complete living native coverage; run 899 passed 412 routine tests, opening enrolment of 782 actors and seven-day replay; full specialist qualification pending after obsolete import correction. Atomic execution transfer outstanding. Delivery requires remove redundant population authority.   Native latent lineage validation consumes its existing ownership projection without per-person lineage queries; qualification pending. Universal ownership verification now invokes existing living latent coverage validation; unsupported latent lineage fails explicitly rather than silently passing inventory verification. Qualification pending. Permanent native origin verification is unconditional, including actor-free snapshots; qualification pending.  CI run 913/53079714946 reported two fixture/contract errors; a19f0a9 and 606c008 align native lineage fixture and strengthen shared snapshot and failure propagation tests. Requalification pending. |
| A10 | Personal, per-member and collective state scopes | Candidate: Caerness: identity, embodiment, population | unassessed | pending | not started | — |
| B05 | Capability-based action eligibility | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Shared capability_decision and model_allows_activity for native and counted candidates; exact food eligibility; |
| C02 | Individual instruction targeting | Candidate: Caerness: agency, decisions, embodiment | unassessed | pending | not started | — |
| C03 | Population instruction targeting | Candidate: Caerness: agency, decisions, embodiment | unassessed | pending | not started | — |
| C05 | Instruction authority and priorities | Candidate: Caerness: agency, decisions, embodiment | unassessed | pending | not started | — |
| F10 | Biological state continuity across representation changes | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| G01 | Permanent identity allocation and reservation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Existing permanent identity allocator returns the actual reserved UID interval to initial cohort creation and demographic births; removed independent newborn UID prediction. Native birth integration remains outstanding; |
| G02 | Complete background identity coverage | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Inventory includes unlinked singleton native latents; routine regression passed. Autonomous execution and reservoir overlap reconciliation outstanding. |
| G03 | Human population participation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G04 | Animal population participation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G05 | Monster population participation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G06 | Native identity reconciliation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Direct and batch materialisation now register permanent origins through existing roster refresh rather than duplicate direct reconciliation. Native registration now retrieves cohort and background origins in one ordered projection rather than separate queries per actor; latent origin handling retained. |
| G07 | Computational splitting | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G08 | Computational merging | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G09 | Lossless materialisation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Direct member resolution owns collective instruction synchronization for existing actors and inherited state for newly materialised actors; removed redundant post-resolution refresh. Batch inheritance unchanged; |
| G10 | Lossless dematerialisation | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Aggregate detail avoids allocating unlinked actors. Reverse ownership blocked by counted census actor IS NULL versus native identity link requiring actor reference. Pinned Caerness b118590 engine/resolution_controller.py review_entity and _sync_sim_tier retain history but only change resolution and cadence, not execution ownership. Existing population.py _resolve_group_member returns linked actors before extracting counted state; reverse transfer must generalise this path together with census validation, native review exclusion and atomic state restoration. No lossless reverse native operation established; retain detailed execution until equivalence is supported.; b483da6 consolidates resolved and anonymous living census counts into one identity projection, preserving linkage semantics; qualification pending.  Demographic advancement now consumes the same canonical group census projection; reverse ownership remains outstanding.  Store and load now share the existing membership validator inside the write savepoint (be93704); duplicate census query removed. Reverse transfer remains outstanding; qualification pending. |
| G11 | Atomic execution ownership transfer | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| G12 | Reuse lossless native population compression | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Identified membership and full-state compression retained; specialist qualification now writes only canonical store_identified_group_execution (obsolete import and duplicate write removed). Run 899 passed compressed sleep, idle, selective fallback and scarce/collective feeding parity with exact replay; later species/group stage failed on obsolete import, corrected in 395ca3f; full qualification pending. |
| G13 | Identity interval management | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Existing compressed membership read/write validation retrieves contiguous permanent UID ranges directly from the census rather than enumerating singleton intervals in Python; database still scans census rows. |
| G14 | Selective participant expansion | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | in progress | pending | Explicit and batched automatic detail selection share existing auto_detail_mode; counted scheduling eligibility uses census existence rather than administrative detail counts. Ownership transfer remains pending; Compressed admission and idle reconsideration ignore expired, cancelled and interrupted requests, matching native request lifecycle eligibility; future requests remain conservative blockers. |
| G15 | Representation-independent outcomes | Candidate: Caerness: background_population, person_ecology, resolution_controller | unassessed | pending | not started | — |
| H04 | Identity retirement | Candidate: Caerness: household_life, population_reconciliation | unassessed | in progress | pending | Ecological and native mortality now retire identities through existing reconcile_group_deaths. |
| H05 | Population census reconciliation | Candidate: Caerness: household_life, population_reconciliation | unassessed | in progress | pending | Shared death reconciliation preserves single census adjustment: demographic reviews settle combined births and deaths; external native deaths decrement directly. Native death reconciliation settles census once per affected cohort rather than per retired member; native membership consequences retained. Compressed native lifecycle remains blocked by actor-centric upstream operations; Demographic reviews validate opening native census against living permanent identities, avoid detail projection for demographic arithmetic, reuse closing count and remove redundant census count in verification. |
| O02 | Select any actor or group as instruction recipient | Candidate: Caerness / RPG World: native input/output glue | unassessed | pending | not started | — |
| O03 | Actor-specific observation requests | Candidate: Caerness / RPG World: native input/output glue | unassessed | pending | not started | — |
| O04 | Subjective perspective without player designation | Candidate: Caerness / RPG World: native input/output glue | unassessed | pending | not started | — |

## Batch 2 — Native autonomous execution

**Universal decisions and instructions (P0).** Reuse decisions, decision_runtime, adaptive_planning, agency and embodiment; unify candidate generation, scoring, selection and external selection auditing; persist goals, constraints, deadlines, cancellation and progress. Long instructions retain eating, sleeping and other autonomy. Equivalent singleton and counted targets generate and select equivalent decisions.

**Physiology and activity execution (P0).** Inspect native equivalents before retaining or replacing existing select_activity, complete_actor_activity, complete_action, consume_possession, reward_need and learn; unify needs, timing, start, persistence, interruption, completion, scarcity and receipts; remove remaining synchronous and counted duplication. Equivalent participants experience identical consequences.

**Scheduling, deterministic randomness and persistence (P0).** Investigate process_registry, simulation, timeskip, background_population._draw and person_ecology._score; one causal clock, stable event ordering, identity-based draws and event-driven wakeups; preserve deadlines on restart and rollback. Equivalent time increments and representations yield identical outcomes. Reuse current persistence/DoltLite for atomic transactions, crash recovery, exact rollback and reproducible branching; restore pending activities, instructions, deadlines and identity allocators. Resolve simultaneous resource contention in permanent identity order. N04–N10 are implementation goals here; final campaign qualification remains in Batch 7.

Current continuation: connect native decision, physiology, scheduling and deterministic persistence entry points; replace redundant RPG World behaviour rather than extending it. Finish remaining native/count execution gaps using existing engine mechanisms first. Exploration clock mode belongs with Batch 3. Resolve completed CI failures under the non-blocking policy.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| B01 | Native actor context construction | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Existing native context and candidate generation now used by the existing selector for all living native actor types; counted context remains separate. |
| B02 | Expose native candidate generation across representations | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Existing basic and food candidate builders shared; scoring now applies memory projection centrally; specialist candidate discovery remains native-only. Delivery requires remove redundant decision paths. Shared highest-utility selection; remaining decision paths unassessed. |
| B03 | Reuse native deterministic decision selection | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Highest-utility selection integrated; native bypass remains. |
| B04 | Reuse native stable decision tie-breaking | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Shared lexical tie-break used for activity and investigation selection. |
| B06 | Physiological decision priorities | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Existing urgent_choice and activity_interruption retained; counted food feasibility now checks exact eligible candidates; broader physiology remains. |
| B07 | Personality and preference scoring | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Existing score_activity_candidates applies personality and learned preferences through one scoring entry point; native review scoring remains distinct. |
| B08 | Health-adjusted decisions | Candidate: Caerness: decisions, decision_runtime | unassessed | pending | not started | — |
| B09 | Learned preferences | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Moved existing learned-preference projection into shared score_activity_candidates; both storage paths supply existing verified memory; |
| B10 | Subjective knowledge constraints | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Native information-bounded candidate generation retained for all living native actor types; counted subjective knowledge not yet ported. |
| B11 | Remove resolution-dependent behaviour | Candidate: Caerness: decisions, decision_runtime | unassessed | in progress | pending | Removed model/instruction and character-type selection bypasses; existing ACTIVE candidate tier and stable utility selection used for all living native actors; review cadence and counted execution remain distinct. |
| C01 | Common instruction admission | Candidate: Caerness: agency, decisions, embodiment | unassessed | in progress | pending | Shared individual/cohort admission, stale-state guard and idempotent retry; snapshot/retry regression passed. Native targeting and representation qualification outstanding. |
| C06 | Persistent goals and constraints | Candidate: Caerness: agency, decisions, embodiment | unassessed | in progress | pending | Existing native goal synchronization respects interrupted instruction lifecycle as well as expiry and cancellation; |
| C07 | Long-duration instructions | Candidate: Caerness: agency, decisions, embodiment | unassessed | pending | not started | — |
| C08 | Instruction interruption and cancellation | Candidate: Caerness: agency, decisions, embodiment | unassessed | in progress | pending | Shared cancellation and autonomy resumption; native goal synchronization follows cancellation. Interruption migration outstanding. |
| C09 | Instruction progress and deadlines | Candidate: Caerness: agency, decisions, embodiment | unassessed | pending | not started | — |
| C11 | Verified instruction completion | Candidate: Caerness: agency, decisions, embodiment | unassessed | in progress | pending | Live and restored counted receipts use existing complete_action and activity_earns_receipt for one-shot instruction consumption; unmaterialised receipt storage remains separate. Collective stay observations now exclude interrupted requests and select eligible stay terms directly without JSON projection. |
| D01 | Universal activity selection | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Shared select_activity owns admission, selection, instruction attribution and interruption metadata; all admission uses scheduled participants. Candidate generation and execution equivalence outstanding. |
| D02 | Activity participation | Candidate: Caerness: actions, native domain resolvers | unassessed | pending | not started | — |
| D03 | Activity start and opening context | Candidate: Caerness: actions, native domain resolvers | unassessed | pending | not started | — |
| D04 | Activity duration | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Shared frontier_duration and waking_duration apply activity timing and sleep scaling; qualify native/count equivalence. |
| D05 | Running activity persistence | Candidate: Caerness: actions, native domain resolvers | unassessed | pending | not started | — |
| D06 | Activity interruption | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Existing shared effect dispatcher now produces the same interrupted outcome for native and counted settlement; Counted interruption and completion now use the same effect and receipt path; completion eligibility evaluated once per equivalent state rather than per identity interval. Completion gate reuses existing interruption policy for death and travel; location change remains a completion constraint. |
| D07 | Completion validation | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Shared complete_action and closing frontier validate phase, feasibility, interruption and receipt; qualify all participant representations. |
| D08 | Invoke native action resolution and authoritative effects | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Native possession debit and common frontier settlement integrated for meal, work, social, news, supply, market, family, sleep and idle. Counted specialist effects remain unsupported; use native execution. Exploration run/retry clock mode requires integration in Batch 3. Delivery requires remove redundant activity paths. Concurrent frontier is the sole scheduler admission path; Scheduler.step, round-robin, isolated midnight admission and non-exploration specialist clock switches removed. Routine, native instruction replay, DoltLite and portable checks passed before latest activity changes; latest qualification pending. Integrate exploration clock mode in Batch 3; qualify native and counted specialist effects. Resume identity/ownership/targeting. |
| D09 | Personal and collective effect allocation | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Existing native possession debit shared for individual and counted portions; removed separate inherited food settlement function. Removed completion eligibility bypasses for uncaptured counted meals and inherited native meals; both revalidate current candidates and capabilities before resource debit. Existing origin grant restrictions retained. Removed unreachable absent-food fallback after counted meal eligibility validation. |
| D10 | Resource scarcity handling | Candidate: Caerness: actions, native domain resolvers | unassessed | pending | not started | — |
| D11 | Activity receipts | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Shared complete_action persists receipts; action_receipt validates exact read-only results. Qualify counted and native receipt equivalence. |
| D12 | Outcome feedback and learning | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Native held and granted food share reward and learning execution; counted food now uses existing learn method with its existing snapshot storage. Counted food settlement now uses existing reward_need alongside shared learn; physiological reward mutation consolidated, storage remains representation-specific. |
| D13 | Next-decision scheduling | Candidate: Caerness: actions, native domain resolvers | unassessed | in progress | pending | Shared idle event eligibility and concurrent frontier admission; qualify native review deadlines and counted scheduling. |
| E01 | One authoritative simulation clock | Candidate: Caerness: process_registry, simulation | unassessed | pending | not started | Delivery requires remove redundant schedulers.  |
| E02 | Subday activity timing | Candidate: Caerness: process_registry, simulation | unassessed | in progress | pending | Shared frontier tick calculation and elapsed advancement; qualify subday timing across representations. |
| E03 | Native world process integration | Candidate: Caerness: process_registry, simulation | unassessed | pending | not started | — |
| E04 | Reuse native event-driven actor reviews | Candidate: Caerness: process_registry, simulation | unassessed | in progress | pending | Shared idle event eligibility entry point; native ungated providers retain bounded attention; native review cadence remains separate. |
| E05 | Physiological wake events | Candidate: Caerness: process_registry, simulation | unassessed | in progress | pending | Shared physiological idle eligibility and sleep duration scaling; wake storage remains representation-specific. |
| E06 | Resource availability wake events | Candidate: Caerness: process_registry, simulation | unassessed | pending | not started | — |
| E07 | Instruction deadline events | Candidate: Caerness: process_registry, simulation | unassessed | in progress | pending | Subday wake eligibility now respects instruction time windows and ignores inactive stay constraints. |
| E08 | Activity completion events | Candidate: Caerness: process_registry, simulation | unassessed | in progress | pending | Persisted sched_activities finish through due settlement frontier; qualify completion events. |
| E09 | Stable execution ordering | Candidate: Caerness: process_registry, simulation | unassessed | pending | not started | — |
| E10 | Resolution-independent deadlines | Candidate: Caerness: process_registry, simulation | unassessed | pending | not started | — |
| F01 | Hunger and nutrition | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| F02 | Eating and food access | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| F03 | Fatigue and sleeping | Candidate: Caerness: native physiology | unassessed | in progress | pending | Sleep derives from persisted activity coverage and native duration; concurrent sleep/idle regression passed; population-wide qualification pending. |
| F04 | Idle and recovery activities | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| F05 | Reuse native physiological advancement | Candidate: Caerness: native physiology | unassessed | in progress | pending | Shared awake/sleep physiology and closing family reward; mind progression and concurrent replay regressions passed; population-wide qualification pending. |
| F09 | Need thresholds and urgent interruptions | Candidate: Caerness: native physiology | unassessed | in progress | pending | Counted sleep interruption and compressed admission now check exact food capability; native and counted resource discovery remains distinct. |
| N01 | Permanent identity-based execution ordering | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N02 | Deterministic activity outcome randomness | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N03 | Authoritative transactions | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| O01 | Actor-independent instruction submission | Candidate: Caerness / RPG World: native input/output glue | unassessed | in progress | pending | Removed isolated explicit choice command and moved stale-world guards to existing instruct; native/group admission and concurrent effects qualification pending. |
| O06 | Time advancement requests | Candidate: Caerness / RPG World: native input/output glue | unassessed | in progress | pending | advance and simulate_tick use shared elapsed world ticks and persisted deadlines. Recovery and concurrent replay regressions passed; scale qualification pending. |

| N04 | World-state checkpoints | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N05 | Exact rollback | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N06 | Alternative timeline branching | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N07 | Identity allocator restoration | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N08 | Canonical state digests | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N09 | Database integrity | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |
| N10 | Deterministic replay | Candidate: Caerness / DoltLite: state and persistence | unassessed | pending | not started | — |

## Batch 3 — Physical world participation

Prerequisites: A03, A09, B05, D08 and E01; implement missing dependencies together with the native capability. Integrate exploration run/retry into the shared clock without retaining standalone execution.

**Movement, perception and exploration (P1).** Reuse native travel, navigation, presence, discovery and environmental effects for individuals, caravans and populations; preserve differences in speed, injuries, supplies and knowledge. Equivalent participants follow identical movement and perception rules.

**Combat, hunting and conflict (P1).** Investigate combat, battle_tactics, interactions, role_experience and household_life; reuse native engagement admission, tactics, equipment, fatigue, injuries, retreat, mortality and experience. Any eligible individual or group can fight and receive tactical instructions with persistent consequences. Individual combat and coordinated battle may legitimately differ by engagement, never by storage representation.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| F06 | Health and injury | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| F07 | Health-adjusted capacity | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| F08 | Care and treatment | Candidate: Caerness: native physiology | unassessed | pending | not started | — |
| H01 | Native birth processing | Candidate: Caerness: household_life, population_reconciliation | unassessed | pending | not started | — |
| H02 | Ageing and development | Candidate: Caerness: household_life, population_reconciliation | unassessed | pending | not started | — |
| H03 | Native mortality processing | Candidate: Caerness: household_life, population_reconciliation | unassessed | in progress | pending | Demographic review selects permanent mortality victims once for both compressed membership removal and native death settlement; redundant derived census reads removed. Native death handler retained;  Native death receipt source attribution now uses one ordered-priority lookup (opening affiliation before birth receipt); qualification pending.  Cohort mortality settlement now gates census and native membership consequences on the first permanent retirement (b0c4492); qualification pending.  Native ecological death dispatch moved into the existing first-retirement settlement path (6102a4c), eliminating the separate victim loop; qualification pending.  Native receipt cursor rejects unregistered character birth/death events before advancement (caf3fb2); qualification pending. |
| K01 | Actor location and physical presence | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K02 | Individual and collective movement | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K03 | Travel plans | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K04 | Navigation and path validation | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K05 | Interior and room navigation | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K06 | Expeditions | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K07 | Environmental conditions | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K08 | Property access | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K09 | Exploration and discoveries | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| K10 | Environmental effects on actors | Candidate: Caerness: travel, exploration | unassessed | pending | not started | — |
| M07 | Collective conflict and warfare | Candidate: Caerness: organization_agency, organization_lifecycle | unassessed | pending | not started | — |
| Q01 | Native combat eligibility and engagement creation | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Investigate pinned native combat operations. |
| Q02 | Individual and group combat targeting and instructions | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Same applicable rules; no representation restriction. |
| Q03 | Tactical selection, movement and coordinated battle | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Investigate battle_tactics and native engagement semantics. |
| Q04 | Equipment, skills, fatigue and morale | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Reuse applicable native consequences. |
| Q05 | Injury, treatment, retreat and surrender | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Reuse native health and interaction effects where supported. |
| Q06 | Hunting and predator/prey participation | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Investigate native functionality; no speculative replacement. |
| Q07 | Casualty identity, mortality and experience reconciliation | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Cross-reference H and R; preserve attribution. |
| Q08 | Combat representation equivalence and replay | Candidate: Caerness: combat, battle_tactics | unassessed | pending | not started | Compare equivalent engagements, not different tactical scenarios. |

## Batch 4 — Economic participation

**Economy, possessions and work (P1).** Reuse native possessions, enterprise admission, production, markets, agriculture, construction and supply where supported; conserve resources, resolve contention in stable participant order and connect work to fatigue and learning. Individual and collective production and consumption use the same authoritative rules.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| J01 | Personal possessions | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J02 | Communal possessions | Candidate: Caerness: possessions, merchant, production | unassessed | in progress | pending | Existing collective food grant query now validates identified member permission at settlement alongside holder, location and availability checks; candidate discovery reuses location across memberships. Native communal ownership migration remains outstanding; |
| J03 | Legal ownership and physical holding | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J04 | Personal and collective accounts | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J05 | Resource transfers | Candidate: Caerness: possessions, merchant, production | unassessed | in progress | pending | Shared native stock transfers, balance readers and shipment reconciliation; cross-good conversion distinct. Qualify resource conservation. |
| J06 | Trading and purchases | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J07 | Procurement contracts | Candidate: Caerness: possessions, merchant, production | unassessed | in progress | pending | Draft retirement reuses existing terminal projection; native contract replacement remains outstanding. |
| J08 | Resource reservations | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J09 | Work and employment | Caerness: merchant.authorized_enterprises | integration required | in progress | pending | Work expiry output reclamation explicitly ordered by contract; existing funded settlement retained. Native merchant.authorized_enterprises replaces owner-only worksite admission, retaining active recipe and worker checks. |
| J10 | Crafting and production | Candidate: Caerness: possessions, merchant, production | unassessed | in progress | pending | Work start and delivery reuse existing native production progress receipt reader also used by metallurgy. |
| J11 | Material ageing and quality | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J12 | Regional supply and caravans | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |
| J13 | Economic consequence receipts | Candidate: Caerness: possessions, merchant, production | unassessed | pending | not started | — |

## Batch 5 — Social and intellectual participation

**Social interactions, relationships and family (P1).** Reuse native interactions, kinship, family life, presence, cooperation, negotiation, reputation and relationship effects; preserve individual relationships rather than lossy averages. Group instructions initiate real social activities with attributable consequences.

**Knowledge, memory and subjective perception (P1).** Reuse memory, discovery, decisions, interactions and person_ecology; preserve information sources, beliefs, rumours, forgetting and memory across representation changes. Observation grants no automatic knowledge; group members may know different things.

**Learning, progression and special abilities (P1).** Investigate role_experience, career_reach, cultivation, seeking and decision_runtime; reuse applicable skills, teaching, career and cultivation progression. Preserve identity-specific learning; equivalent participants have equal access to progression.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| H06 | Household membership continuity | Candidate: Caerness: household_life, population_reconciliation | unassessed | pending | not started | — |
| H07 | Family formation and kinship | Candidate: Caerness: household_life, population_reconciliation | unassessed | pending | not started | — |
| H08 | Death-related ownership and relationship consequences | Candidate: Caerness: household_life, population_reconciliation | unassessed | pending | not started | — |
| I01 | Individual relationships | Candidate: Caerness: interactions, relationships | unassessed | in progress | pending | Existing reciprocal native mediation effect operation reused by both mediation paths; specialist learning retained and rivalry choice uses shared deterministic selector. |
| I02 | Collective relationships | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| I03 | Family interactions | Candidate: Caerness: interactions, relationships | unassessed | in progress | pending | Family uses complete_actor_activity, finish_family, shared physiology and local perception; qualify elapsed needs, kin feasibility and replay. |
| I04 | Social contact and presence | Candidate: Caerness: interactions, relationships | unassessed | in progress | pending | Family observation uses existing local presence predicate; co-location remains distinct from confirmed physical contact. Co-location and local presence now reuse the existing native location reader and presence predicate. |
| I05 | Social requests and responses | Candidate: Caerness: interactions, relationships | unassessed | in progress | pending | Native reply recipient must match recorded invitation target before evidence and learning settlement. |
| I06 | Trust and attitudes | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| I07 | Rivalries and mediation | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| I08 | Cooperation and joint activities | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| I09 | Reputation | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| I10 | Social outcome learning | Candidate: Caerness: interactions, relationships | unassessed | pending | not started | — |
| L01 | Personal and collective knowledge | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L02 | Actor-specific memory | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L03 | Observation and evidence | Caerness: belief.ensure_claim | integration required | in progress | pending | Native belief.ensure_claim and bounded local presence predicate used; routine regression passed. |
| L04 | Testimony and rumours | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L05 | Information transmission | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L06 | Beliefs and uncertainty | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L07 | Identity recognition and reliability | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L08 | Investigation and verification | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L09 | Map knowledge and reports | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L10 | Espionage and corrections | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| L11 | Memory persistence and learning | Candidate: Caerness: memory, belief, discovery | unassessed | pending | not started | — |
| R01 | Native skill and role experience | Candidate: Caerness: role_experience, career_reach, cultivation | unassessed | pending | not started | Investigate role_experience. |
| R02 | Career progression and specialisation | Candidate: Caerness: role_experience, career_reach, cultivation | unassessed | pending | not started | Investigate career_reach. |
| R03 | Cultivation and applicable special abilities | Candidate: Caerness: role_experience, career_reach, cultivation | unassessed | pending | not started | Investigate cultivation and seeking. |
| R04 | Teaching and collective training | Candidate: Caerness: role_experience, career_reach, cultivation | unassessed | pending | not started | Reuse applicable native operations; preserve individual outcomes. |
| R05 | Progression continuity and representation equivalence | Candidate: Caerness: role_experience, career_reach, cultivation | unassessed | pending | not started | Preserve identity-specific progression and replay. |

## Batch 6 — Collective participation

**Organisations, settlements and politics (P2).** Reuse native membership, governance, authority, patronage, territorial and economic operations; support collective goals and legitimate delegation without overriding member autonomy. Collective decisions produce real native consequences.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| C04 | Organisation instruction targeting | Candidate: Caerness: agency, decisions, embodiment | unassessed | blocked | blocked | Existing collective projection requires sched_group_identities and character actors; native institution governance operations are not equivalent to instruction admission. Requires native actor targeting integration; do not create parallel organisational executor. |
| C10 | Delegation to members | Candidate: Caerness: agency, decisions, embodiment | unassessed | blocked | blocked | Existing projection follows permanent population identities, not organisational authority. Audit applicable native collective agency and delegation across integrated engines before extending instruction integration; no parallel organisational executor. |
| M01 | Collective goals and agency | Candidate: Caerness: organization_agency, organization_lifecycle | unassessed | pending | not started | — |
| M02 | Expose native organisational governance | Caerness: organization_agency.py | integration required | in progress | pending | Native organization_agency.py identified; integration and qualification outstanding. |
| M03 | Membership and delegation | Caerness: continuity.add_cohort_member | integration required | in progress | pending | Native continuity.add_cohort_member now owns membership retirement as well as enrolment; existing role, joining date, significance and notes preserved. Organisational delegation remains outstanding. |
| M04 | Organisational formation and dissolution | Caerness: organization_lifecycle.py | integration required | in progress | pending | Native organization_lifecycle.py formation, dissolution and due processing identified; integration and qualification outstanding. |
| M05 | Social mergers and splits | Caerness: organization_lifecycle.py | integration required | in progress | pending | Native polity merge, unification and breakaway identified; integrate social lifecycle separately from computational membership. |
| M06 | Political decisions and voting | Candidate: Caerness: organization_agency, organization_lifecycle | unassessed | pending | not started | — |
| M08 | Rituals and obligations | Candidate: Caerness: organization_agency, organization_lifecycle | unassessed | pending | not started | — |
| M09 | World-system feedback loops | Candidate: Caerness: organization_agency, organization_lifecycle | unassessed | pending | not started | — |

## Batch 7 — Integrated gameplay

**Conversational gameplay, replay and production qualification (P0 replay; P2 interface).** Select any protagonist, translate intentions into supported instructions, advance time and narrate verified receipts and subjective observations. Reuse existing persistence/DoltLite for exact tick rollback, replay and branching; qualify large populations and long durations. Complete campaigns run without invented authoritative outcomes.

| ID | Capability | Native source (candidate unless confirmed) | Native availability | Implementation | Qualification | Current integration / minimum glue / blockers |
|---|---|---|---|---|---|---|
| O05 | Verified action outcomes | Candidate: Caerness / RPG World: native input/output glue | unassessed | pending | not started | — |
| O07 | Narration grounded in simulation results | Candidate: Caerness / RPG World: native input/output glue | unassessed | pending | not started | — |
| P01 | Native-versus-extended regression tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P02 | Singleton-versus-population equivalence tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P03 | Mixed representation tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P04 | Split-and-merge continuity tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P05 | Instruction equivalence tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P06 | Resource scarcity equivalence tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P07 | Lifecycle equivalence tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P08 | Replay and rollback tests | Not applicable — qualification only | not applicable | pending | not started | — |
| P09 | Population scale qualification | Not applicable — qualification only | not applicable | pending | not started | — |

