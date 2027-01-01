# Canonical runtime

All integration and optimisation work is subordinate to the
[representation-independent simulation architecture](universal-population-execution.md).
Close differences between individual and population execution, preserve
native singleton fallback for unqualified batches, and prioritise a paired
production campaign over adding new integration layers. The integration
sequence below is not a competing project priority order.

The runtime uses Caerness as the owner of objective world state, identities,
time and transactions. Specialist projections use shared state and explicit
ownership. No specialist projection settles an independent authoritative
transaction. External engines require reviewed sources and dependency locks;
native integration qualification remains pending.

## Entry points

Run `python -m rpg_world --help` for the shared CLI. The supported scheduler
layers are runtime (autonomous), economy (work), story, supply and news
(default). Each layer refuses to bypass a later installed layer. Exploration
has its own entry point: `python -m rpg_world.environment --help`.

Install, advance and verify from a compatible parent database with matching upstream
sources, using disposable copies:

```sh
python -m rpg_world.runtime --sources SRC --db SCHED.db install --base EXPLORE.db
python -m rpg_world.runtime --sources SRC --db SCHED.db advance 10
python -m rpg_world.runtime --sources SRC --db SCHED.db verify

python -m rpg_world.economy --sources SRC --db WORK.db install --base SCHED.db
python -m rpg_world.economy --sources SRC --db WORK.db advance 10
python -m rpg_world.economy --sources SRC --db WORK.db verify

python -m rpg_world.story --sources SRC --db STORY.db install --base WORK.db
python -m rpg_world.story --sources SRC --db STORY.db advance 10
python -m rpg_world.story --sources SRC --db STORY.db verify

python -m rpg_world --layer supply --sources SRC --db SUPPLY.db install --base STORY.db
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db advance 10
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db verify

python -m rpg_world --layer news --sources SRC --db NEWS.db install --base SUPPLY.db
python -m rpg_world --layer news --sources SRC --db NEWS.db advance 10
python -m rpg_world --layer news --sources SRC --db NEWS.db verify
python -m rpg_world --layer news --sources SRC --db NEWS.db view --actor 142
```

Submit a durable request for any ordinary actor using
`instruct ID --actor ACTOR --choice ACTION` (or the existing cohort and permanent
identity targets), then use `advance TICKS` and actor-relative `outcomes`.
Optional `--expected-tick` and `--expected-state` on instruction submission
reject stale observations before any new request or materialisation; identical
instruction retries retain their existing authorisation. Every actor still
uses the same decision frontier. Story and supply support actor-specific views.
Both isolated scheduler commands (`step` and sequential `run`) are removed.
Fresh-process continuation checks use `advance` with native interaction or
contract deadlines rather than action counts. The recovered scheduler replay
uses three elapsed days of the concurrent frontier and retains exact rollback,
receipt and gameplay comparisons. Historical direct step calls remain only
in the older native fixture verifiers and their differential tests.

## Sparse permanent background identities

Opening residuals and explicit anonymous births can be reserved as immutable
UID intervals with their allocation day and origin. A causal instruction or
detail request for an allocated, living UID outside the sample materialises
only that native profile through Caerness's existing PERSONECO trait draws
and person/latent resolution ladder. Opening ages use the native age-band
calibration on a UID-specific random stream; births retain their actual
allocation day and start without an attained cultivation stage. The sample
arrays and aggregate source denominator are unchanged by resolution. A failed
resolution rolls back all intermediate rows. Repeated addresses return the
same native actor, and a native death makes the identity unavailable forever.

The read-only `population-census` CLI reports every native source, its
original expected population, integer identity projection, reserved and
retired UID counts, attributed named residents and unresolved named actor IDs.
The integer projection uses largest remainders with source ID as the tie
breaker and exactly preserves Caerness's reported integer world total; it does
not change the fractional native age-cohort counts. Opening attribution uses
native household residence, then home location, then current location only
when no residence is known, walking the actual location ancestry. A named
person with a background link is counted by that link, not again as a named
resident. Explicit scenario assignments can be supplied as
`--assignment ACTOR SOURCE` to resolve otherwise unknown geography.

`allocate-background-census` freezes verified opening attribution and allocates
one sparse UID interval for each source's remaining population, atomically.
It rejects incomplete source evidence, over-counts, prior reservations and
duplicate allocation. It does not change native headcounts. Both commands
operate on the shared scheduler schema; run them at native world opening,
before adding custom populations or advancing. Temporary travel does not
rewrite the opening attribution. The native identity registry also consumes new
Caerness `life_events` birth/death rows in event-ID order, retaining one immutable
receipt per identity and event kind. A real newborn inherits source attribution
from its native birth-event location and is counted as a named resident, not
another anonymous UID. Death uses its established opening or birth affiliation
(or native background origin); physical travel is not a migration. Unresolved
event geography remains visible. Sampled mortality continues to be recorded by
Caerness's existing identity links, without adding a second death.

The census retains its opening source baselines and reports actual named
birth/death receipts, materialised background deaths, sampled deaths,
implicit birth allocation, represented living identities and population drift
separately from native annual expected births/deaths, aggregate movement and
excess-mortality ledger values. Native expected counts are not automatically
converted into anonymous birth/death receipts: the pinned upstream annual
and movement ledgers do not establish exact individual lifecycle events.
No headcount is changed by recording an individual receipt. Source-level
migration attribution and discrete demographic reconciliation remain open.

This is an addressed-identity and opening census capability, not lossless
simulation of unaddressed residents.
Geographic placement uses Caerness's source-location calibration at resolution;
sources without a usable location are rejected rather than inventing one.
Unmaterialised identities do not yet accumulate individual activity, movement,
relationships or learning. Reinstall the scheduling layer from a native world
to use the current interval schema; obsolete interval formats are not migrated.

## Native background deadlines

The pinned Caerness ProcessRegistry schedules active background processes on
`last_resolved_day + simulation_profiles.cadence_days`, independently of the
actor's next decision. Overdue work is eligible at the next native day.
The existing Caerness resolver performs all metric updates, deterministic
random draws and event logging. At a common checkpoint the independent
background process slot follows actor reviews and precedes the other domain
processes. Early decision wakeups therefore do not resolve background work a
second time. This uses the configured native profile cadence (not temporary
tier promotion).

Role experience uses the same registry, with a separate persisted
`sched_native_role_reviews.last_resolved_day` cursor per enrolled native
profile. The cursor starts at the current native day on enrolment rather than
inventing past exposure. An actor decision never resets the cursor. At the
role deadline the original Caerness role resolver receives the actual elapsed
days, then the cursor advances in the same transaction. Role resolution
follows background resolution and precedes the other registered domains.
The upstream role eligibility rules (including its dormant-tier restriction)
and configured profile cadences remain unchanged; this is not yet a proof of
tier-independent role outcomes.

Native targeted events above their existing wake threshold, physiological
threshold crossings, travel transitions and non-idle activity settlement or
interruption now also invalidate the addressed character's subday idle review
deadline. They share the same wake operation and never advance the clock.
The next native review is shortened only if it was later than the requested
day. An idle review row with a null deadline now means the actor is waiting
for a dependency change, not a fixed retry; an absent row is immediately
eligible for review. Known capability models with no feasible scored action
and closed physiological/social gates can use this event-only wait. Need
crossings use the same thresholds as candidate selection. New visit knowledge,
map objectives, work-site registration and changes to the actor's configured
biology or account invalidate the affected idle review in the same transaction.
The frontier's existing native food-access projection also wakes hungry
event-only waiters when owned food, stock, an account or collective food access
can make a candidate feasible. This is a conservative access signal, not a
resource allocation or a new source of authority.

The four-tick fallback remains for unknown capability models, currently
available scored actions and actors with ungated work, survey or verification
providers whose eligibility may change with time, other actors or the world.
The native world clock and needs integration continue while an actor waits.
This does not yet eliminate per-tick frontier projections or prove exact
next-event scheduling for every provider. The scheduler requires its current
schema (nullable idle review deadline).

## Verified native character execution receipts

Caerness's native decision status is a selection/execution audit, not a
guarantee of the intended effect: the pinned executor also writes "applied"
for some rejected or blocked handlers. The common character review adapter
now records a separate `sched_native_execution` row tied to the exact native
decision and, when present, the selected instruction. Its outcome is
`verified`, `blocked` or `unverified`; the native decision itself is unchanged.

Observe the original domain executor's return value, then check the new
native action-attempt, interaction, contract, shipment, project, search,
operation or resource-ledger record as appropriate. Verify a withdrawal from
the actual changed native force order. A previously refused interaction,
blocked action, stale record, empty resupply review or unrecognized effect
cannot earn a success receipt. The baseline hold intentionally makes no new
commitment; it does not promise later immobility. Verified initiation (for
example a pending interaction, shipment or funded project) is evidence only
of that initiation, not acceptance, delivery or eventual project completion.

Only a verified one-shot action consumes its external instruction. A blocked
attempt remains pending until expiry/cancellation or a later eligible review.
An unverified one-shot is interrupted, not consumed, to avoid silently
repeating a possibly effective mutation. Native decisions executed outside the
qualified character review adapter are exposed as unqualified, not verified.
Character-facing outcomes distinguish native decision_status from
execution_status and identify the persisted effect when available.
The current scheduler schema is required; no old save migration is included.

## Scheduled map verification

A pending, accepted firsthand-verification objective is a normal character
activity candidate when the investigator is at the site's parent location and
PopSim supplies an open round trip. Persist the planned route and its full
outbound plus inbound duration in the scheduled decision. At settlement,
recheck the current objective, route and access policy, then reuse the existing
physical interior movement, Loom challenge, direct observation, Caerness
evidence, Adventure map and Maxim source-learning pipeline without advancing the
shared clock again. A changed route invalidates the scheduled intent; blocked
access and failed challenges do not consume the one-shot instruction. Only a
confirmed or contradicted result earns the verification receipt and training
reward; both are actual evidence outcomes, not assumptions about the map.
Actor-facing outcomes expose the objective, claim, reported and observed
coordinates and check when available.

This is a scheduled local round trip whose interior movement settles atomically,
like the existing survey activity; it is not yet a persistent step-by-step
regional expedition. The routine fixture tests the production lifecycle with
injected external kernels, while the pinned specialist qualification separately
checks the actual PopSim route and duration.

## Explicit verification

On an installed campaign, inspect choices, submit a meal instruction and advance
the authoritative concurrent frontier. For a disposable verification use a
separate installed checkpoint, not the live campaign.

```sh
python -m rpg_world --sources SRC --db CAMPAIGN.db choices --actor 645
python -m rpg_world --sources SRC --db CAMPAIGN.db instruct meal-request --actor 645 --choice meal --kind once
python -m rpg_world --sources SRC --db CAMPAIGN.db advance 48
python -m rpg_world --sources SRC --db CAMPAIGN.db outcomes --actor 645
```

All eligible actors advance together. Sleep recovery is determined by persisted
running sleep activities, not a manual eight-hour override. An unavailable or
invalidated meal does not consume the one-shot request or fabricate an effect.

Layer installation locks and validates the supplied current-schema parent, records its exact logical digest, and installs its schema transactionally. It does not require a previously published campaign digest.

Historical native verifiers use matching source revisions and trusted
checkpoint pairs, with the recorded sequential continuation sizes below.
These are historical assertions, not current advancement policies. Fresh-process
advancement requires DoltLite; those verifiers still require migration of their
direct isolated setup actions and requalification against the concurrent frontier:

| Verifier | Parent | Continuation |
|---|---|---|
| `tests.native work` | Scheduler | 84 work actions |
| `tests.native story` | Work | 100 story actions |
| `tests.native supply` | Story | 260 renewal actions |
| `tests.native news` | Supply | 140 diffusion actions |

Run from the root, e.g.:

```sh
python -m tests.native work --sources SRC --base SCHED.db --db WORK.db --results work-results.json
```

These verifiers use disposable checkpoint copies and are separate from routine
unittest discovery. Test scenario drivers are in `tests/scenarios/`.
Explicit adapters and benchmark worker modes need not be scheduled autonomous
actions. Native qualification also requires independent replay and source
validation.

Contract persistence uses the scheduler's `work_contracts` and
`work_cooldowns` SQL rows. Reservation replay uses the shared
`procurement_reservations` checkpoint at the authoritative exploration tick.
Actor memory is stored in `explore_memory`, and espionage uses one mission/RNG
worker response. No Python object-graph deserialization is needed.

## Integration sequence

Verify upstream URLs, licences, immutable revisions and Python dependencies. Start with Caerness upstream tests, then shared SQLite state and adapters.

The engine registry records configured upstream candidates and execution eligibility. A candidate revision alone does not establish native integration qualification. Keep execution disabled until the required source and dependency checks pass.

1. Economic needs and quests: Caerness, Questless, Aevum, PopSim, Aeon.
2. Character learning: One Sim, Maxim, Ethosutra.
3. Information propagation: Age of Scribes, One Sim, Aevum.
4. Discovery: Genesis, Adventure.
5. Exploration: Autonomous World, BAKERRRR, Brileta, Emergent RPG Engine, Loom, Aeon.
6. Regional consequences: Voidnodes, Questless, Ethosutra.

Talktown and Playing God remain optional. Every loop requires success/failure paths, persistent consequences, subsequent autonomous decisions, reload, idempotency and shared-state integrity. Use actual upstream functionality, not replacement mock engines. Run short and long seeded simulations and compare independent replay outputs. Final delivery: offline Python bundle with locked dependencies, headless structured input/output and portable SQLite checkpoints; test inside ChatGPT separately. All milestones currently unverified.

## Specialist qualification

Autonomous World: MIT root licence at ac786586a5189bd8129abf1f117f67100153160c. Upstream README identifies Python-only web generator and tests/test_web.py, with a separate JavaScript parity test outside our runtime scope. Prefer native physical generation and avoid starting web servers or GUI. Inspect requirements-web.txt and lock only needed dependencies.

Age of Scribes: MIT root licence at a4e474d1702d11801d70501a3118fa2d972934be. Upstream requirements.txt mixes optional services and standard-library names (sqlite3, threading, os, etc.) with real packages; do not install wholesale. Inspect rumour subsystem imports and lock minimal actual dependencies. Preserve upstream tests where applicable.

Both revisions are candidates. No execution or integration qualification yet.

## Caerness upstream candidate

[Inspected revision](https://github.com/ferreiracade-dotcom/Caerness/tree/b1185903d6a23cbe1ba49bb5755d1a42a762582a). Upstream AGENTS.md specifies Python 3.13 and NumPy, schema 108, isolated regression suite and phone ZIP. No root LICENSE, LICENSE.md or COPYING found; review permissions before redistributing. No upstream source vendored.

Use upstream tools/run_suite.py with an absolute output directory. Its main function reports failures but does not return a failing exit status: qualification must independently validate progress.jsonl, require nonzero expected coverage and reject FAIL/TIMEOUT/missing tests. Never rely on process exit alone. Use disposable copies; upstream tests rewrite model request files. Existing tools/package_phone.py provides a portable ZIP and SQLite backup but ZIP timestamps and dependency closure need independent reproducibility verification. Do not distribute upstream canon without permission.


## Scenario commands

Verification scenarios are grouped by domain under `tests/scenarios/` rather
than used as gameplay entry points. The grouped drivers take a scenario selector
before its original options. For example:

```sh
python -m tests.scenarios.procurement --help
python -m tests.scenarios.procurement quest_lifecycle --help
python -m tests.scenarios.verification qualification_tools --help
python -m tests.native work --help
```

The independently grouped economic feedback, meal execution and discovery
drivers accept their existing options directly. See the scenario help for
required trusted inputs and optional native worker paths.

Refresh and clock verification use a scheduler checkpoint and the reviewed
scheduler sources directory, not a separate scenario projection:

```sh
python -m tests.scenarios.checkpoint cross_refresh --profile unified --source-root SRC --fixture SCHED.db --output refresh-check
python -m tests.scenarios.checkpoint cross_refresh --profile clock --source-root SRC --fixture SCHED.db --output clock-check
```

Refresh is read-only, including fresh-process replay. Clock verification advances
the scheduler by 48 half-hour ticks on a disposable copy. It checks the native
calendar, actor needs and shared clock, without changing previous observations
or refreshing memory timestamps. Native trade crash verification uses scheduler
action and learning rows and requires native fulfilment; no separate trade report
or receipt storage is necessary.

