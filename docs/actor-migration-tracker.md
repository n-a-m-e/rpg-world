# Universal actor implementation roadmap and tracker

See [architecture](universal-actor-architecture.md).

Inventory: 186 goals. Preserve goal IDs. Pending means unassessed for porting, not absent native functionality. Implementation and qualification are independent; never wait for qualification to continue.

Mandatory constraints: no new modules, execution engines, duplicate functions, abstraction layers, duplicate state, compatibility wrappers, upstream patches or speculative functionality. Modify existing code and callers, remove superseded code, minimise code growth. Do not introduce replacement architecture. No backward compatibility, legacy APIs, schemas, commands, fixtures, migration paths or historical reference implementations are required. Remove obsolete paths and references rather than preserving them; retain current functional and deterministic replay coverage. Exact rollback of worlds produced by the current implementation remains mandatory. Record blockers rather than bypassing these constraints.

## Primary objective and universal protagonist roadmap

Create a deterministic, autonomous world in which any individual or group can become the currently controlled protagonist, with access to all applicable native Caerness simulation capabilities through representation-independent execution.

Caerness remains authoritative; RPG World integrates and consolidates native functionality. An individual is a population of one. Capabilities depend on actual species, attributes, skills, resources, knowledge, circumstances and authority, never on storage representation or camera selection. Resolution changes computational detail, not behavioural rules or capability access. Observation and instruction are independent; any number of eligible targets may receive instructions simultaneously while all participants retain autonomy. One permanent identity, one execution owner, one authoritative timeline. Identical initial state, configuration, seed and ordered inputs must reproduce identical canonical outcomes; restore any historical tick and branch reproducibly. These are requirements, not claims of current implementation.

The seven batches below define implementation priorities, not rigid gates. Implement related cross-batch goals together whenever needed to complete native functionality, avoid temporary code or reduce duplication. Goal IDs remain stable. Continue existing work without restarting. Each step is an entire substantial functional batch combining related goals, native capability integration and removal of superseded paths, not isolated micro-changes. Implement as much of the batch as dependencies permit. Port and consolidate together; consolidation alone is not the objective. Integrate native domain capabilities as soon as their essential dependencies exist. Ownership, determinism, representation independence, lossless continuity and avoidance of unnecessary expansion are requirements throughout, not deferred milestones. Track elapsed execution time, peak memory, participant expansions and workload size throughout; compare equivalent workloads and investigate regressions without waiting for benchmarks.

### Non-blocking CI and qualification policy

Check latest relevant CI results once before each batch. Ignore queued or running checks and proceed immediately; never wait for, repeatedly poll, or synchronously monitor tests, CI, builds or qualification. Trigger validation asynchronously where available and continue implementation without waiting. Fix unresolved completed failures, including pre-existing failures, before unrelated work; disregard superseded failures resolved by later successful runs. Never disable tests, weaken assertions or bypass validation. If a failure cannot be resolved within constraints, record the blocker and continue independent work where safe. Review completed results at the next batch boundary. No standalone CI restoration milestone or exhaustive intermediate qualification gate; pending qualification is not verification.

### Standard porting procedure

For each capability: (1) inspect pinned native functions, state, scheduling and effects; (2) identify duplicated or incomplete integration; (3) reuse native operations through existing execution paths; (4) generalise individual/group targeting and autonomous/instructed invocation; (5) preserve identities, state, instructions and deterministic ordering; (6) require real authoritative effects and receipts; (7) compress only where equivalent, otherwise use native individual execution; (8) remove superseded code; (9) qualify singleton, counted and mixed execution; (10) record evidence and blockers. No new modules, engines, duplicate functions, abstraction layers, state, compatibility wrappers, upstream patches or speculative functionality. Minimise code growth. Use direct remote GitHub access only; never materialise, download, extract or automatically attach files.

### Qualification and tracking

Compare complete canonical logical state, not necessarily raw storage bytes: identities, needs, resources, skills, memories, relationships, instructions, activities, deadlines, events and receipts. Test singleton versus population of one; N singletons versus counted N; mixed representation; promotion and demotion mid-activity; group versus equivalent individual instructions; autonomous versus instructed identical action effects; camera independence; stable participant ordering; time-increment independence; scarcity; combat and mortality; restart; rollback/replay and reproducible branching. Qualify scale and long-duration operation. Track current native source, individual/group execution, autonomous/instructed invocation, compression equivalence, replay qualification and blockers independently. Keep only current functionality, remaining work and latest applicable validation evidence; no historical commit narratives or legacy reference requirements. For each goal distinguish native functionality identified, integrated, individual/group support, autonomous/instructed support, representation equivalence, deterministic replay and superseded code removal; record each as applicable with evidence, pending or blocked rather than inferring verification. Documentation is not functional progress.

Final acceptance campaign: control a farmer travelling to town, a trading caravan, a hunting wolf, an army defending territory and a settlement managing supplies in the same world. Advance one month while everyone remains autonomous. Observe a soldier's actual injuries, memories, skills and relationships; return to army control without state loss. Roll back before battle, replay identical instructions and verify identical outcomes, then branch with a changed instruction.

## Tracking rules

Each goal appears once in its primary batch. Cross-batch dependencies use goal IDs. The status and evidence in each row are authoritative; no separate checklist or status copy. Implementation: pending, in progress, implemented, blocked, or not applicable (with reason). Qualification: not started, pending, running, passed, failed, blocked, or not applicable. Mark implemented only when applicable native functionality is integrated; mark passed only with sufficient current evidence. Partial regression passes do not establish full qualification. Audit pinned native capabilities across all actor types against this inventory as part of each batch; add missing applicable goals with stable IDs, not speculative features. Record specific prerequisite IDs and actionable blockers where known. Native module names are investigation targets, not proof of functionality. Record upstream limitations rather than inventing parallel implementations.

## Batch 1 — Universal character foundation

**Milestone 1. Permanent identity and ownership (P0).** Reuse background_population, person_ecology, population_reconciliation, resolution_controller and household_life; allocate permanent identities at birth, retire at death, transfer ownership atomically, prevent duplicate execution and order by permanent identity. Every living character has exactly one identity and execution owner. Related goal scope: A02–A10, G01–G06, G09–G11, H, P13 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 2. Universal capabilities and targeting (P0).** Admit individuals, groups and subsets using actual capabilities and authority; deduplicate overlapping membership. Reuse native embodiment and capability admission; use native singleton execution for unqualified compressed effects. Representation alone never rejects an otherwise feasible action. Related goal scope: A04–A10, B05, C02–C05, G14 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 3. Remove privileged player behaviour (P0).** Investigate player, actions, turns, simulation, memory, interactions and embodiment; remove player-specific autonomy, memory, interaction and combat exceptions; generalise existing action entry points. Changing observation alone leaves authoritative outcomes unchanged. Related goal scope: A01, O02–O04, P14 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 14. Lossless adaptive resolution (P0 throughout).** Reuse promotion/demotion, preserve needs, memory, skills, relationships, activities, instructions, deadlines and randomness. Split only when meaningful state diverges; recombine equivalent states losslessly. Avoid unnecessary expansion; use native detailed execution when compressed equivalence is unproven. Representation changes preserve canonical outcomes. Related goal scope: G, A09–A10, F10, P02–P04 (cross-batch dependencies refer to the authoritative rows by ID).

Current continuation: restore ownership inventory validation, consolidate native/count ownership, linked counted membership, native review exclusion and reverse handoff atomically; share targeting and receipt lineage. Retain native singleton fallback.

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| A01 | Remove designated player dependency | in progress | pending | Native player release at installation and advancement exists; remove remaining privileged behaviour and qualify restoration. |
| A02 | Universal actor identity | pending | not started | — |
| A03 | Permanent character identities | in progress | pending | Permanent native actor link verification moved into existing authoritative member resolver for both direct and batch materialisation. |
| A04 | Population-capable actors | pending | not started | — |
| A05 | Nested actor membership | pending | not started | — |
| A06 | Overlapping social membership | pending | not started | — |
| A07 | Universal actor capabilities | pending | not started | — |
| A08 | Separate social identity from computational membership | pending | not started | — |
| A09 | Exclusive biological execution ownership | in progress | pending | Shared inventory validates unique handles and complete living native coverage; routine regression passed. Atomic execution transfer outstanding. |
| A10 | Personal, per-member and collective state scopes | pending | not started | — |
| B05 | Capability-based action eligibility | in progress | pending | Shared capability_decision and model_allows_activity for native and counted candidates; exact food eligibility; |
| C02 | Individual instruction targeting | pending | not started | — |
| C03 | Population instruction targeting | pending | not started | — |
| C05 | Instruction authority and priorities | pending | not started | — |
| F10 | Biological state continuity across representation changes | pending | not started | — |
| G01 | Permanent identity allocation and reservation | in progress | pending | Existing permanent identity allocator returns the actual reserved UID interval to initial cohort creation and demographic births; removed independent newborn UID prediction. Native birth integration remains outstanding; |
| G02 | Complete background identity coverage | in progress | pending | Inventory includes unlinked singleton native latents; routine regression passed. Autonomous execution and reservoir overlap reconciliation outstanding. |
| G03 | Human population participation | pending | not started | — |
| G04 | Animal population participation | pending | not started | — |
| G05 | Monster population participation | pending | not started | — |
| G06 | Native identity reconciliation | in progress | pending | Direct and batch materialisation now register permanent origins through existing roster refresh rather than duplicate direct reconciliation. Native registration now retrieves cohort and background origins in one ordered projection rather than separate queries per actor; latent origin handling retained. |
| G07 | Computational splitting | pending | not started | — |
| G08 | Computational merging | pending | not started | — |
| G09 | Lossless materialisation | in progress | pending | Direct member resolution owns collective instruction synchronization for existing actors and inherited state for newly materialised actors; removed redundant post-resolution refresh. Batch inheritance unchanged; |
| G10 | Lossless dematerialisation | in progress | pending | Aggregate detail avoids allocating unlinked actors. Reverse ownership blocked by counted census actor IS NULL versus native identity link requiring actor reference; resolve linked membership and native review exclusion atomically. |
| G11 | Atomic execution ownership transfer | pending | not started | — |
| G12 | Shared state compression | in progress | pending | Identified membership and full-state compression retained; qualify lossless shared state. |
| G13 | Identity interval management | in progress | pending | Existing compressed membership read/write validation retrieves contiguous permanent UID ranges directly from the census rather than enumerating singleton intervals in Python; database still scans census rows. |
| G14 | Selective participant expansion | in progress | pending | Explicit and batched automatic detail selection share existing auto_detail_mode; counted scheduling eligibility uses census existence rather than administrative detail counts. Ownership transfer remains pending; Compressed admission and idle reconsideration ignore expired, cancelled and interrupted requests, matching native request lifecycle eligibility; future requests remain conservative blockers. |
| G15 | Representation-independent outcomes | pending | not started | — |
| H04 | Identity retirement | in progress | pending | Ecological and native mortality now retire identities through existing reconcile_group_deaths. |
| H05 | Population census reconciliation | in progress | pending | Shared death reconciliation preserves single census adjustment: demographic reviews settle combined births and deaths; external native deaths decrement directly. Native death reconciliation settles census once per affected cohort rather than per retired member; native membership consequences retained. Compressed native lifecycle remains blocked by actor-centric upstream operations; Demographic reviews validate opening native census against living permanent identities, avoid detail projection for demographic arithmetic, reuse closing count and remove redundant census count in verification. |
| O02 | Select any actor or group as instruction recipient | pending | not started | — |
| O03 | Actor-specific observation requests | pending | not started | — |
| O04 | Subjective perspective without player designation | pending | not started | — |
| P13 | Remove redundant population authority | pending | not started | — |
| P14 | Remove obsolete player-specific integration | pending | not started | — |

## Batch 2 — Universal autonomous execution

**Milestone 4. Universal decisions and instructions (P0).** Reuse decisions, decision_runtime, adaptive_planning, agency and embodiment; unify candidate generation, scoring, selection and external selection auditing; persist goals, constraints, deadlines, cancellation and progress. Long instructions retain eating, sleeping and other autonomy. Equivalent singleton and counted targets generate and select equivalent decisions. Related goal scope: B, C, P10 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 5. Physiology and activity execution (P0).** Consolidate select_activity, complete_actor_activity, complete_action, consume_possession, reward_need and learn; unify needs, timing, start, persistence, interruption, completion, scarcity and receipts; remove remaining synchronous and counted duplication. Equivalent participants experience identical consequences. Related goal scope: D, F, P11 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 6. Scheduling, deterministic randomness and persistence (P0).** Investigate process_registry, simulation, timeskip, background_population._draw and person_ecology._score; one causal clock, stable event ordering, identity-based draws and event-driven wakeups; preserve deadlines on restart and rollback. Equivalent time increments and representations yield identical outcomes. Reuse current persistence/DoltLite for atomic transactions, crash recovery, exact rollback and reproducible branching; restore pending activities, instructions, deadlines and identity allocators. Resolve simultaneous resource contention in permanent identity order. N04–N10 are implementation goals here; final campaign qualification remains in Batch 7. Related goal scope: E, N01–N03, P12 (cross-batch dependencies refer to the authoritative rows by ID).

Current continuation: integrate native decisions, physiology, scheduling and deterministic persistence; finish remaining native/count execution gaps. Exploration clock mode belongs with Batch 3. Resolve completed CI failures under the non-blocking policy.

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| B01 | Native actor context construction | in progress | pending | Existing native context and candidate generation now used by the existing selector for all living native actor types; counted context remains separate. |
| B02 | Shared candidate generation | in progress | pending | Existing basic and food candidate builders shared; scoring now applies memory projection centrally; specialist candidate discovery remains native-only. |
| B03 | Deterministic highest-utility selection | in progress | pending | Highest-utility selection integrated; native bypass remains. |
| B04 | Stable decision tie-breaking | in progress | pending | Shared lexical tie-break used for activity and investigation selection. |
| B06 | Physiological decision priorities | in progress | pending | Existing urgent_choice and activity_interruption retained; counted food feasibility now checks exact eligible candidates; broader physiology remains. |
| B07 | Personality and preference scoring | in progress | pending | Existing score_activity_candidates applies personality and learned preferences through one scoring entry point; native review scoring remains distinct. |
| B08 | Health-adjusted decisions | pending | not started | — |
| B09 | Learned preferences | in progress | pending | Moved existing learned-preference projection into shared score_activity_candidates; both storage paths supply existing verified memory; |
| B10 | Subjective knowledge constraints | in progress | pending | Native information-bounded candidate generation retained for all living native actor types; counted subjective knowledge not yet ported. |
| B11 | Remove resolution-dependent behaviour | in progress | pending | Removed model/instruction and character-type selection bypasses; existing ACTIVE candidate tier and stable utility selection used for all living native actors; review cadence and counted execution remain distinct. |
| C01 | Common instruction admission | in progress | pending | Shared individual/cohort admission, stale-state guard and idempotent retry; snapshot/retry regression passed. Native targeting and representation qualification outstanding. |
| C06 | Persistent goals and constraints | in progress | pending | Existing native goal synchronization respects interrupted instruction lifecycle as well as expiry and cancellation; |
| C07 | Long-duration instructions | pending | not started | — |
| C08 | Instruction interruption and cancellation | in progress | pending | Shared cancellation and autonomy resumption; native goal synchronization follows cancellation. Interruption migration outstanding. |
| C09 | Instruction progress and deadlines | pending | not started | — |
| C11 | Verified instruction completion | in progress | pending | Live and restored counted receipts use existing complete_action and activity_earns_receipt for one-shot instruction consumption; unmaterialised receipt storage remains separate. Collective stay observations now exclude interrupted requests and select eligible stay terms directly without JSON projection. |
| D01 | Universal activity selection | in progress | pending | Shared select_activity owns admission, selection, instruction attribution and interruption metadata; all admission uses scheduled participants. Candidate generation and execution equivalence outstanding. |
| D02 | Activity participation | pending | not started | — |
| D03 | Activity start and opening context | pending | not started | — |
| D04 | Activity duration | in progress | pending | Shared frontier_duration and waking_duration apply activity timing and sleep scaling; qualify native/count equivalence. |
| D05 | Running activity persistence | pending | not started | — |
| D06 | Activity interruption | in progress | pending | Existing shared effect dispatcher now produces the same interrupted outcome for native and counted settlement; Counted interruption and completion now use the same effect and receipt path; completion eligibility evaluated once per equivalent state rather than per identity interval. Completion gate reuses existing interruption policy for death and travel; location change remains a completion constraint. |
| D07 | Completion validation | in progress | pending | Shared complete_action and closing frontier validate phase, feasibility, interruption and receipt; qualify all participant representations. |
| D08 | Native consequence execution | in progress | pending | Native possession debit and common frontier settlement integrated for meal, work, social, news, supply, market, family, sleep and idle. Counted specialist effects remain unsupported; use native execution. Exploration run/retry clock mode requires integration in Batch 3. |
| D09 | Personal and collective effect allocation | in progress | pending | Existing native possession debit shared for individual and counted portions; removed separate inherited food settlement function. Removed completion eligibility bypasses for uncaptured counted meals and inherited native meals; both revalidate current candidates and capabilities before resource debit. Existing origin grant restrictions retained. Removed unreachable absent-food fallback after counted meal eligibility validation. |
| D10 | Resource scarcity handling | pending | not started | — |
| D11 | Activity receipts | in progress | pending | Shared complete_action persists receipts; action_receipt validates exact read-only results. Qualify counted and native receipt equivalence. |
| D12 | Outcome feedback and learning | in progress | pending | Native held and granted food share reward and learning execution; counted food now uses existing learn method with its existing snapshot storage. Counted food settlement now uses existing reward_need alongside shared learn; physiological reward mutation consolidated, storage remains representation-specific. |
| D13 | Next-decision scheduling | in progress | pending | Shared idle event eligibility and concurrent frontier admission; qualify native review deadlines and counted scheduling. |
| E01 | One authoritative simulation clock | pending | not started | — |
| E02 | Subday activity timing | in progress | pending | Shared frontier tick calculation and elapsed advancement; qualify subday timing across representations. |
| E03 | Native world process integration | pending | not started | — |
| E04 | Event-driven actor reviews | in progress | pending | Shared idle event eligibility entry point; native ungated providers retain bounded attention; native review cadence remains separate. |
| E05 | Physiological wake events | in progress | pending | Shared physiological idle eligibility and sleep duration scaling; wake storage remains representation-specific. |
| E06 | Resource availability wake events | pending | not started | — |
| E07 | Instruction deadline events | in progress | pending | Subday wake eligibility now respects instruction time windows and ignores inactive stay constraints. |
| E08 | Activity completion events | in progress | pending | Persisted sched_activities finish through due settlement frontier; qualify completion events. |
| E09 | Stable execution ordering | pending | not started | — |
| E10 | Resolution-independent deadlines | pending | not started | — |
| F01 | Hunger and nutrition | pending | not started | — |
| F02 | Eating and food access | pending | not started | — |
| F03 | Fatigue and sleeping | in progress | pending | Sleep derives from persisted activity coverage and native duration; concurrent sleep/idle regression passed; population-wide qualification pending. |
| F04 | Idle and recovery activities | pending | not started | — |
| F05 | Physiological state advancement | in progress | pending | Shared awake/sleep physiology and closing family reward; mind progression and concurrent replay regressions passed; population-wide qualification pending. |
| F09 | Need thresholds and urgent interruptions | in progress | pending | Counted sleep interruption and compressed admission now check exact food capability; native and counted resource discovery remains distinct. |
| N01 | Permanent identity-based execution ordering | pending | not started | — |
| N02 | Deterministic activity outcome randomness | pending | not started | — |
| N03 | Authoritative transactions | pending | not started | — |
| O01 | Actor-independent instruction submission | in progress | pending | Removed isolated explicit choice command and moved stale-world guards to existing instruct; native/group admission and concurrent effects qualification pending. |
| O06 | Time advancement requests | in progress | pending | advance and simulate_tick use shared elapsed world ticks and persisted deadlines. Recovery and concurrent replay regressions passed; scale qualification pending. |
| P10 | Remove redundant decision paths | in progress | pending | Shared highest-utility selection; remaining decision paths unassessed. |
| P11 | Remove redundant activity paths | in progress | pending | Concurrent frontier is the sole scheduler admission path; Scheduler.step, round-robin, isolated midnight admission and non-exploration specialist clock switches removed. Routine, native instruction replay, DoltLite and portable checks passed before latest activity changes; latest qualification pending. Integrate exploration clock mode in Batch 3; qualify native and counted specialist effects. Resume identity/ownership/targeting. |
| P12 | Remove redundant schedulers | pending | not started | — |

| N04 | World-state checkpoints | pending | not started | — |
| N05 | Exact rollback | pending | not started | — |
| N06 | Alternative timeline branching | pending | not started | — |
| N07 | Identity allocator restoration | pending | not started | — |
| N08 | Canonical state digests | pending | not started | — |
| N09 | Database integrity | pending | not started | — |
| N10 | Deterministic replay | pending | not started | — |

## Batch 3 — Physical world participation

Prerequisites: A03, A09, B05, D08 and E01; implement missing dependencies together with the native capability. Integrate exploration run/retry into the shared clock without retaining standalone execution.

**Milestone 7. Movement, perception and exploration (P1).** Reuse native travel, navigation, presence, discovery and environmental effects for individuals, caravans and populations; preserve differences in speed, injuries, supplies and knowledge. Equivalent participants follow identical movement and perception rules. Related goal scope: K, L03, L09 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 8. Combat, hunting and conflict (P1).** Investigate combat, battle_tactics, interactions, role_experience and household_life; reuse native engagement admission, tactics, equipment, fatigue, injuries, retreat, mortality and experience. Any eligible individual or group can fight and receive tactical instructions with persistent consequences. Individual combat and coordinated battle may legitimately differ by engagement, never by storage representation. Related goal scope: Q01–Q08, M07, F06–F08, H03–H08 (cross-batch dependencies refer to the authoritative rows by ID).

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| F06 | Health and injury | pending | not started | — |
| F07 | Health-adjusted capacity | pending | not started | — |
| F08 | Care and treatment | pending | not started | — |
| H01 | Native birth processing | pending | not started | — |
| H02 | Ageing and development | pending | not started | — |
| H03 | Native mortality processing | in progress | pending | Demographic review selects permanent mortality victims once for both compressed membership removal and native death settlement; redundant derived census reads removed. Native death handler retained; |
| K01 | Actor location and physical presence | pending | not started | — |
| K02 | Individual and collective movement | pending | not started | — |
| K03 | Travel plans | pending | not started | — |
| K04 | Navigation and path validation | pending | not started | — |
| K05 | Interior and room navigation | pending | not started | — |
| K06 | Expeditions | pending | not started | — |
| K07 | Environmental conditions | pending | not started | — |
| K08 | Property access | pending | not started | — |
| K09 | Exploration and discoveries | pending | not started | — |
| K10 | Environmental effects on actors | pending | not started | — |
| M07 | Collective conflict and warfare | pending | not started | — |
| Q01 | Native combat eligibility and engagement creation | pending | not started | Investigate pinned native combat operations. |
| Q02 | Individual and group combat targeting and instructions | pending | not started | Same applicable rules; no representation restriction. |
| Q03 | Tactical selection, movement and coordinated battle | pending | not started | Investigate battle_tactics and native engagement semantics. |
| Q04 | Equipment, skills, fatigue and morale | pending | not started | Reuse applicable native consequences. |
| Q05 | Injury, treatment, retreat and surrender | pending | not started | Reuse native health and interaction effects where supported. |
| Q06 | Hunting and predator/prey participation | pending | not started | Investigate native functionality; no speculative replacement. |
| Q07 | Casualty identity, mortality and experience reconciliation | pending | not started | Cross-reference H and R; preserve attribution. |
| Q08 | Combat representation equivalence and replay | pending | not started | Compare equivalent engagements, not different tactical scenarios. |

## Batch 4 — Economic participation

**Milestone 9. Economy, possessions and work (P1).** Reuse native possessions, enterprise admission, production, markets, agriculture, construction and supply where supported; conserve resources, resolve contention in stable participant order and connect work to fatigue and learning. Individual and collective production and consumption use the same authoritative rules. Related goal scope: J, D09–D10 (cross-batch dependencies refer to the authoritative rows by ID).

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| J01 | Personal possessions | pending | not started | — |
| J02 | Communal possessions | in progress | pending | Existing collective food grant query now validates identified member permission at settlement alongside holder, location and availability checks; candidate discovery reuses location across memberships. Native communal ownership migration remains outstanding; |
| J03 | Legal ownership and physical holding | pending | not started | — |
| J04 | Personal and collective accounts | pending | not started | — |
| J05 | Resource transfers | in progress | pending | Shared native stock transfers, balance readers and shipment reconciliation; cross-good conversion distinct. Qualify resource conservation. |
| J06 | Trading and purchases | pending | not started | — |
| J07 | Procurement contracts | in progress | pending | Draft retirement reuses existing terminal projection; native contract replacement remains outstanding. |
| J08 | Resource reservations | pending | not started | — |
| J09 | Work and employment | in progress | pending | Work expiry output reclamation explicitly ordered by contract; existing funded settlement retained. Native merchant.authorized_enterprises replaces owner-only worksite admission, retaining active recipe and worker checks. |
| J10 | Crafting and production | in progress | pending | Work start and delivery reuse existing native production progress receipt reader also used by metallurgy. |
| J11 | Material ageing and quality | pending | not started | — |
| J12 | Regional supply and caravans | pending | not started | — |
| J13 | Economic consequence receipts | pending | not started | — |

## Batch 5 — Social and intellectual participation

**Milestone 10. Social interactions, relationships and family (P1).** Reuse native interactions, kinship, family life, presence, cooperation, negotiation, reputation and relationship effects; preserve individual relationships rather than lossy averages. Group instructions initiate real social activities with attributable consequences. Related goal scope: I, H06–H08 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 11. Knowledge, memory and subjective perception (P1).** Reuse memory, discovery, decisions, interactions and person_ecology; preserve information sources, beliefs, rumours, forgetting and memory across representation changes. Observation grants no automatic knowledge; group members may know different things. Related goal scope: L, B10 (cross-batch dependencies refer to the authoritative rows by ID).

**Milestone 12. Learning, progression and special abilities (P1).** Investigate role_experience, career_reach, cultivation, seeking and decision_runtime; reuse applicable skills, teaching, career and cultivation progression. Preserve identity-specific learning; equivalent participants have equal access to progression. Related goal scope: R01–R05, B09, D12 (cross-batch dependencies refer to the authoritative rows by ID).

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| H06 | Household membership continuity | pending | not started | — |
| H07 | Family formation and kinship | pending | not started | — |
| H08 | Death-related ownership and relationship consequences | pending | not started | — |
| I01 | Individual relationships | in progress | pending | Existing reciprocal native mediation effect operation reused by both mediation paths; specialist learning retained and rivalry choice uses shared deterministic selector. |
| I02 | Collective relationships | pending | not started | — |
| I03 | Family interactions | in progress | pending | Family uses complete_actor_activity, finish_family, shared physiology and local perception; qualify elapsed needs, kin feasibility and replay. |
| I04 | Social contact and presence | in progress | pending | Family observation uses existing local presence predicate; co-location remains distinct from confirmed physical contact. Co-location and local presence now reuse the existing native location reader and presence predicate. |
| I05 | Social requests and responses | in progress | pending | Native reply recipient must match recorded invitation target before evidence and learning settlement. |
| I06 | Trust and attitudes | pending | not started | — |
| I07 | Rivalries and mediation | pending | not started | — |
| I08 | Cooperation and joint activities | pending | not started | — |
| I09 | Reputation | pending | not started | — |
| I10 | Social outcome learning | pending | not started | — |
| L01 | Personal and collective knowledge | pending | not started | — |
| L02 | Actor-specific memory | pending | not started | — |
| L03 | Observation and evidence | in progress | pending | Native belief.ensure_claim and bounded local presence predicate used; routine regression passed. |
| L04 | Testimony and rumours | pending | not started | — |
| L05 | Information transmission | pending | not started | — |
| L06 | Beliefs and uncertainty | pending | not started | — |
| L07 | Identity recognition and reliability | pending | not started | — |
| L08 | Investigation and verification | pending | not started | — |
| L09 | Map knowledge and reports | pending | not started | — |
| L10 | Espionage and corrections | pending | not started | — |
| L11 | Memory persistence and learning | pending | not started | — |
| R01 | Native skill and role experience | pending | not started | Investigate role_experience. |
| R02 | Career progression and specialisation | pending | not started | Investigate career_reach. |
| R03 | Cultivation and applicable special abilities | pending | not started | Investigate cultivation and seeking. |
| R04 | Teaching and collective training | pending | not started | Reuse applicable native operations; preserve individual outcomes. |
| R05 | Progression continuity and representation equivalence | pending | not started | Preserve identity-specific progression and replay. |

## Batch 6 — Collective agency

**Milestone 13. Organisations, settlements and politics (P2).** Reuse native membership, governance, authority, patronage, territorial and economic operations; support collective goals and legitimate delegation without overriding member autonomy. Collective decisions produce real native consequences. Related goal scope: M, C04–C05, C10 (cross-batch dependencies refer to the authoritative rows by ID).

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| C04 | Organisation instruction targeting | blocked | blocked | Existing collective projection requires sched_group_identities and character actors; native institution governance operations are not equivalent to instruction admission. Requires native actor targeting integration; do not create parallel organisational executor. |
| C10 | Delegation to members | blocked | blocked | Existing projection follows permanent population identities, not organisational authority. Inspected native governance operations do not supply an equivalent instruction delegation operation; retain existing population semantics. |
| M01 | Collective goals and agency | pending | not started | — |
| M02 | Organisational governance | in progress | pending | Native organization_agency.py identified; integration and qualification outstanding. |
| M03 | Membership and delegation | in progress | pending | Native continuity.add_cohort_member now owns membership retirement as well as enrolment; existing role, joining date, significance and notes preserved. Organisational delegation remains outstanding. |
| M04 | Organisational formation and dissolution | in progress | pending | Native organization_lifecycle.py formation, dissolution and due processing identified; integration and qualification outstanding. |
| M05 | Social mergers and splits | in progress | pending | Native polity merge, unification and breakaway identified; integrate social lifecycle separately from computational membership. |
| M06 | Political decisions and voting | pending | not started | — |
| M08 | Rituals and obligations | pending | not started | — |
| M09 | World-system feedback loops | pending | not started | — |

## Batch 7 — Integrated campaign qualification

**Milestone 15. Conversational gameplay, replay and production qualification (P0 replay; P2 interface).** Select any protagonist, translate intentions into supported instructions, advance time and narrate verified receipts and subjective observations. Reuse existing persistence/DoltLite for exact tick rollback, replay and branching; qualify large populations and long durations. Complete campaigns run without invented authoritative outcomes. Related goal scope: N, O, P (cross-batch dependencies refer to the authoritative rows by ID).

| ID | Functionality | Implementation | Qualification | Current functionality / remaining work / blockers |
|---|---|---|---|---|
| O05 | Verified action outcomes | pending | not started | — |
| O07 | Narration grounded in simulation results | pending | not started | — |
| P01 | Native-versus-extended regression tests | pending | not started | — |
| P02 | Singleton-versus-population equivalence tests | pending | not started | — |
| P03 | Mixed representation tests | pending | not started | — |
| P04 | Split-and-merge continuity tests | pending | not started | — |
| P05 | Instruction equivalence tests | pending | not started | — |
| P06 | Resource scarcity equivalence tests | pending | not started | — |
| P07 | Lifecycle equivalence tests | pending | not started | — |
| P08 | Replay and rollback tests | pending | not started | — |
| P09 | Population scale qualification | pending | not started | — |
| P15 | Audit deferred upstream patches | pending | not started | — |

