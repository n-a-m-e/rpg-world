# Universal character simulation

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
Existing specialist minds and newly encountered actors with explicitly
mapped native subtypes are discovered automatically in ordered native
identity order. Relational biology profiles configure enabled needs,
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

## Qualification evidence and scope

Code commit
[f8250690](https://github.com/n-a-m-e/rpg-world/commit/f8250690bc4050f9be60e5eaa40c17c9632d3def)
passed [Python integration](https://github.com/n-a-m-e/rpg-world/actions/runs/52718129245)
with 336 routine tests, native instruction replay, alternative timeline and
original restoration, and actual Caerness specialist scenarios. The
[DoltLite offline bundle](https://github.com/n-a-m-e/rpg-world/actions/runs/52718129193)
also passed.

Seven-day actual world test: two co-located native actors, each completed
12 meals and 11 sleeps; one also completed two family activities. A third
native actor's review was explicitly made due in test setup and executed
autonomously. Repeated runs from the same DoltLite checkpoint produced
identical logical state hash
`3e6ddac390cdcda89f971929ed1066a921fb984e685e1544dad2277e14edd900`.
A separate seven-day stay/work scenario completed three funded wage
deliveries. Other tests verify deterministic contention for the same native
food lot, interruption, equivalent own inventory consumption, configurable
human/animal/monster sleep, active native travel concurrent with sleep,
and persistent time-window activation.

These are actual world integrations with explicit initial test calibration,
not proof that all resident characters already have full daily lives.
The native opening has 784 living characters and 430 descriptive subtypes;
no authoritative biological species taxonomy was found. Unmapped characters
retain native, often much coarser, autonomous review profiles. The first
seven-day specialist test did not observe an additional uncalibrated native
review. No production human mind or inventory is invented for them.

## Remaining architecture blockers

* Authoritative biological classifications, needs (including thirst/hygiene
  where biologically appropriate) and reachable resources for every
  applicable native character; actual world-wide subday autonomy.
* Native review/role exposure cadence reconciliation with the subday
  frontier without double-simulating actors or altering native event rates.
* General goal-to-plan and knowledge-bounded movement, area avoidance,
  conditional environmental predicates, and explicit high-priority safety
  rules including non-food emergencies.
* Mature species-specific activities such as hunting/foraging; configured
  species tests are not evidence that native animals already hunt.
* Native craft occupation, interruptible multi-stage exploration, and
  conversion/removal of the remaining synchronous step/run path.
* Actual integrated full-population deterministic replay, plus wider
  coverage of specialist environments, learning, interaction and contention.

The shared frontier deliberately fails closed on unconverted exploration
rather than silently inventing an idle action. The old synchronous path
cannot run while a frontier activity is active, and is not the recommended
conversational interface. Keep the implementation branch separate from main
until these remaining limitations are addressed and qualified.
