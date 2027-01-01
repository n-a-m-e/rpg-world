# Universal actor migration tracker

See [architecture](universal-actor-architecture.md) and [deferred patches](deferred-caerness-patches.md).

Baseline: 173 existing migration tasks. Pending means unassessed for migration, not absent functionality. Track implementation independently of qualification: pending, in progress, ported (qualification deferred), blocked, verified. Preserve IDs. Record implementation evidence and qualification separately. Continue coherent functional batches without waiting for exhaustive intermediate tests.

Mandatory constraints: no new modules, execution engines, duplicate functions, abstraction layers, duplicate state, compatibility wrappers, upstream patches or speculative functionality. Modify existing code and callers, remove superseded code, minimise code growth. Do not introduce replacement architecture. Record blockers rather than bypassing these constraints.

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
| A09 | Exclusive biological execution ownership | in progress | Existing ownership validator now rejects duplicate native actor and latent handles at every inventory validation; separate handle checks removed. Execution transfer remains pending. Qualification deferred. Handle and compressed membership verification now share the existing execution participant inventory, removing a separate native eligibility query. Reverse ownership transfer remains outstanding; qualification deferred.  Universal ownership validation now also requires complete living native actor coverage, not merely validity of supplied handles. Qualification deferred.  Universal inventory construction and verification reuse one native/count ownership snapshot; no repeated census load for default verification. Qualification deferred. |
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
| C01 | Common instruction admission | in progress | [52769d5](https://github.com/n-a-m-e/rpg-world/commit/52769d59d315416d5f7e98778b0c01d8726f50ac): shared individual/cohort admission; native actor targeting remains; qualification deferred. |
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
| D01 | Universal activity selection | in progress | b251c1d: shared highest-score selection; candidate generation and execution remain distinct; qualification deferred. Shared select_activity now owns handler admission, selected action, instruction attribution and urgent interruption metadata for both counted and native registration. register_action no longer admits scoreless choices outside that selector. Qualification deferred. |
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
| G02 | Complete background identity coverage | in progress | Universal inventory now includes existing unlinked singleton native latent provider, consistent with authoritative handle verification; autonomous execution and reservoir overlap reconciliation remain pending. Qualification deferred. |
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
| L03 | Observation and evidence | in progress | Removed claim creation forwarding methods from evidence and exploration operations; callers use native belief.ensure_claim directly. Qualification deferred. |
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
| O01 | Actor-independent instruction submission | pending | — |
| O02 | Select any actor or group as instruction recipient | pending | — |
| O03 | Actor-specific observation requests | pending | — |
| O04 | Subjective perspective without player designation | pending | — |
| O05 | Verified action outcomes | pending | — |
| O06 | Time advancement requests | pending | — |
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
| P11 | Remove redundant activity paths | in progress | Removed separate synchronous family entry point and scoreless selection branch. Updated existing specialist, scarce food, handoff, idle and supply forwarding regressions for the consolidated contracts; added family dispatch timing/kin checks. Baseline main e5c22a5: 414 routine tests, 6 failures and 23 errors; Python integration and portable runtime failed, DoltLite offline passed. [5bcc906](https://github.com/n-a-m-e/rpg-world/commit/5bcc9060cda95c0bad9877a527ad692051df6f03): production runtime −5 lines (12 added, 17 removed); one method and scoreless selection bypass removed. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365726): 415 routine tests, 4 failures and 8 errors (17 fewer failing/error outcomes, no new observed failures); all affected activity, receipt, contention, replay, specialist and forwarding tests including new family regression passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365724) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53070365765) pending at that check; subsequent tracker-head portable run 53070495718 failed. Remaining baseline failures: ownership validation fixtures, information selection/presence, native player-independence reopening. Native replay and actual specialist-frontier qualification skipped by CI after routine failure; no claim of full equivalence. Next implementation: reused shared persistent activity, duration, tick advance, closing feasibility/settlement/receipt for isolated step. Removed direct specialist clock-advancement dispatch and single-actor physiology skip. Updated existing family and sleep differential regressions, dispatch and forwarding tests; no new production functions, modules or state. Remaining isolated admission/round-robin probe and legacy domain direct-call flags must be retired with callers; full all-actor campaign qualification outstanding. [e4f1a86](https://github.com/n-a-m-e/rpg-world/commit/e4f1a86c93741ac1f922e9c071416306b974052b): production −21 lines (38 added, 59 removed); [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53071107091) ran 415 tests with the same 4 failures and 8 errors as the baseline; [workflow-fixture follow-up Python run](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249716) also failed routine CI. Family closing reward, isolated-vs-frontier sleep, specialist dispatch, choice replay and supply/news forwarding tests passed. DoltLite replay initially failed because its fixture lacked actor location and mocked the retired path; [1fa2a9f](https://github.com/n-a-m-e/rpg-world/commit/1fa2a9fb18688a7d1bb1699bc36ce07b606558a2) migrated the fixture to real frontier advancement, retaining exact rollback/replay assertions and adding a persisted activity check. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249653) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53071249707) pending at last check; native and actual specialist campaign qualifications remain blocked by pre-existing routine failures. Isolated step still retains midnight admission and round-robin selection and does not schedule all other free actors; it is disabled on universal production worlds. This batch deleted the obsolete daily meal probe, its action-existence helper, CLI and singular sleep override through the layered scheduler. Replaced synthetic probe tests with retired-command rejection and actual concurrent meal instruction/feasibility/receipt/replay coverage (injected meal kernel); retained existing real sleep and pinned domain qualification. [649d48f](https://github.com/n-a-m-e/rpg-world/commit/649d48f2de9ab35202d3ec2260982c5e95045d13): production net −54 lines across six existing modules; no new production functions or state. [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788266): 414 routine tests, 4 failures and 8 errors; exact same failing outcomes as previous main (415 tests), no new observed failures. Retired-probe tests replaced by concurrent feasible/unavailable/changed-plan meal instruction rollback/replay and CLI rejection; affected sleep, mind progression and forwarding tests passed. [DoltLite offline](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788221) passed. [Portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/53071788295) in progress at this check. Pinned native and specialist campaign qualification remains blocked by routine failures; no full-equivalence claim. |
| P12 | Remove redundant schedulers | pending | — |
| P13 | Remove redundant population authority | pending | — |
| P14 | Remove obsolete player-specific integration | pending | — |
| P15 | Audit deferred upstream patches | pending | — |

## Implementation order

1. Consolidate existing instruction targeting and lifecycle.
2. Generalise existing autonomous decisions and capability eligibility.
3. Consolidate existing activity selection, execution and consequences.
4. Unify physiological advancement and event scheduling.
5. Port existing permanent identities, population ownership and representation transitions to native actors.
6. Integrate existing domain functionality: lifecycle, relationships, economy, environment, knowledge and organisations.
7. Consolidate existing rollback and conversational interfaces; qualify major milestones together.
8. Remove remaining redundant paths and qualify representation equivalence and scale. Record upstream limitations without patching upstream.

### Next functional batches (consolidation continuation)

1. **Activity dispatch and receipt contracts (D01, D06–D13, I03, P10–P11):** fold remaining synchronous family entry into the existing dispatcher; eliminate scoreless selection; align fixtures with common selection, resource eligibility, exact receipts and layer hooks. Duration/elapsed-physiology migration now routes admitted isolated actions through the persisted frontier. Historical meal probe and manual sleep override removed. Next migrate remaining historical isolated callers to instruction/advance and observed receipts, remove isolated admission/round-robin/step/run where no longer needed, then retire specialist direct-call clock flags with their historical callers.
2. **Identity ownership, targeting and admission (A02–A10, C01–C11, G01–G15, P13):** restore inventory validation fixtures and consolidate native/count ownership; make linked counted membership, native review exclusion and reverse handoff atomic; share targeting and receipt lineage. Retain native singleton fallback for unproven effects.
3. **Physiology and scheduling frontier (B01–B11, E01–E10, F01–F10, H01–H08, P12):** consolidate native review eligibility and due events, same need thresholds, urgent interruptions, lifecycle and census transfers; remove redundant per-tier scheduling only once replacement is wired.
4. **Existing domain consequences (I–M):** port native relationship, environment, economy, knowledge, memory and organisation operations in functional groups; require actual native effects, subjective evidence and resource authority. Do not invent counted specialist approximations.
5. **Integrated qualification and interface (N–P):** compare complete real state and receipts against ordered singleton execution across representation changes, validate rollback, repeat deterministic replay and verify production campaign operation. Record any remaining upstream limitation without upstream patches.

Update this tracker with each functional batch: task IDs, existing functions reused or modified, redundant code removed, implementation status, qualification status and blockers. Do not count documentation as functional implementation.
