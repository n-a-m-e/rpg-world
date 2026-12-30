# Universal character simulation: milestone 1

## Authority and upstream constraint

Pinned Caerness b1185903d6a23cbe1ba49bb5755d1a42a762582a already reviews actors
in due-day/actor-ID order. Its `engine.simulation._review_actor` explicitly skips
autonomous decisions for the configured `player_state.player_actor_id`. The
integrated runtime leaves that camera unset; a character focus is an external
client concern, not simulation authority. Native reviews are still executed by
Caerness itself.

The specialist roster now discovers existing specialist mind projections instead of provisioning two hard-coded test characters. The specialist mind population itself remains a calibrated vertical slice. It cannot
be expanded by blindly giving every actor an invented enterprise and human
need snapshot. Native actor profiles and native domain objects remain
authoritative. Native and specialist scheduling currently lack unified activity
ownership: native reviews may still produce actions while the integrated
specialist scheduler is active. The next milestone must resolve that overlap.

## Instruction contract

`sched_instructions` references native actor identities instead of the fixture
roster. Records are relational and versioned, with activation and optional
expiry ticks, priority, cancellation, and distinct native-decision or specialist
action consumption receipts. Supported kinds are one-time selection (`once`),
repeated preference (`prefer`), and exact candidate exclusion (`avoid`).
Highest priority wins, then oldest issue tick, then lexical instruction ID.
An avoidance filters lower-priority requests; fallback hold/idle cannot be
excluded. Instructions never create a candidate. An ineligible request waits
until eligible or expiry. No wall-clock time or random draws are added.

Native action keys are prefixed with `native:`; discover them using
`native-choices --actor ID` (read-only). A request is handled at the character's
next native review, not immediately, and uses Caerness candidate generation,
audit, and mutation APIs. In the absence of a matching request/avoidance, native
selection is unchanged. Specialist choices continue using their existing
decision/receipt machinery and the same instruction table.

Example: `instruct rest-request --actor ID --choice native:hold:current_commitments --ticks 96 --priority 10`.
Use `--kind prefer` or `--kind avoid` for persistent behaviour, `--delay N`
for time-based activation, and `cancel-instruction ID --actor ID` to cancel.
These are action-key preferences/restrictions, not semantic goals or spatial
constraints. General semantic goals remain future work. A finite `stay` instruction now uses native hierarchical location containment and cancels disallowed actor travel plans on the shared frontier. Forced native relocation/death interrupts the constraint and keeps the actual location; no teleport or invented movement. A hunger-at-100 rule interrupts sleep and overrides action preferences when an actual food candidate exists; species-specific safety rules remain to be developed. Explicit specialist `step --choice` requests are submitted as one-tick instructions rather than bypassing conflict resolution.

## Next scheduling milestone

Use a fixed half-hour frontier (already authoritative) with persistent due
activity rows and deterministic actor-ID tie-breaking. Advance the clock once
per frontier; native day processes execute once on midnight. A discrete-event
optimization can skip empty intervals only once equivalent replay is proven.
Convert specialist operations to start/progress/finish handlers against their
native state, not a shim that suppresses synchronous clock updates. Preserve
native travel and craft due dates and avoid advancing their clocks twice.
Aevum currently owns only fixture mind snapshots; determine biological needs
from actual actor capabilities before enrolling other species. No claim of
universal concurrency, species support or a seven-day settlement constraint
is made by this milestone.

## Fixed-tick frontier (initial conversion)

`advance` through the checkpointed CLI now calls the shared frontier once per
half-hour. Free specialist-roster actors are evaluated in actor-ID order, and
each receives a persisted activity with an authoritative start and due tick.
All sleep activities recover for the same elapsed interval while other minds
receive awake drift. Idle finishes in one tick, sleep in the pinned Aevum eight-hour duration, and meals reserve elapsed time per planner recipe. Meal settlement
runs the existing native-commerce/Questless conservation handler atomically at
completion, after revalidating its plan and supplier against current balances.
Simultaneous completions settle in actor-ID order. Changed plans or native
location/death interrupts terminate without falsely marking the instruction
consumed. Completion receipts and the activity rows live in the same versioned
database. A failed tick is rolled back by the existing checkpoint transaction.

Family and one-tick work, commerce, aid, social, news and travel-cancellation operations now use the same frontier and call their existing domain handlers at completion without advancing time independently. Native work-order due dates remain authoritative. This does not yet enforce occupation for the full native craft order lifetime. The frontier explicitly rejects unconverted exploration selections instead of inventing an idle activity. The old direct step path cannot run while a frontier activity is
active. This is not a completed universal scheduler: multi-stage exploration must be split into durable stages, and native craft/travel occupation must be reconciled with activity state. Layer-specific refresh and narration hooks are wired but not yet qualified on a complete specialist campaign. The underlying human-centric mind initialization remains a calibrated fixture; roster registration itself is now discovery-based and does not grant resources. Native actor reviews continue on the
native daily timeline while specialist activities use the half-hour frontier.

### Temporary location constraints

Use `instruct town-stay --actor ID --kind stay --location LOCATION_ID --ticks 336`
to request a seven-day stay in the character's native current location or its
ancestor. If omitted, the area is the current location. Only one stay per
character governs at a time, selected by the same priority, issue tick and ID
ordering; lower-priority stays remain pending. Native active or stalled travel
plans whose destination or current segment leaves the area are cancelled using
Caerness ecology and recorded in `sched_constraint_events`. The constraint
does not prevent native forced relocation or death; that interrupts it. These
checks are at the shared frontier and before/after native day processing, not
a full preventive constraint integrated into every domain action provider.

### Specialist registration and native possessions

Scheduler installation no longer injects money, food or the actors 142 and 645.
It registers any living native character with an existing specialist mind and
detects new projections at each frontier. Native characters without one remain
native-scheduled and can receive the same instructions. Account binding
explicitly links an existing enterprise of the character and a native good; it
does not create balances. Missing economic projections do not make a meal
candidate feasible. Work/supply layers still contain historical scenario
calibration and require further extraction into test-only fixtures.

### Native goals and observations

A `goal` instruction links to a native Caerness goal on activation; Caerness
owns its progress, completion and decision effects. Cancellation or expiry
pauses only that linked goal if it is still active; it does not erase personal
goals or their histories. This is not a semantic planner for goals such as
employment or protection: existing native domain providers must supply feasible
concrete activities. The native view command exposes own location, resources,
goals, directed relationships and actor-accessible beliefs/evidence separately.
Like native action discovery, the entire projection is rolled back to eliminate
the upstream actor context cache mutation. The specialist view is query-only.

### Upstream source provenance

The real specialist qualification exposed an unrelated PopSim repository in the
initial registry. The previously tested archive contains Git commit
28dd28ac25c15c43cfba5ba3a4d67976167c8d13 in its ZIP comment; GitHub commit
search located natbannister/popsim at that exact commit, including the expected
people and bounded planning APIs. The pin now points to that immutable source.
No upstream code was vendored or fabricated. Full specialist results require
the actual-world qualification runner to pass.

Native instruction submission/observation now load only native state and
Caerness when required, not all specialist dependencies. Native reviews while
an actor is engaged in a persisted non-idle specialist activity select the
native hold/current-commitments candidate rather than launching a second
commitment. Native domain/environmental processes are not suppressed.

### Native-world installation without a scenario

The base scheduler installs its relational state and shared clock directly on a
pristine native database. It no longer requires creating a reconstructed inn,
calibrating two named actors, or loading unrelated exploration providers.
Navigation and cartography are loaded when an explicit exploration operation
requires them. The actual specialist qualification now uses the production
constructor and installation path; only its test-specific mind and stock
projections are calibrated after installation.

`choices --actor ID --scene` now uses the same discovery command for native
characters and those with specialist projections. It combines feasible native
candidate keys with specialist candidate keys where a projection exists, and
keeps the actor-relative native view distinct from specialist observations.
Use `resume-autonomy --actor ID` to cancel that actor's outstanding external
instructions, including delayed requests; personal goals remain untouched.

### Explicit character biology and capabilities

A native actor may be bound to a relational model with configurable waking and
sleep-recovery rates, sleep duration multiplier, enabled needs, and allowed activity families.
The same Aevum need update and duration providers operate on all configured
characters; model names never select special controllers. An existing mind
cannot be overwritten during binding, and binding creates no cash, food,
location or possessions. Unconfigured native characters retain existing native
behaviour. The model is a capability foundation, not yet a complete animal
hunting or monster ecology implementation; the upstream native schema has
character/institution types but no authoritative species taxonomy.

Profiles may specify explicit native subtype mappings and initial need values.
The shared frontier then discovers all living matching actors, including newly
created ones, in native actor-ID order. No production characters are selected
by ID, and no species is inferred from a profession or unrecognized subtype.
Existing native actors with no biological mapping or mind retain native
reviews; configuring the opening world's missing biological taxonomy and
resource access is still required for universal subday participation.

Active native actor travel now occupies the character without creating per-tick
specialist idle receipts. Caerness owns the route, segment due date and arrival;
the shared frontier keeps needs progressing and schedules other characters.
Explicit travel cancellation remains a feasible instruction. Local activities
are interrupted if native travel starts while they are running. Stalled travel
is not treated as moving; residents at a stop may satisfy available local needs.

### Work integration and native cadence

The grain procurement provider now binds existing native employer, escrow,
recipe, location and worksites rather than creating them from fixed actor or
enterprise IDs. Its raw input budget is the observed initial native quantity.
Use the work installation API with explicit bindings, or the work CLI's
`install --base BASE --work-bindings CONFIG` option. This is still a specific
two-unit food processing contract provider; a general employment system is
not implied by the interface. The native work order owns production due dates.

The initial Caerness opening has 784 living native characters and descriptive
subtypes, not a species taxonomy. No uncalibrated additional native review
was observed during the first seven-day specialist test. The subsequent
qualification explicitly makes a third native actor's existing review due,
then checks that it runs autonomously while specialist actors progress. This
validates shared clock integration at a scheduled review, not daily individual
activity for all 784 actors. The native review cadence and full-world resource
access remain major unresolved architecture issues.

Action instructions may also include `--window START END` using half-hour
indices within the simulation day (0–47); for example `--window 36 12`
restricts candidate selection to the fixed 18:00–06:00 interval, including
across midnight. This is a persistent clock condition, not yet an astronomical
sunset, weather, or general world-state predicate. Once an action starts it
retains its own duration and interruption rules.
