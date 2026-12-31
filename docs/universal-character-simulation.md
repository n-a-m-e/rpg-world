# Universal character simulation

The governing requirement is [representation-independent simulation](universal-population-execution.md).
An individual is a population of one. Biological differences can determine
eligible behaviour, but observation detail, population representation and
external control must not determine simulation semantics. The population
architecture document defines the project priority order and campaign
qualification gate; this guide describes current character mechanisms.

## State authority

Caerness remains authoritative for native identity, character location,
possessions, relationships, beliefs, native goals, travel, production,
commerce, and calendar days. The shared half-hour clock is `explore_clock`;
the native day is the integer division of that tick by 48. The scheduler owns
external instructions and specialist activity lifecycles. Existing Aevum
need snapshots are stored per native identity, and Maxim memory is persisted
against that identity. PopSim planning and Questless ledger projections are
disposable and are checked against native balances before settlement.
DoltLite versions the relational state, including allocation sequences.

Pinned Caerness b1185903d6a23cbe1ba49bb5755d1a42a762582a excludes its
configured camera actor from native autonomous decisions. The integrated
scheduler leaves that camera unset. Client focus does not belong to world
state. Native reviews retain Caerness's due-day/actor-ID ordering; when a
specialist character has a running non-idle activity, its native review
uses the native hold candidate rather than choosing a competing commitment.
Native domain processes remain active.

The pinned PopSim source was corrected from an unrelated repository to
natbannister/popsim at 28dd28ac25c15c43cfba5ba3a4d67976167c8d13,
verified against the earlier test archive's Git commit and GitHub source.
Upstream implementations are not vendored.

## Instructions and interface

All living native characters accept the same relational `sched_instructions`
mechanism. No instruction creates an otherwise infeasible candidate.
Instruction selection is highest priority, oldest issue tick, then lexical
instruction ID; avoidance filters lower-priority requests and safe fallback
cannot be excluded. A once request waits until eligible, and failed,
invalidated or interrupted specialist activities release its consumption.
Instructions can activate later, expire, be cancelled, or be linked to a
native goal. Cancelled or expired linked active goals are paused rather
than deleting their history or personal goals.

Use the layer-specific CLI with `--sources SOURCES --db WORLD`:

* `choices --actor ID --scene`: actor-relative candidate discovery and view.
  Native and available specialist choices share the entry point. Native
  discovery rolls back its upstream context-cache writes.
* `instruct REQUEST --actor ID --choice KEY --ticks N`: once by default;
  use `--kind prefer` or `--kind avoid` for repeated preferences or exact
  candidate restrictions. Native candidate keys are prefixed with
  `native:` and are evaluated on native review days.
* `instruct TOWN --actor ID --kind stay --location AREA --ticks 336`:
  seven simulated days. Area must currently contain the character and may
  be its current native location or ancestor. Then call `advance 336`.
* `instruct OBJECTIVE --actor ID --kind goal --choice DESCRIPTION
  --priority 50`: links to a native goal, not a free-form semantic planner.
* `--delay N`, `--priority N`, and `--window START END`: delayed activation,
  deterministic precedence, and a recurring half-hour clock window for
  once/prefer/avoid. 36–12 means 18:00–06:00 including midnight, not
  astronomical sunset.
* `cancel-instruction REQUEST --actor ID` or `resume-autonomy --actor ID`:
  cancel a request or the actor's outstanding external instructions.
* `advance N`: advance and commit every half-hour frontier.
* `outcomes --actor ID --since TICK`: own specialist activity facts, native
  decision receipts and instruction lifecycle. Internal forecasts and other
  actors' balances are excluded; native decisions preserve their native day
  granularity and are separate from observations and beliefs.
* `checkpoint`, `history`, `rollback TICK --branch NAME`,
  `fork COMMIT --branch NAME`: versioned timeline operations.

Stay instructions are resolved per actor in priority order. Native routes
whose target or active segment leaves the allowed area are cancelled using
Caerness ecology. Forced relocation or death interrupts the constraint and
preserves actual world state; no teleportation. The checks occur on shared
frontiers and around native day processing, not inside every domain provider.

## Shared fixed-tick frontier

The selected architecture is a hybrid of a deterministic fixed half-hour
frontier and native day-based due events. Each free specialist actor selects
an action in actor-ID order and creates a durable `sched_activities` row with
start and due tick. The world then advances once for everyone, including
crossing a native day exactly once. Sleep recovery applies to all sleeping
actors; awake needs drift for others. At completion, activities settle in
actor-ID order and revalidate preconditions and resource contention. Failed
ticks roll back as a transaction. Urgent feasible food at maximum hunger
interrupts sleep without stopping a peer's activity.

The pinned Aevum sleep duration is eight hours for an unscaled configured
mind. Personal food consumes actual held native possessions. Meal plans
reuse native commerce with conserved resource settlement and persisted
learning. Family, work initiation/delivery, commerce, aid, social,
news and travel cancellation handlers no longer advance the frontier
independently. Native active travel occupies the character, retaining native
route/progress and avoiding per-tick idle receipts. Stalled travel can allow
local activities. Native craft due dates remain native; full worker occupation
for craft is not implemented.

## Enrollment, capabilities, and calibration

A pristine Caerness world installs scheduler state without creating the
reconstructed exploration inn, test IDs 142/645, accounts, cash, or stock.
All living native identities and existing specialist minds are enrolled automatically
in ordered native identity order; explicitly mapped native subtypes supersede
baseline life-stage models. Relational biology profiles configure enabled needs,
activity capability families, initial needs and drift/recovery/duration
multipliers. A configured animal and monster use the same rule interface
as a human, with different parameters; no resource or new location is granted
by biology binding. Existing need state cannot be overwritten by binding.

Account binding links actual actor-owned native enterprise and good.
The work installer likewise requires explicitly configured native employer,
escrow, raw input, recipe, location and worker sites rather than provisioning
scenario-specific facilities or assets. The current work provider is a
specific two-unit food-processing procurement contract, not general work.
Other calibrated specialist layers still require extraction of their
historical setup. Test-only provisioning lives in qualification scripts.

## Variable simulation detail

Caerness is the sole identity/location owner, including populations that
have not been resolved to named actors. The implementation takes the
mechanisms from four pinned projects, not their entire mutable worlds:

| Mechanism | Authoritative integration |
| --- | --- |
| Caerness POPLIFE/POPBACK and PERSONECO01 | Native aggregate demographic cohorts, identity reservoirs, native resolution links and native resolution-controller reviews. |
| Autonomous World `game/systems/abstract_sim.py` | Anonymous cohort-level processing with explicit detail handoff; no second settlement stocks, wealth or geography. |
| BAKERRRR `game/system_support/actor_attention_runtime.py` | Only actors requiring a decision or feasible urgent interruption run the expensive candidate evaluator. Attention is derived from activity and need state, never camera/user selection. |
| Ethosutra CHRONOS (`v3/calendar.py`, `v3/lazy.py`) | One integer frontier, persistent due events, deterministic ordering and exact integer carry. No separate calendar or independently advancing character clock. |

Autonomous World, BAKERRRR and Ethosutra are architectural references here,
not imported end-to-end simulation engines. Their original player-distance,
real-time, process-local queue or independent-calendar assumptions are not
compatible with this world's authorities. No upstream source was copied
into the repository.

### Human background identities

The native monthly identity-reservoir step now runs on its due native day
after the native world processes, in partition-ID order. Resolved identities
are excluded from sampled age/mortality steps; their original sample slots
remain archival, and linked person profiles are reconciled with the native
actor's life status. Aggregate Caerness population totals remain with
the existing demographic owner. Sample deaths cannot expose the same
dead identity through the person or latent resolution provider.

`instruct REQUEST --background PARTITION UID --kind stay --ticks N`
addresses a pre-existing **known** background identity, resolves it
through the native resolver, and submits the ordinary instruction in the
same transaction. Repeated resolution returns the same actor. This is a
causal/admin entry point, not a global census exposed through perception.
The pinned PERSONECO01 direct resolver emits an invalid adolescent life-stage value for ages 13–17.
For those profiles, the native POPBACK-to-latent ladder now preserves the
pre-existing name, birth, sex, location and cultivation facts before using
the native youth-compatible materializer. Sampled identities without a richer
person profile also use that native latent ladder.

### Anonymous ecological populations

For previously unrepresented populations (for example, a pack or monster
group), the native `cohorts` row owns population estimate and the location
of its anonymous remainder. Do not duplicate an existing POPBACK source.
`cohort_memberships` links individual native actors; a promoted member's
actual position is its native actor position. The group count is the
living origin cohort, not a claim that all resolved members are still
physically together. The anonymous remainder is the total minus living
resolved members. A resolved death debits the cohort once; anonymous
mortality never applies to the resolved actor. Member ordinal allocation
and historic links persist; anonymous members do not have invented names,
ages or biographies before resolution.

`sched_population_groups` stores only configuration, the next due tick
and deterministic integer birth/death residuals. Explicit per-review
parts-per-million rates apply to the anonymous remainder, and
`sched_group_reviews` records actual changes. Due groups run in (tick,
cohort ID) order on the shared frontier, after native domain/day advancement
and before specialist activity settlement. These are a limited homogeneous
demographic model, not a predator/prey or carrying-capacity model. There
is no automatic creation of ecological populations or transfer of goods
from nonexistent sources. Configured species' resolved actors use exactly
the existing Aevum/PopSim/native capability-gated scheduler.

Setup commands (on the installed scheduler layer):

* `define-biology MODEL --configuration FILE` (JSON input for the existing
  biology definition API, including explicit initial needs).
* `create-group NAME --location ID --model MODEL --population N
  --cadence-ticks N --birth-ppm N --death-ppm N`.
* `group-view COHORT` gives an administrative read-only count.
* `resolve-group-member COHORT ORDINAL` resolves an individual in order
  (first ordinal is 1; retry the same ordinal to retrieve that actor).
* `instruct REQUEST --group COHORT ORDINAL --choice KEY --ticks N`
  atomically resolves an anonymous individual and submits the same
  instruction used by any other actor.
* Actor-relative `choices`, `outcomes`, `instruct --actor ID` and normal
  rollback continue to use the resulting native actor ID.

### Reversible identified simulation detail

The ecological and human population owners are not joined by a second
life simulation. When an individual is resolved to a native actor, its
identity stays materialized even when its execution detail is reduced.
A named actor is never returned to anonymous demographic mortality.
The native cohort census reports anonymous, identified aggregate, and
identified detailed counts without changing the native total.

`sched_actor_detail` records a character's explicit or automatic execution
policy and its current physiological representation. This is distinct from
Caerness's native significance/review resolution: the native review tier,
due time, life and hazard exposure are **not** rewritten on an execution
representation transition. All living native character IDs may request
the policy, regardless of their origin or subtype.

For configured minds, detailed quantities are owned by the existing
Aevum actor payload; when aggregate, the exact needs are removed from
that payload and held once in the relational, content-addressed
`sched_need_states` / `sched_need_values` tables. Each member references
one shared state, with no duplicate authoritative needs. Each scalar
is encoded losslessly as numeric text to preserve the original integer
or floating-point representation and exact hash. Full mind projections
are reconstructed by the same actor-relative accessor. Other facts
(personality, history, relationships, current activity, possessions,
goals, knowledge and memory) remain in their existing authoritative
actor-specific stores.

A due need event runs the pinned Aevum kernel once per group of equal
physiology, enabled-need set, elapsed time and sleep/awake rate. Entire
co-moving groups update as a set; only divergent members split, and
equivalent members can merge again. Actor-specific learning, resource
contention, decisions and activity completion keep their normal ordered
execution. Per-actor effects therefore copy on write; no character shares
another's inventory, beliefs or personality through aggregation.

Use the active scheduler layer with:

* `set-detail aggregate --actor ID`: reduce processing representation.
* `set-detail detailed --actor ID`: reconstruct the individual's full
  physiological state without changing the time or active activity.
* `set-detail auto --actor ID`: return to deterministic adaptive selection.
  Automatic mode promotes while an eligible one-time instruction is
  pending or the current hunger need is urgent; it otherwise aggregates.
  Native significance/cadence remains separately authoritative.
* `detail-view --actor ID`: inspect the administrative representation
  and number of identified actors sharing the physiological state.
* `set-detail POLICY --background PARTITION UID` or
  `set-detail POLICY --group COHORT ORDINAL`: use the same policy API,
  resolving a previously anonymous or sampled identity atomically when
  required.

Production installation now provides baseline physiological models for all living
native identities; the existing native individual review and aggregate domain
processes remain authoritative. Explicit species configurations supply more
specific activities and rates. The actor is not a second simulation object. Mode transitions,
group memberships and scalar quantities are all in the DoltLite state.
No fixed-tick checkpoint is skipped; aggregate need evolution is exact
for the pinned Aevum kernels, not a statistical approximation. General
group-level decision selection is not batched because private knowledge,
available resources, and other actor-specific inputs may differ.

## Universal default enrolment

A production installation automatically enrols all living native character IDs,
then enrols native births and newly resolved or otherwise materialised characters
on the shared frontier (or immediately when addressed through an instruction or
detail transition). Institutions and dead/historical identities are not enrolled.
The built-in `native/...` biological defaults are declarative parameters in
relational tables: human life-stage profiles determine age-appropriate
capabilities and sleep parameters, and unknown subtypes use conservative
baseline needs. Explicit configured species/subtypes override defaults.
Caerness's descriptive subtype is not treated as a species taxonomy;
the default is not an assertion of species-specific physiology. Existing
character needs are preserved. No production installation creates food,
money, enterprises, relationships or knowledge for an actor.

All enrolled minds use the same reversible need-state mechanism. Opening
characters with identical needs initially share a single content-addressed
state. Native-held food and locally owned native food stock are consumable
where available; explicit account models retain their existing native meal
planner. Characters without resources remain hungry rather than being
granted free resources. Native health, demographic life stage, economics
and individual significance reviews remain native authority, and specialist
physiological quantities are not native health capacity or mortality.
A no-action choice schedules a bounded future reconsideration rather than
manufacturing idle actions every half-hour; the world and needs continue.
New instructions are checked immediately. Use the concurrent instruction +
advance interface, not the old synchronous step, for a production world.

The full-population actual-world qualification is separate from the earlier
narrowly calibrated specialist scenarios. The latter retain test-only
selection of minds to precisely verify isolated resource and activity
effects. The production qualification exercises every opening identity,
new life-stage and configured species actors, and identical replay.
This is a baseline for all identified living entities; anonymous demographic
counts still run through Caerness and ecological group processes until an
identity is resolved. Species-specific diet, hunting, dependent care,
universal resource acquisition and arbitrary activities still require their
respective native/specialist providers.

The first production-population qualification (commit
[9e3dcafe](https://github.com/n-a-m-e/rpg-world/commit/9e3dcafef43eb1af6c7baeea730de057f9b537a1),
[Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52847285603))
passed 339 routine tests and the complete focused specialist suite.
The actual opening census contains 782 active characters and two historical
records, not 784 living characters. Every one of the 782 had real reversible
physiology. With three newly created characters, all 785 completed sleep
during the 32-tick shared frontier and replay matched logical hash
`b3958432e4583c9c5e8d8df4b08bc3c495b86df7492e20f04cd7adf9cc12d2a0`.
The extended production scenario passed at commit
[c336f220](https://github.com/n-a-m-e/rpg-world/commit/c336f220acb87d5e381a3ed1211f9fcde5ebe852),
[Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52848234908).
Seven shared world days (336 ticks) included 787 initial and late participants,
all 787 completed sleep, and the targeted settlement constraint, repeat
consumption of actual owned stock, native reviews, native birth, population
identity handoff and species-specific sleep durations passed. The complete
logical hash was identical on both DoltLite branches:
`c881d89456370bd9676daf890d38b09704b2d56c47b85701cd184340eb769390`.
First simulated week took about 142 seconds in CI, not including setup or
replay. The full-world test checkpoints each day; the production
checkpointed advance API publishes each tick. The historical count in earlier reports is retained
as evidence of the former policy test, not a living census.

The final shared instruction enrolment code
[5eda596f](https://github.com/n-a-m-e/rpg-world/commit/5eda596f28d802f36c5370090a6331b407e18e50)
repeated qualification successfully with exactly the same full-world logical
hash above on an independent run:
[Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52848874945),
[DoltLite offline bundle](https://github.com/n-a-m-e/rpg-world/actions/runs/52848874897),
[portable runtime](https://github.com/n-a-m-e/rpg-world/actions/runs/52848874893).
All three workflows passed. The second runner's first full week took about
162 seconds, excluding setup and replay.

## Qualification evidence and scope

The production-population qualification above is not an isolated fixture.
It installs directly into the pinned opening SQL on DoltLite; every living
identity is checked for actual biological state, and all initial and
late participants are processed on one clock. Explicit resources and species
parameters used to exercise transactions and variation are created only by
the qualification script, never normal installation.

The same Python integration run passed 339 routine tests plus independent
native instruction replay and timeline branching and the existing focused
Caerness specialist tests: seven-day meals and sleep, actual limited stock
contention, urgent hunger interruption, equivalent consumption of held food,
native ongoing travel alongside sleep, conditional activation, three funded
work deliveries, population identity promotion and native demotion, mortality
accounting, youth resolution, and exact aggregate/detailed cross-day gameplay
equivalence. Earlier qualification commits and evidence remain in Git history.
These tests do not prove every species has all possible activities or that
every character has access to food, work, or other resources.

## Remaining architecture blockers

* More authoritative species classifications, needs (including thirst/hygiene
  where biologically appropriate), and reachable resources for every
  applicable native character. Baseline world-wide subday autonomy is enrolled.
* Native review/role exposure cadence reconciliation with the subday
  frontier without double-simulating actors or altering native event rates.
* General goal-to-plan and knowledge-bounded movement, area avoidance,
  conditional environmental predicates, and explicit high-priority safety
  rules including non-food emergencies.
* Mature species-specific activities such as hunting/foraging, ecological
  resource coupling, and promotion/demotion under actual environmental
  events. Configured cohorts are not evidence that native animals hunt.
* Native craft occupation, interruptible multi-stage exploration, and
  conversion/removal of the remaining synchronous step/run path.
* Ecological resource coupling, wider coverage of specialist environments,
  learning, interaction and contention, and universal species-specific
  activity planning beyond the baseline provider.

The shared frontier deliberately fails closed on unconverted exploration
rather than silently inventing an idle action. The obsolete synchronous path is rejected in new universal campaigns;
use the common instruction and checkpointed advance interface. Keep the implementation branch separate from main
until these remaining limitations are addressed and qualified.
