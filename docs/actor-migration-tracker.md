# Universal actor migration tracker

See [architecture](universal-actor-architecture.md) and [deferred patches](deferred-caerness-patches.md).

Baseline: 173 existing migration tasks. Pending means unassessed for migration, not absent functionality. Track implementation independently of qualification: pending, in progress, ported (qualification deferred), blocked, verified. Preserve IDs. Record implementation evidence and qualification separately. Continue coherent functional batches without waiting for exhaustive intermediate tests.

Mandatory constraints: no new modules, execution engines, duplicate functions, abstraction layers, duplicate state, compatibility wrappers, upstream patches or speculative functionality. Modify existing code and callers, remove superseded code, minimise code growth. Do not introduce replacement architecture. Record blockers rather than bypassing these constraints.

## Primary objective and universal protagonist roadmap

Create a deterministic, autonomous world in which any individual or group can become the currently controlled protagonist, with access to all applicable native Caerness simulation capabilities through representation-independent execution.

Caerness remains authoritative; RPG World integrates and consolidates native functionality. An individual is a population of one. Capabilities depend on actual species, attributes, skills, resources, knowledge, circumstances and authority, never on storage representation or camera selection. Resolution changes computational detail, not behavioural rules or capability access. Observation and instruction are independent; any number of eligible targets may receive instructions simultaneously while all participants retain autonomy. One permanent identity, one execution owner, one authoritative timeline. Identical initial state, configuration, seed and ordered inputs must reproduce identical canonical outcomes; restore any historical tick and branch reproducibly. These are requirements, not claims of current implementation.

### Milestones and acceptance gates

| Milestone | Priority | Existing tracker scope | Implementation and acceptance |
|---|---|---|---|
| 1. Permanent identity and ownership | P0 | A02–A10, G01–G06, G09–G11, H, P13 | Reuse background_population, person_ecology, population_reconciliation, resolution_controller and household_life; allocate permanent identities at birth, retire at death, transfer ownership atomically, prevent duplicate execution and order by permanent identity. Every living character has exactly one identity and execution owner. |
| 2. Universal capabilities and targeting | P0 | A04–A10, B05, C02–C05, G14 | Admit individuals, groups and subsets using actual capabilities and authority; deduplicate overlapping membership. Reuse native embodiment and capability admission; use native singleton execution for unqualified compressed effects. Representation alone never rejects an otherwise feasible action. |
| 3. Remove privileged player behaviour | P0 | A01, O02–O04, P14 | Investigate player, actions, turns, simulation, memory, interactions and embodiment; remove player-specific autonomy, memory, interaction and combat exceptions; generalise existing action entry points. Changing observation alone leaves authoritative outcomes unchanged. |
| 4. Universal decisions and instructions | P0 | B, C, P10 | Reuse decisions, decision_runtime, adaptive_planning, agency and embodiment; unify candidate generation, scoring, selection and external selection auditing; persist goals, constraints, deadlines, cancellation and progress. Long instructions retain eating, sleeping and other autonomy. Equivalent singleton and counted targets generate and select equivalent decisions. |
| 5. Physiology and activity execution | P0 | D, F, P11 | Consolidate select_activity, complete_actor_activity, complete_action, consume_possession, reward_need and learn; unify needs, timing, start, persistence, interruption, completion, scarcity and receipts; remove remaining synchronous and counted duplication. Equivalent participants experience identical consequences. |
| 6. Scheduling and deterministic randomness | P0 | E, N01–N03, P12 | Investigate process_registry, simulation, timeskip, background_population._draw and person_ecology._score; one causal clock, stable event ordering, identity-based draws and event-driven wakeups; preserve deadlines on restart and rollback. Equivalent time increments and representations yield identical outcomes. |
| 7. Movement, perception and exploration | P1 | K, L03, L09 | Reuse native travel, navigation, presence, discovery and environmental effects for individuals, caravans and populations; preserve differences in speed, injuries, supplies and knowledge. Equivalent participants follow identical movement and perception rules. |
| 8. Combat, hunting and conflict | P1 | Q01–Q08, M07, F06–F08, H03–H08 | Investigate combat, battle_tactics, interactions, role_experience and household_life; reuse native engagement admission, tactics, equipment, fatigue, injuries, retreat, mortality and experience. Any eligible individual or group can fight and receive tactical instructions with persistent consequences. Individual combat and coordinated battle may legitimately differ by engagement, never by storage representation. |
| 9. Economy, possessions and work | P1 | J, D09–D10 | Reuse native possessions, enterprise admission, production, markets, agriculture, construction and supply where supported; conserve resources, resolve contention in stable participant order and connect work to fatigue and learning. Individual and collective production and consumption use the same authoritative rules. |
| 10. Social interactions, relationships and family | P1 | I, H06–H08 | Reuse native interactions, kinship, family life, presence, cooperation, negotiation, reputation and relationship effects; preserve individual relationships rather than lossy averages. Group instructions initiate real social activities with attributable consequences. |
| 11. Knowledge, memory and subjective perception | P1 | L, B10 | Reuse memory, discovery, decisions, interactions and person_ecology; preserve information sources, beliefs, rumours, forgetting and memory across representation changes. Observation grants no automatic knowledge; group members may know different things. |
| 12. Learning, progression and special abilities | P1 | R01–R05, B09, D12 | Investigate role_experience, career_reach, cultivation, seeking and decision_runtime; reuse applicable skills, teaching, career and cultivation progression. Preserve identity-specific learning; equivalent participants have equal access to progression. |
| 13. Organisations, settlements and politics | P2 | M, C04–C05, C10 | Reuse native membership, governance, authority, patronage, territorial and economic operations; support collective goals and legitimate delegation without overriding member autonomy. Collective decisions produce real native consequences. |
| 14. Lossless adaptive resolution | P0 throughout | G, A09–A10, F10, P02–P04 | Reuse promotion/demotion, preserve needs, memory, skills, relationships, activities, instructions, deadlines and randomness. Split only when meaningful state diverges; recombine equivalent states losslessly. Avoid unnecessary expansion; use native detailed execution when compressed equivalence is unproven. Representation changes preserve canonical outcomes. |
| 15. Conversational gameplay, replay and production qualification | P0 replay; P2 interface | N, O, P | Select any protagonist, translate intentions into supported instructions, advance time and narrate verified receipts and subjective observations. Reuse existing persistence/DoltLite for exact tick rollback, replay and branching; qualify large populations and long durations. Complete campaigns run without invented authoritative outcomes. |

Native module names identify investigation targets, not proof that all listed functionality exists or is already integrated. Record upstream limitations rather than inventing parallel implementations.

### Authoritative functional batch order

1. Universal character foundation (milestones 1–3, 14): permanent identities, exclusive ownership, atomic bidirectional transfer, capability admission, targeting and player independence.
2. Universal autonomous execution (4–6): native candidate generation, decisions, instructions, physiology, persistent activity lifecycle, shared scheduling and deterministic randomness.
3. Physical world participation (7–8, H): movement, exploration, perception, combat, hunting, injury, treatment, births and mortality.
4. Economic participation (9): possessions, resources, employment, production, construction, agriculture, trade, logistics and scarcity.
5. Social and intellectual participation (10–12): relationships, communication, family, knowledge, memory, learning, careers and cultivation.
6. Collective agency (13): organisations, settlements, armies, governance, delegation, politics and coordinated activities.
7. Integrated campaign qualification (14–15): lossless adaptive resolution, deterministic replay, exact rollback, conversational control and large-scale performance.

This is the sole implementation order; milestone and goal IDs remain stable. Historical next-step notes are evidence, not competing roadmaps. Continue existing work without restarting. Each step is an entire substantial functional batch combining related goals, native capability integration and removal of superseded paths, not isolated micro-changes. Implement as much of the batch as dependencies permit. Port and consolidate together; consolidation alone is not the objective. Integrate native domain capabilities as soon as their essential dependencies exist. Ownership, determinism, representation independence, lossless continuity and avoidance of unnecessary expansion are requirements throughout, not deferred milestones. Track computational growth and expansion throughout.

### Non-blocking CI and qualification policy

Check latest relevant CI results once before each batch. Ignore queued or running checks and proceed immediately; never wait for, repeatedly poll, or synchronously monitor tests, CI, builds or qualification. Trigger validation asynchronously where available and continue implementation without waiting. Fix unresolved completed failures, including pre-existing failures, before unrelated work; disregard superseded failures resolved by later successful runs. Never disable tests, weaken assertions or bypass validation. If a failure cannot be resolved within constraints, record the blocker and continue independent work where safe. Review completed results at the next batch boundary. No standalone CI restoration milestone or exhaustive intermediate qualification gate; pending qualification is not verification.

### Standard porting procedure

For each capability: (1) inspect pinned native functions, state, scheduling and effects; (2) identify duplicated or incomplete integration; (3) reuse native operations through existing execution paths; (4) generalise individual/group targeting and autonomous/instructed invocation; (5) preserve identities, state, instructions and deterministic ordering; (6) require real authoritative effects and receipts; (7) compress only where equivalent, otherwise use native individual execution; (8) remove superseded code; (9) qualify singleton, counted and mixed execution; (10) record evidence and blockers. No new modules, engines, duplicate functions, abstraction layers, state, compatibility wrappers, upstream patches or speculative functionality. Minimise code growth. Use direct remote GitHub access only; never materialise, download, extract or automatically attach files.

### Qualification and tracking

Compare complete canonical logical state, not necessarily raw storage bytes: identities, needs, resources, skills, memories, relationships, instructions, activities, deadlines, events and receipts. Test singleton versus population of one; N singletons versus counted N; mixed representation; promotion and demotion mid-activity; group versus equivalent individual instructions; autonomous versus instructed identical action effects; camera independence; stable participant ordering; time-increment independence; scarcity; combat and mortality; restart; rollback/replay and reproducible branching. Qualify scale and long-duration operation. Track native source, individual/group execution, autonomous/instructed invocation, compression equivalence, replay qualification, removed code, commits and blockers independently. For each goal distinguish native functionality identified, integrated, individual/group support, autonomous/instructed support, representation equivalence, deterministic replay and superseded code removal; record each as applicable with evidence, pending or blocked rather than inferring verification. Documentation is not functional progress.

Final acceptance campaign: control a farmer travelling to town, a trading caravan, a hunting wolf, an army defending territory and a settlement managing supplies in the same world. Advance one month while everyone remains autonomous. Observe a soldier's actual injuries, memories, skills and relationships; return to army control without state loss. Roll back before battle, replay identical instructions and verify identical outcomes, then branch with a changed instruction.

## Individual goal checklist

Generated from the existing task inventory; the detailed status/evidence tables below remain authoritative. Check a goal only when its task is verified. The detailed tables are the sole authoritative status source; derive checklist status and progress from them rather than independently maintaining competing statuses. Pending means unassessed for migration, not absent native functionality. All applicable goals require individual/group access, autonomous/instructed invocation and deterministic consequences; compressed execution requires demonstrated equivalence.

### 1. Identity and ownership

- [ ] A02 — Universal actor identity (pending)
- [ ] A03 — Permanent character identities (in progress)
- [ ] A08 — Separate social identity from computational membership (pending)
- [ ] A09 — Exclusive biological execution ownership (in progress)
- [ ] A10 — Personal, per-member and collective state scopes (pending)
- [ ] G01 — Permanent identity allocation and reservation (in progress)
- [ ] G02 — Complete background identity coverage (in progress)
- [ ] G06 — Native identity reconciliation (in progress)
- [ ] G11 — Atomic execution ownership transfer (pending)
- [ ] H01 — Native birth processing (pending)
- [ ] H04 — Identity retirement (in progress)
- [ ] H05 — Population census reconciliation (in progress)
- [ ] P13 — Remove redundant population authority (pending)

### 2. Universal capabilities and targeting

- [ ] A04 — Population-capable actors (pending)
- [ ] A05 — Nested actor membership (pending)
- [ ] A06 — Overlapping social membership (pending)
- [ ] A07 — Universal actor capabilities (pending)
- [ ] B05 — Capability-based action eligibility (in progress)
- [ ] C02 — Individual instruction targeting (pending)
- [ ] C03 — Population instruction targeting (pending)
- [ ] C05 — Instruction authority and priorities (pending)
- [ ] G03 — Human population participation (pending)
- [ ] G04 — Animal population participation (pending)
- [ ] G05 — Monster population participation (pending)
- [ ] G14 — Selective participant expansion (in progress)

### 3. Player independence

- [ ] A01 — Remove designated player dependency (in progress)
- [ ] O02 — Select any actor or group as instruction recipient (pending)
- [ ] O03 — Actor-specific observation requests (pending)
- [ ] O04 — Subjective perspective without player designation (pending)
- [ ] P14 — Remove obsolete player-specific integration (pending)

### 4. Decisions and instructions

- [ ] B01 — Native actor context construction (in progress)
- [ ] B02 — Shared candidate generation (in progress)
- [ ] B03 — Deterministic highest-utility selection (in progress)
- [ ] B04 — Stable decision tie-breaking (in progress)
- [ ] B06 — Physiological decision priorities (in progress)
- [ ] B07 — Personality and preference scoring (in progress)
- [ ] B08 — Health-adjusted decisions (pending)
- [ ] B09 — Learned preferences (in progress)
- [ ] B10 — Subjective knowledge constraints (in progress)
- [ ] B11 — Remove resolution-dependent behaviour (in progress)
- [ ] C01 — Common instruction admission (in progress)
- [ ] C06 — Persistent goals and constraints (in progress)
- [ ] C07 — Long-duration instructions (pending)
- [ ] C08 — Instruction interruption and cancellation (in progress)
- [ ] C09 — Instruction progress and deadlines (pending)
- [ ] C11 — Verified instruction completion (in progress)
- [ ] P10 — Remove redundant decision paths (in progress)

### 5. Physiology and execution

- [ ] D01 — Universal activity selection (in progress)
- [ ] D02 — Activity participation (pending)
- [ ] D03 — Activity start and opening context (pending)
- [ ] D04 — Activity duration (in progress)
- [ ] D05 — Running activity persistence (pending)
- [ ] D06 — Activity interruption (in progress)
- [ ] D07 — Completion validation (in progress)
- [ ] D08 — Native consequence execution (in progress)
- [ ] D09 — Personal and collective effect allocation (in progress)
- [ ] D10 — Resource scarcity handling (pending)
- [ ] D11 — Activity receipts (in progress)
- [ ] D12 — Outcome feedback and learning (in progress)
- [ ] D13 — Next-decision scheduling (in progress)
- [ ] F01 — Hunger and nutrition (pending)
- [ ] F02 — Eating and food access (pending)
- [ ] F03 — Fatigue and sleeping (in progress)
- [ ] F04 — Idle and recovery activities (pending)
- [ ] F05 — Physiological state advancement (in progress)
- [ ] F09 — Need thresholds and urgent interruptions (in progress)
- [ ] P11 — Remove redundant activity paths (in progress)

### 6. Scheduling and randomness

- [ ] E01 — One authoritative simulation clock (pending)
- [ ] E02 — Subday activity timing (in progress)
- [ ] E03 — Native world process integration (pending)
- [ ] E04 — Event-driven actor reviews (in progress)
- [ ] E05 — Physiological wake events (in progress)
- [ ] E06 — Resource availability wake events (pending)
- [ ] E07 — Instruction deadline events (in progress)
- [ ] E08 — Activity completion events (in progress)
- [ ] E09 — Stable execution ordering (pending)
- [ ] E10 — Resolution-independent deadlines (pending)
- [ ] N01 — Permanent identity-based execution ordering (pending)
- [ ] N02 — Deterministic activity outcome randomness (pending)
- [ ] N03 — Authoritative transactions (pending)
- [ ] P12 — Remove redundant schedulers (pending)

### 7. Movement and exploration

- [ ] K01 — Actor location and physical presence (pending)
- [ ] K02 — Individual and collective movement (pending)
- [ ] K03 — Travel plans (pending)
- [ ] K04 — Navigation and path validation (pending)
- [ ] K05 — Interior and room navigation (pending)
- [ ] K06 — Expeditions (pending)
- [ ] K07 — Environmental conditions (pending)
- [ ] K08 — Property access (pending)
- [ ] K09 — Exploration and discoveries (pending)
- [ ] K10 — Environmental effects on actors (pending)

### 8. Combat and hunting

- [ ] Q01 — Native combat eligibility and engagement creation (pending)
- [ ] Q02 — Individual and group combat targeting and instructions (pending)
- [ ] Q03 — Tactical selection, movement and coordinated battle (pending)
- [ ] Q04 — Equipment, skills, fatigue and morale (pending)
- [ ] Q05 — Injury, treatment, retreat and surrender (pending)
- [ ] Q06 — Hunting and predator/prey participation (pending)
- [ ] Q07 — Casualty identity, mortality and experience reconciliation (pending)
- [ ] Q08 — Combat representation equivalence and replay (pending)
- [ ] F06 — Health and injury (pending)
- [ ] F07 — Health-adjusted capacity (pending)
- [ ] F08 — Care and treatment (pending)
- [ ] H03 — Native mortality processing (in progress)
- [ ] M07 — Collective conflict and warfare (pending)

### 9. Economy and work

- [ ] J01 — Personal possessions (pending)
- [ ] J02 — Communal possessions (in progress)
- [ ] J03 — Legal ownership and physical holding (pending)
- [ ] J04 — Personal and collective accounts (pending)
- [ ] J05 — Resource transfers (in progress)
- [ ] J06 — Trading and purchases (pending)
- [ ] J07 — Procurement contracts (in progress)
- [ ] J08 — Resource reservations (pending)
- [ ] J09 — Work and employment (in progress)
- [ ] J10 — Crafting and production (in progress)
- [ ] J11 — Material ageing and quality (pending)
- [ ] J12 — Regional supply and caravans (pending)
- [ ] J13 — Economic consequence receipts (pending)

### 10. Social and family

- [ ] I01 — Individual relationships (in progress)
- [ ] I02 — Collective relationships (pending)
- [ ] I03 — Family interactions (in progress)
- [ ] I04 — Social contact and presence (in progress)
- [ ] I05 — Social requests and responses (in progress)
- [ ] I06 — Trust and attitudes (pending)
- [ ] I07 — Rivalries and mediation (pending)
- [ ] I08 — Cooperation and joint activities (pending)
- [ ] I09 — Reputation (pending)
- [ ] I10 — Social outcome learning (pending)
- [ ] H02 — Ageing and development (pending)
- [ ] H06 — Household membership continuity (pending)
- [ ] H07 — Family formation and kinship (pending)
- [ ] H08 — Death-related ownership and relationship consequences (pending)

### 11. Knowledge and memory

- [ ] L01 — Personal and collective knowledge (pending)
- [ ] L02 — Actor-specific memory (pending)
- [ ] L03 — Observation and evidence (in progress)
- [ ] L04 — Testimony and rumours (pending)
- [ ] L05 — Information transmission (pending)
- [ ] L06 — Beliefs and uncertainty (pending)
- [ ] L07 — Identity recognition and reliability (pending)
- [ ] L08 — Investigation and verification (pending)
- [ ] L09 — Map knowledge and reports (pending)
- [ ] L10 — Espionage and corrections (pending)
- [ ] L11 — Memory persistence and learning (pending)

### 12. Progression

- [ ] R01 — Native skill and role experience (pending)
- [ ] R02 — Career progression and specialisation (pending)
- [ ] R03 — Cultivation and applicable special abilities (pending)
- [ ] R04 — Teaching and collective training (pending)
- [ ] R05 — Progression continuity and representation equivalence (pending)

### 13. Organisations

- [ ] C04 — Organisation instruction targeting (blocked)
- [ ] C10 — Delegation to members (blocked)
- [ ] M01 — Collective goals and agency (pending)
- [ ] M02 — Organisational governance (in progress)
- [ ] M03 — Membership and delegation (in progress)
- [ ] M04 — Organisational formation and dissolution (in progress)
- [ ] M05 — Social mergers and splits (in progress)
- [ ] M06 — Political decisions and voting (pending)
- [ ] M08 — Rituals and obligations (pending)
- [ ] M09 — World-system feedback loops (pending)

### 14. Adaptive resolution

- [ ] G07 — Computational splitting (pending)
- [ ] G08 — Computational merging (pending)
- [ ] G09 — Lossless materialisation (in progress)
- [ ] G10 — Lossless dematerialisation (in progress)
- [ ] G12 — Shared state compression (in progress)
- [ ] G13 — Identity interval management (in progress)
- [ ] G15 — Representation-independent outcomes (pending)
- [ ] F10 — Biological state continuity across representation changes (pending)
- [ ] P02 — Singleton-versus-population equivalence tests (pending)
- [ ] P03 — Mixed representation tests (pending)
- [ ] P04 — Split-and-merge continuity tests (pending)

### 15. Replay and interface

- [ ] N04 — World-state checkpoints (pending)
- [ ] N05 — Exact rollback (pending)
- [ ] N06 — Alternative timeline branching (pending)
- [ ] N07 — Identity allocator restoration (pending)
- [ ] N08 — Canonical state digests (pending)
- [ ] N09 — Database integrity (pending)
- [ ] N10 — Deterministic replay (pending)
- [ ] O01 — Actor-independent instruction submission (in progress)
- [ ] O05 — Verified action outcomes (pending)
- [ ] O06 — Time advancement requests (in progress)
- [ ] O07 — Narration grounded in simulation results (pending)
- [ ] P01 — Native-versus-extended regression tests (pending)
- [ ] P05 — Instruction equivalence tests (pending)
- [ ] P06 — Resource scarcity equivalence tests (pending)
- [ ] P07 — Lifecycle equivalence tests (pending)
- [ ] P08 — Replay and rollback tests (pending)
- [ ] P09 — Population scale qualification (pending)
- [ ] P15 — Audit deferred upstream patches (pending)

## A. Actor foundation

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| A01 | Remove designated player dependency | in progress | [Source audit](native-player-independence-audit.md); existing release at installation and native advancement; restoration and current regression results pending. |
| A02 | Universal actor identity | pending | — |
| A03 | Permanent character identities | in progress | Permanent native actor link verification moved into existing authoritative member resolver for both direct and batch materialisation. Qualification deferred. |
| A04 | Population-capable actors | pending | — |
| A05 | Nested actor membership | pending | — |
| A06 | Overlapping social membership | pending | — |
| A07 | Universal actor capabilities | pending | — |
| A08 | Separate social identity from computational membership | pending | — |
| A09 | Exclusive biological execution ownership | in progress | Existing ownership validator now rejects duplicate native actor and latent handles at every inventory validation; separate handle checks removed. Execution transfer remains pending. Qualification deferred. Handle and compressed membership verification now share the existing execution participant inventory, removing a separate native eligibility query. Reverse ownership transfer remains outstanding; qualification deferred.  Universal ownership validation now also requires complete living native actor coverage, not merely validity of supplied handles. Qualification deferred.  Universal inventory construction and verification reuse one native/count ownership snapshot; no repeated census load for default verification. Qualification deferred. Regression fixtures now exercise one authoritative census snapshot across all three checks, including rejection and failure propagation; runtime validation unchanged. Routine CI passed. |
| A10 | Personal, per-member and collective state scopes | pending | — |

## B. Autonomous decision-making

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| B01 | Native actor context construction | in progress | Existing native context and candidate generation now used by the existing selector for all living native actor types; counted context remains separate. Qualification deferred. |
| B02 | Shared candidate generation | in progress | Existing basic and food candidate builders shared; scoring now applies memory projection centrally; specialist candidate discovery remains native-only. |
| B03 | Deterministic highest-utility selection | in progress | [b251c1d](https://github.com/n-a-m-e/rpg-world/commit/b251c1d409666a1d470642371290845c9da5f195): existing integration uses highest utility; native bypass remains; qualification deferred. |
| B04 | Stable decision tie-breaking | in progress | b251c1d: reuse existing lexical tie-break; qualification deferred.  Investigation objective decisions reuse existing deterministic highest-score lexical tie-break. Qualification deferred. |
| B05 | Capability-based action eligibility | in progress | Shared capability_decision and model_allows_activity for native and counted candidates; exact food eligibility; qualification deferred. |
| B06 | Physiological decision priorities | in progress | Existing urgent_choice and activity_interruption retained; counted food feasibility now checks exact eligible candidates; broader physiology remains. |
| B07 | Personality and preference scoring | in progress | Existing score_activity_candidates applies personality and learned preferences through one scoring entry point; native review scoring remains distinct. |
| B08 | Health-adjusted decisions | pending | — |
| B09 | Learned preferences | in progress | Moved existing learned-preference projection into shared score_activity_candidates; both storage paths supply existing verified memory; qualification deferred. |
| B10 | Subjective knowledge constraints | in progress | Native information-bounded candidate generation retained for all living native actor types; counted subjective knowledge not yet ported. Qualification deferred. |
| B11 | Remove resolution-dependent behaviour | in progress | Removed model/instruction and character-type selection bypasses; existing ACTIVE candidate tier and stable utility selection used for all living native actors; review cadence and counted execution remain distinct. Qualification deferred. |

## C. Universal instructions

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| C01 | Common instruction admission | in progress | [52769d5](https://github.com/n-a-m-e/rpg-world/commit/52769d59d315416d5f7e98778b0c01d8726f50ac): shared individual/cohort admission; native actor targeting remains; qualification deferred. Moved the existing stale tick/state guard from isolated explicit choice to ordinary CLI instruction submission, before resolution or mutation; exact instruction retries remain idempotent. Snapshot and retry regression passed; complete representation qualification pending. |
| C02 | Individual instruction targeting | pending | — |
| C03 | Population instruction targeting | pending | — |
| C04 | Organisation instruction targeting | blocked | Existing collective projection requires sched_group_identities and character actors; native institution governance operations are not equivalent to instruction admission. Requires native actor targeting integration; do not create parallel organisational executor. |
| C05 | Instruction authority and priorities | pending | — |
| C06 | Persistent goals and constraints | in progress | Existing native goal synchronization respects interrupted instruction lifecycle as well as expiry and cancellation; qualification deferred. |
| C07 | Long-duration instructions | pending | — |
| C08 | Instruction interruption and cancellation | in progress | 52769d5: shared cancellation; interruption migration remains; qualification deferred. Resume autonomy shares target eligibility and existing cancellation for both representations; collective termination now excludes interrupted and consumed requests. Qualification deferred. Shared cancellation defers native goal synchronization during autonomy resumption until all requests are cancelled. |
| C09 | Instruction progress and deadlines | pending | — |
| C10 | Delegation to members | blocked | Existing projection follows permanent population identities, not organisational authority. Inspected native governance operations do not supply an equivalent instruction delegation operation; retain existing population semantics. |
| C11 | Verified instruction completion | in progress | Live and restored counted receipts use existing complete_action and activity_earns_receipt for one-shot instruction consumption; unmaterialised receipt storage remains separate. Qualification deferred. Collective stay observations now exclude interrupted requests and select eligible stay terms directly without JSON projection. Qualification deferred. |

## D. Activity execution

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| D01 | Universal activity selection | in progress | b251c1d: shared highest-score selection; candidate generation and execution remain distinct; qualification deferred. Shared select_activity now owns handler admission, selected action, instruction attribution and urgent interruption metadata for both counted and native registration. register_action no longer admits scoreless choices outside that selector. Removed the explicit choice/DC CLI path and register_action's one-tick step request; durable instructions now enter the same selection policy. Qualification deferred. |
| D02 | Activity participation | pending | — |
| D03 | Activity start and opening context | pending | — |
| D04 | Activity duration | in progress | Existing waking_duration now applies sleep scaling for native and counted minds; frontier_duration and pinned resolver retained. Qualification deferred. Isolated step now uses frontier_duration and waking_duration for full activity timing, replacing hard-coded sleep/family/meal/verification estimates. |
| D05 | Running activity persistence | pending | — |
| D06 | Activity interruption | in progress | Existing shared effect dispatcher now produces the same interrupted outcome for native and counted settlement; qualification deferred. Counted interruption and completion now use the same effect and receipt path; completion eligibility evaluated once per equivalent state rather than per identity interval. Qualification deferred.  Completion gate reuses existing interruption policy for death and travel; location change remains a completion constraint. Qualification deferred. |
| D07 | Completion validation | in progress | Live native settlement and inherited counted history use existing complete_action for final activity status and finish time; historical validation retained. Qualification deferred.  Native completion now passes the actual shared phase and uses one fresh decision for non-basic settlement. Qualification deferred.  Removed redundant interruption status write before shared completion receipt persistence. Qualification deferred.  Removed four specialist synchronous step overrides; base synchronous caller now uses existing prepare, finish and close frontier hooks. Qualification deferred. Isolated step now persists running activity and advances existing settlement frontier; removed direct completion bypass for admitted actions. Existing isolated midnight preflight remains. |
| D08 | Native consequence execution | in progress | Merged native held and collective-granted possession consumption into existing consume_possession; counted debit already uses same native transaction; specialist effects remain distinct.  Existing synchronous specialist work, social, news, market, aid and meal dispatch now reuses frontier specialist handler with explicit clock advancement; counted specialist effects remain unsupported. Qualification deferred.  Verification, surveying, owned-stock consumption and travel cancellation now share specialist dispatch with synchronous timing retained; family and basic synchronous execution remain. Qualification deferred.  Synchronous sleep and idle reuse the common settlement dispatcher, retaining existing elapsed time and sleep recovery. Synchronous family now enters complete_actor_activity; removed the separate family method. Both modes share feasibility, kin check and finish_family, while preserving the pinned synchronous resolver/skip-actor timing until physiology equivalence is demonstrated. Removed scoreless register_action selection bypass; every registered action goes through select_activity. Qualification deferred. Qualification deferred. All isolated admitted actions now settle through settle_frontier_actor and complete_actor_activity; deleted dispatcher clock-advancement option and separate synchronous family physiology. Existing specialist domain methods retain their direct-call option for historical fixtures. Current production frontier unchanged; differential qualification pending. |
| D09 | Personal and collective effect allocation | in progress | Existing native possession debit shared for individual and counted portions; removed separate inherited food settlement function. Removed completion eligibility bypasses for uncaptured counted meals and inherited native meals; both revalidate current candidates and capabilities before resource debit. Existing origin grant restrictions retained. Qualification deferred.  Removed unreachable absent-food fallback after counted meal eligibility validation. Qualification deferred. |
| D10 | Resource scarcity handling | pending | — |
| D11 | Activity receipts | in progress | Removed duplicated native activity receipt persistence from live settlement and counted-history restoration; existing complete_action owns final persistence. Qualification deferred. |
| D12 | Outcome feedback and learning | in progress | Native held and granted food share reward and learning execution; counted food now uses existing learn method with its existing snapshot storage. Qualification deferred. Counted food settlement now uses existing reward_need alongside shared learn; physiological reward mutation consolidated, storage remains representation-specific. Qualification deferred. |
| D13 | Next-decision scheduling | in progress | Counted idle decisions now use existing idle_waits_for_event including common capability lookup and deadline policy. Qualification deferred.  Removed four specialist synchronous step overrides; base synchronous caller now uses existing prepare, finish and close frontier hooks. Qualification deferred. |

## E. Time and scheduling

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| E01 | One authoritative simulation clock | pending | — |
| E02 | Subday activity timing | in progress | Isolated action duration now uses the common frontier's tick calculation and one-tick advancement; legacy isolated midnight preflight remains. Qualification pending. |
| E03 | Native world process integration | pending | — |
| E04 | Event-driven actor reviews | in progress | Shared idle event eligibility entry point; native ungated providers retain bounded attention; native review cadence remains separate. Qualification deferred. |
| E05 | Physiological wake events | in progress | Shared physiological idle eligibility and sleep duration scaling; wake storage remains representation-specific. Qualification deferred. |
| E06 | Resource availability wake events | pending | — |
| E07 | Instruction deadline events | in progress | Subday wake eligibility now respects instruction time windows and ignores inactive stay constraints. Qualification deferred. |
| E08 | Activity completion events | in progress | Isolated admitted actions persist sched_activities and finish through the existing due settlement frontier. Qualification pending. |
| E09 | Stable execution ordering | pending | — |
| E10 | Resolution-independent deadlines | pending | — |

## F. Physiology and health

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| F01 | Hunger and nutrition | pending | — |
| F02 | Eating and food access | pending | — |
| F03 | Fatigue and sleeping | in progress | Isolated sleep uses the pinned duration and persisted running sleep detection rather than a four-tick override. Removed historical daily meal probe and the singular manual sleep override through all five scheduler layers and mind integration. Sleep now derives only from persisted activity coverage in the scheduler. Concurrent sleep/idle and isolated-versus-frontier physiology replay regression passed; population-wide qualification pending. |
| F04 | Idle and recovery activities | pending | — |
| F05 | Physiological state advancement | in progress | Removed singular skip_actor physiological bypass and forwarding through all scheduler layers. Family activity reward occurs at the common closing frontier; only batch dead/arrival skips remain. Removed singular sleep override; ordinary awake/sleep integration remains shared. Mind progression and concurrent replay regressions passed; population-wide qualification pending. |
| F06 | Health and injury | pending | — |
| F07 | Health-adjusted capacity | pending | — |
| F08 | Care and treatment | pending | — |
| F09 | Need thresholds and urgent interruptions | in progress | Counted sleep interruption and compressed admission now check exact food capability; native and counted resource discovery remains distinct. |
| F10 | Biological state continuity across representation changes | pending | — |

## G. Population and compression

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| G01 | Permanent identity allocation and reservation | in progress | Existing permanent identity allocator returns the actual reserved UID interval to initial cohort creation and demographic births; removed independent newborn UID prediction. Native birth integration remains outstanding; qualification deferred. |
| G02 | Complete background identity coverage | in progress | Universal inventory now includes existing unlinked singleton native latent provider, consistent with authoritative handle verification; autonomous execution and reservoir overlap reconciliation remain pending. Qualification deferred. Extended existing inventory fixture to include real unlinked singleton, linked latent exclusion and unsupported multi-person exclusion. Routine CI passed. |
| G03 | Human population participation | pending | — |
| G04 | Animal population participation | pending | — |
| G05 | Monster population participation | pending | — |
| G06 | Native identity reconciliation | in progress | Direct and batch materialisation now register permanent origins through existing roster refresh rather than duplicate direct reconciliation. Qualification deferred. Native registration now retrieves cohort and background origins in one ordered projection rather than separate queries per actor; latent origin handling retained. |
| G07 | Computational splitting | pending | — |
| G08 | Computational merging | pending | — |
| G09 | Lossless materialisation | in progress | Direct member resolution owns collective instruction synchronization for existing actors and inherited state for newly materialised actors; removed redundant post-resolution refresh. Batch inheritance unchanged; qualification deferred. |
| G10 | Lossless dematerialisation | in progress | Explicit aggregate member detail requests reuse existing dematerialise_group_member and no longer materialise unlinked identities. Linked native actors retain native execution ownership; qualification deferred.  Aggregate background detail requests reuse living unlinked identity inventory and avoid native actor allocation; linked identities retain existing resolution validation. Reverse ownership transfer remains outstanding. Qualification deferred.  Reverse ownership remains blocked by current counted census requiring actor IS NULL and native identity links requiring the actor reference; native review exclusion and linked counted membership must be resolved together. No actor deletion or duplicate state introduced. Qualification deferred. |
| G11 | Atomic execution ownership transfer | pending | — |
| G12 | Shared state compression | in progress | Removed obsolete count projection reader and write validator after checking all production modules and relevant execution tests; authoritative identified membership remains. Full test inventory and qualification deferred. Removed rank-based extraction and proportional demographic transformation (no production callers); migrated existing extraction test to permanent UID membership. Normalized SQL census rows to tuples. Deleted needs-only partition and advancement kernels with no production callers; existing storage/replay test uses full-state food transformation. Qualification deferred. |
| G13 | Identity interval management | in progress | Existing compressed membership read/write validation retrieves contiguous permanent UID ranges directly from the census rather than enumerating singleton intervals in Python; database still scans census rows. Qualification deferred. |
| G14 | Selective participant expansion | in progress | Explicit and batched automatic detail selection share existing auto_detail_mode; counted scheduling eligibility uses census existence rather than administrative detail counts. Ownership transfer remains pending; qualification deferred. Compressed admission and idle reconsideration ignore expired, cancelled and interrupted requests, matching native request lifecycle eligibility; future requests remain conservative blockers. Qualification deferred. |
| G15 | Representation-independent outcomes | pending | — |

## H. Lifecycle

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| H01 | Native birth processing | pending | — |
| H02 | Ageing and development | pending | — |
| H03 | Native mortality processing | in progress | Demographic review selects permanent mortality victims once for both compressed membership removal and native death settlement; redundant derived census reads removed. Native death handler retained; qualification deferred. |
| H04 | Identity retirement | in progress | Ecological and native mortality now retire identities through existing reconcile_group_deaths. Qualification deferred. |
| H05 | Population census reconciliation | in progress | Shared death reconciliation preserves single census adjustment: demographic reviews settle combined births and deaths; external native deaths decrement directly. Qualification deferred. Native death reconciliation settles census once per affected cohort rather than per retired member; native membership consequences retained. Compressed native lifecycle remains blocked by actor-centric upstream operations; qualification deferred.  Demographic reviews validate opening native census against living permanent identities, avoid detail projection for demographic arithmetic, reuse closing count and remove redundant census count in verification. Qualification deferred. |
| H06 | Household membership continuity | pending | — |
| H07 | Family formation and kinship | pending | — |
| H08 | Death-related ownership and relationship consequences | pending | — |

## I. Relationships and social behaviour

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| I01 | Individual relationships | in progress | Existing reciprocal native mediation effect operation reused by both mediation paths; specialist learning retained and rivalry choice uses shared deterministic selector. Qualification deferred. |
| I02 | Collective relationships | pending | — |
| I03 | Family interactions | in progress | Family completion reuses existing local perception operation instead of duplicating observation construction. Both synchronous and concurrent dispatch use complete_actor_activity and finish_family; pinned synchronous physiology preserved pending differential qualification. Superseded synchronous pinned resolver path removed from production; historical reference resolver moved to existing verification scenario. Both execution modes now apply elapsed awake drift and shared closing reward, subject to qualification. |
| I04 | Social contact and presence | in progress | Family observation uses existing local presence predicate; co-location remains distinct from confirmed physical contact. Qualification deferred.  Co-location and local presence now reuse the existing native location reader and presence predicate. Qualification deferred. |
| I05 | Social requests and responses | in progress | Native reply recipient must match recorded invitation target before evidence and learning settlement. Qualification deferred. |
| I06 | Trust and attitudes | pending | — |
| I07 | Rivalries and mediation | pending | — |
| I08 | Cooperation and joint activities | pending | — |
| I09 | Reputation | pending | — |
| I10 | Social outcome learning | pending | — |

## J. Economy and property

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| J01 | Personal possessions | pending | — |
| J02 | Communal possessions | in progress | Existing collective food grant query now validates identified member permission at settlement alongside holder, location and availability checks; candidate discovery reuses location across memberships. Native communal ownership migration remains outstanding; qualification deferred. |
| J03 | Legal ownership and physical holding | pending | — |
| J04 | Personal and collective accounts | pending | — |
| J05 | Resource transfers | in progress | Existing stock operation settles both legs of same-good enterprise transfers for work inputs, returns, specialist ledger settlement and aid; native stock upsert retained. Cross-good conversion remains distinct. Qualification deferred.  Local delivery reuses settled account projection; emergency ration uses the same native opening and closing stock quantities for ledger verification and receipts. Qualification deferred.  Removed supply reconciliation forwarding method; existing shipment reconciliation called directly. Qualification deferred.  Removed cash and quantity forwarding methods; production and supply qualification callers use existing native balance readers directly. Qualification deferred. |
| J06 | Trading and purchases | pending | — |
| J07 | Procurement contracts | in progress | Draft retirement reuses existing terminal projection; native contract replacement remains outstanding. Qualification deferred. |
| J08 | Resource reservations | pending | — |
| J09 | Work and employment | in progress | Work expiry output reclamation explicitly ordered by contract; existing funded settlement retained. Qualification deferred.  Native merchant.authorized_enterprises replaces owner-only worksite admission, retaining active recipe and worker checks. Qualification deferred. |
| J10 | Crafting and production | in progress | Work start and delivery reuse existing native production progress receipt reader also used by metallurgy. Qualification deferred. |
| J11 | Material ageing and quality | pending | — |
| J12 | Regional supply and caravans | pending | — |
| J13 | Economic consequence receipts | pending | — |

## K. Environment and movement

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| K01 | Actor location and physical presence | pending | — |
| K02 | Individual and collective movement | pending | — |
| K03 | Travel plans | pending | — |
| K04 | Navigation and path validation | pending | — |
| K05 | Interior and room navigation | pending | — |
| K06 | Expeditions | pending | — |
| K07 | Environmental conditions | pending | — |
| K08 | Property access | pending | — |
| K09 | Exploration and discoveries | pending | — |
| K10 | Environmental effects on actors | pending | — |

## L. Knowledge and memory

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| L01 | Personal and collective knowledge | pending | — |
| L02 | Actor-specific memory | pending | — |
| L03 | Observation and evidence | in progress | Removed claim creation forwarding methods from evidence and exploration operations; callers use native belief.ensure_claim directly. Qualification deferred. Restored bounded local presence predicate in shared actor_present_at: no retrieval of the remote subject's location; positive/negative report branches assert bounded SQL and rollback independently. Routine CI passed. |
| L04 | Testimony and rumours | pending | — |
| L05 | Information transmission | pending | — |
| L06 | Beliefs and uncertainty | pending | — |
| L07 | Identity recognition and reliability | pending | — |
| L08 | Investigation and verification | pending | — |
| L09 | Map knowledge and reports | pending | — |
| L10 | Espionage and corrections | pending | — |
| L11 | Memory persistence and learning | pending | — |

## M. Organisation and world participation

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| M01 | Collective goals and agency | pending | — |
| M02 | Organisational governance | in progress | Pinned Caerness organization_agency.py provides agency profiles, regimes, capabilities and strategy positions; no equivalent integration implementation found in runtime, population, world or state. Retain native functionality; integration qualification outstanding. |
| M03 | Membership and delegation | in progress | Native continuity.add_cohort_member now owns membership retirement as well as enrolment; existing role, joining date, significance and notes preserved. Organisational delegation remains outstanding. Qualification deferred. |
| M04 | Organisational formation and dissolution | in progress | Pinned organization_lifecycle.py provides formation, dissolution and due lifecycle processing; no replacement integration implementation identified in inspected modules. Native execution coverage not yet qualified. |
| M05 | Social mergers and splits | in progress | Pinned organization_lifecycle.py provides polity merge, unification and breakaway operations. Do not substitute computational cohort split/merge for social lifecycle; native execution coverage not yet qualified. |
| M06 | Political decisions and voting | pending | — |
| M07 | Collective conflict and warfare | pending | — |
| M08 | Rituals and obligations | pending | — |
| M09 | World-system feedback loops | pending | — |

## N. Determinism and rollback

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| N01 | Permanent identity-based execution ordering | pending | — |
| N02 | Deterministic activity outcome randomness | pending | — |
| N03 | Authoritative transactions | pending | — |
| N04 | World-state checkpoints | pending | — |
| N05 | Exact rollback | pending | — |
| N06 | Alternative timeline branching | pending | — |
| N07 | Identity allocator restoration | pending | — |
| N08 | Canonical state digests | pending | — |
| N09 | Database integrity | pending | — |
| N10 | Deterministic replay | pending | — |

## O. Conversational interface

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| O01 | Actor-independent instruction submission | in progress | Removed isolated explicit choice command and moved stale-world guards to existing instruct; native/group admission and concurrent effects qualification pending. |
| O02 | Select any actor or group as instruction recipient | pending | — |
| O03 | Actor-specific observation requests | pending | — |
| O04 | Subjective perspective without player designation | pending | — |
| O05 | Verified action outcomes | pending | — |
| O06 | Time advancement requests | in progress | Canonical CLI documentation uses advance with shared tick commits; migrated DoltLite actor-control replay to instruct + simulate_tick, including concurrent second actor. DoltLite offline passed; production scale qualification pending.  Sequential run CLI removed; fresh-process native continuation commands target actual persisted deadlines using advance. Recovered replay uses one elapsed world tick per transaction. Routine recovered replay/crash harness and checkpointed failure/resume passed; native pinned and scale qualification pending. |
| O07 | Narration grounded in simulation results | pending | — |

## P. Consolidation and qualification

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| P01 | Native-versus-extended regression tests | pending | — |
| P02 | Singleton-versus-population equivalence tests | pending | — |
| P03 | Mixed representation tests | pending | — |
| P04 | Split-and-merge continuity tests | pending | — |
| P05 | Instruction equivalence tests | pending | — |
| P06 | Resource scarcity equivalence tests | pending | — |
| P07 | Lifecycle equivalence tests | pending | — |
| P08 | Replay and rollback tests | pending | — |
| P09 | Population scale qualification | pending | — |
| P10 | Remove redundant decision paths | in progress | b251c1d: removed weighted-selection candidate-generation monkey patch; remaining paths unassessed. |
| P11 | Remove redundant activity paths | in progress | Removed separate synchronous family entry point and scoreless selection branch. Updated existing specialist, scarce food, handoff, idle and supply forwarding regressions for the consolidated contracts; added family dispatch timing/kin checks. Baseline main e5c22a5: 414 routine tests, 6 failures and 23 errors; Python integration and portable runtime failed, DoltLite offline passed. [5bcc906](https://github.com/n-a-m-e/rpg-world/commit/5bcc9060cda95c0bad9877a527ad692051df6f03): production runtime −5 lines (12 added, 17 removed); one method and scoreless selection bypass removed. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365726): 415 routine tests, 4 failures and 8 errors (17 fewer failing/error outcomes, no new observed failures); all affected activity, receipt, contention, replay, specialist and forwarding tests including new family regression passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365724) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365765) pending at that check; subsequent tracker-head portable run 53070495718 failed. Remaining baseline failures: ownership validation fixtures, information selection/presence, native player-independence reopening. Native replay and actual specialist-frontier qualification skipped by CI after routine failure; no claim of full equivalence. Next implementation: reused shared persistent activity, duration, tick advance, closing feasibility/settlement/receipt for isolated step. Removed direct specialist clock-advancement dispatch and single-actor physiology skip. Updated existing family and sleep differential regressions, dispatch and forwarding tests; no new production functions, modules or state. Remaining isolated admission/round-robin probe and legacy domain direct-call flags must be retired with callers; full all-actor campaign qualification outstanding. [e4f1a86](https://github.com/n-a-m-e/rpg-world/commit/e4f1a86c93741ac1f922e9c071416306b974052b): production −21 lines (38 added, 59 removed); [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53071107091) ran 415 tests with the same 4 failures and 8 errors as the baseline; [workflow-fixture follow-up Python run](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249716) also failed routine CI. Family closing reward, isolated-vs-frontier sleep, specialist dispatch, choice replay and supply/news forwarding tests passed. DoltLite replay initially failed because its fixture lacked actor location and mocked the retired path; [1fa2a9f](https://github.com/n-a-m-e/rpg-world/commit/1fa2a9fb18688a7d1bb1699bc36ce07b606558a2) migrated the fixture to real frontier advancement, retaining exact rollback/replay assertions and adding a persisted activity check. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249653) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249707) pending at last check; native and actual specialist campaign qualifications remain blocked by pre-existing routine failures. Isolated step still retains midnight admission and round-robin selection and does not schedule all other free actors; it is disabled on universal production worlds. This batch deleted the obsolete daily meal probe, its action-existence helper, CLI and singular sleep override through the layered scheduler. Replaced synthetic probe tests with retired-command rejection and actual concurrent meal instruction/feasibility/receipt/replay coverage (injected meal kernel); retained existing real sleep and pinned domain qualification. [649d48f](https://github.com/n-a-m-e/rpg-world/commit/649d48f2de9ab35202d3ec2260982c5e95045d13): production net −54 lines across six existing modules; no new production functions or state. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788266): 414 routine tests, 4 failures and 8 errors; exact same failing outcomes as previous main (415 tests), no new observed failures. Retired-probe tests replaced by concurrent feasible/unavailable/changed-plan meal instruction rollback/replay and CLI rejection; affected sleep, mind progression and forwarding tests passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788221) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788295) in progress at this check. Pinned native and specialist campaign qualification remains blocked by routine failures; no full-equivalence claim. This batch retires the explicit step CLI and choice argument from step/register_action/action_receipt, moves optimistic snapshot checks to instruct, and migrates routine and DoltLite choice tests to durable concurrent instructions. Historical sequential run and direct step callers remain until old continuation assertions can migrate. [89751d7](https://github.com/n-a-m-e/rpg-world/commit/89751d7879577cb2a30e335ef2ad6848089210f2): production runtime net −16 lines, no new modules/functions/state; [51fb316](https://github.com/n-a-m-e/rpg-world/commit/51fb3166905244e6b7cfac73a18b25160d2978d9) and [925cb65](https://github.com/n-a-m-e/rpg-world/commit/925cb65f2b05cd24ce327d9c6b1e860a9fa0a8f9) fixed two routine test fixture errors (missing native FK tables and lookup of absent receipt), no production changes. [Final Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53072650720): 412 routine tests (consolidated CLI checks), 4 failures and 8 errors, identical failing outcomes to previous 414-test baseline. Concurrent instruction availability/unsupported-effect handling, exact replay, snapshot conflicts, idempotent retries, removed-command rejection, historical run-resume and later-layer guard regressions passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53072650748) passed concurrent instruction and independent second actor exact rollback/replay. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53072650754) in progress at this check. Pinned native and specialist qualification still blocked by baseline CI failures. Removed sequential scheduler CLI run and migrated recovered scheduler and crash-recovery verifier from isolated actions to three elapsed days of real simulate_tick, preserving exact rollback and receipt/gameplay replay checks and domain assertions. Historical read-only retries use existing action_receipt; fresh-process native continuation branches use existing advance and persisted interaction/contract due days (pinned Caerness schema confirmed). Historical direct setup/failure step callers and next_actor remain pending migration. [653fc1c](https://github.com/n-a-m-e/rpg-world/commit/653fc1c102d5bc7941bf81cc64227b94b05d5bec): production runtime net −13 lines; no new production functions/modules/state. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53073256398) ran 412 routine tests with identical 4 failures and 8 errors to the preceding baseline; recovered scheduler harness (synthetic domain double, real SQLite transactions and actual subprocess death), checkpointed advance failure/resume, retired-command rejection and later-layer guard tests passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53073256317) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53073256359) in progress at this check. Three-day native scenario and deadline-based actual specialist continuations were not run against pinned native checkpoints; full native qualification remains blocked by existing routine failures. No claim of complete representation equivalence. Current batch restores routine CI foundations before retiring the remaining historical step callers: repair stale ownership, stable-score tie and reopened row assertions; enforce bounded subjective presence without new production APIs. Prior baseline 412 tests, 4 failures and 8 errors. [10aad55](https://github.com/n-a-m-e/rpg-world/commit/10aad5504d85fc5e8a8ac865a6125a8de722e88a): production net 0 lines (1 added, 1 removed); no new production functions, modules or state. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53073764519): routine unittest step passed, resolving all 12 previously failing/error outcomes; pinned Caerness native instruction replay also passed; actual specialist frontier qualification in progress at this check. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53073764576) passed; [portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53073764612) in progress. Full campaign/representation equivalence remains unqualified. Next batch: retire remaining historical direct step callers and specialist clock flags using shared frontier and existing persisted deadlines. |
| P12 | Remove redundant schedulers | pending | — |
| P13 | Remove redundant population authority | pending | — |
| P14 | Remove obsolete player-specific integration | pending | — |
| P15 | Audit deferred upstream patches | pending | — |

## Q. Combat, hunting and conflict

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| Q01 | Native combat eligibility and engagement creation | pending | Investigate pinned native combat operations. |
| Q02 | Individual and group combat targeting and instructions | pending | Same applicable rules; no representation restriction. |
| Q03 | Tactical selection, movement and coordinated battle | pending | Investigate battle_tactics and native engagement semantics. |
| Q04 | Equipment, skills, fatigue and morale | pending | Reuse applicable native consequences. |
| Q05 | Injury, treatment, retreat and surrender | pending | Reuse native health and interaction effects where supported. |
| Q06 | Hunting and predator/prey participation | pending | Investigate native functionality; no speculative replacement. |
| Q07 | Casualty identity, mortality and experience reconciliation | pending | Cross-reference H and R; preserve attribution. |
| Q08 | Combat representation equivalence and replay | pending | Compare equivalent engagements, not different tactical scenarios. |

## R. Character progression

| ID | Functionality | Status | Evidence / blocker |
|---|---|---|---|
| R01 | Native skill and role experience | pending | Investigate role_experience. |
| R02 | Career progression and specialisation | pending | Investigate career_reach. |
| R03 | Cultivation and applicable special abilities | pending | Investigate cultivation and seeking. |
| R04 | Teaching and collective training | pending | Reuse applicable native operations; preserve individual outcomes. |
| R05 | Progression continuity and representation equivalence | pending | Preserve identity-specific progression and replay. |

## Implementation order (existing consolidation sequence; governed by roadmap above)

1. Consolidate existing instruction targeting and lifecycle.
2. Generalise existing autonomous decisions and capability eligibility.
3. Consolidate existing activity selection, execution and consequences.
4. Unify physiological advancement and event scheduling.
5. Port existing permanent identities, population ownership and representation transitions to native actors.
6. Integrate existing domain functionality: lifecycle, relationships, economy, environment, knowledge and organisations.
7. Consolidate existing rollback and conversational interfaces; qualify major milestones together.
8. Remove remaining redundant paths and qualify representation equivalence and scale. Record upstream limitations without patching upstream.

### Next functional batches (consolidation continuation)

1. **Regression integrity and subjective presence (A09, G02, L03, P11):** restore current ownership, shared decision selection, bounded local presence and native reopen regressions in one batch. Do not loosen checks. Fix completed CI failures before retiring the remaining isolated path; ongoing runs do not gate unrelated consolidation. Full native qualification remains separate.
2. **Activity dispatch and receipt contracts (D01, D06–D13, I03, P10–P11):** fold remaining synchronous family entry into the existing dispatcher; eliminate scoreless selection; align fixtures with common selection, resource eligibility, exact receipts and layer hooks. Duration/elapsed-physiology migration now routes admitted isolated actions through the persisted frontier. Historical meal probe, manual sleep override and both isolated CLI commands removed. Native choice snapshot protection now uses normal instructions. Recovered replay/crash harness and fresh-process continuation commands migrated to shared ticks. Next migrate remaining historical direct step setup/fault-injection callers and exact continuation assertions; remove isolated admission, round-robin, step and next_actor, then retire specialist direct-call clock flags with their historical callers.
3. **Identity ownership, targeting and admission (A02–A10, C01–C11, G01–G15, P13):** restore inventory validation fixtures and consolidate native/count ownership; make linked counted membership, native review exclusion and reverse handoff atomic; share targeting and receipt lineage. Retain native singleton fallback for unproven effects.
4. **Physiology and scheduling frontier (B01–B11, E01–E10, F01–F10, H01–H08, P12):** consolidate native review eligibility and due events, same need thresholds, urgent interruptions, lifecycle and census transfers; remove redundant per-tier scheduling only once replacement is wired.
5. **Existing domain consequences (I–M):** port native relationship, environment, economy, knowledge, memory and organisation operations in functional groups; require actual native effects, subjective evidence and resource authority. Do not invent counted specialist approximations.
6. **Integrated qualification and interface (N–P):** compare complete real state and receipts against ordered singleton execution across representation changes, validate rollback, repeat deterministic replay and verify production campaign operation. Record any remaining upstream limitation without upstream patches.

Update this tracker with each functional batch: task IDs, existing functions reused or modified, redundant code removed, implementation status, qualification status and blockers. Do not count documentation as functional implementation.
