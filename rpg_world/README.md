# Canonical runtime candidate

First source-preserving extraction from migration/recovered. State helpers and character projections are shared; the historical scheduler inheritance and checkpoint guards remain. `supply.py` contains regional supply; `information.py` contains the news layer and imports the supply scheduler. The original dependency and scheduler order are preserved. `world.py` contains explicit native population, building-import and political-process operations. These are callable adapters, not automatically scheduled external simulations. Run `python -m rpg_world --help` with required dependencies installed. Not yet fully qualified; reviewed originals are preserved in the pinned pass-86 Git tree. Historical checkpoint and exact upstream sources are required for gameplay.

For the historical five-day meal verification, use an already installed
scheduler-only checkpoint (not a later work/story/supply/news checkpoint):

```sh
python -m rpg_world.runtime --sources SRC --db PROBE.db daily-meal-probe --base BASE.db --actor 645
```

The probe copies the parent, refuses to overwrite an existing destination,
advances one native day and requests one feasible meal for the chosen actor,
then prints the committed shared-clock checkpoint. It stops at the first
failure. It is an explicit verification scenario, not an autonomous campaign
policy. See [probe evidence](../docs/evidence/scheduler-daily-meal-probe.md).

The recovered exploration loop now lives in the canonical environment,
character, information, upstream and state modules. For its original CLI,
run `python -m rpg_world.environment --help`. The old standalone loop has
been archived after native replay comparison; see
[exploration migration evidence](../docs/evidence/exploration-loop-migration.md)
for historical reconstruction and verification.

For a regional-supply checkpoint (before the news layer is installed), use
the shared command with `--layer supply`:

```sh
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db install --base STORY.db
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db run --count 10 --prefix renewal
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db verify
```

The supply layer also supports `step ID --actor ACTOR` and
`view --actor ACTOR`. Its CLI refuses to bypass an installed news layer.
The default remains `--layer news`. See
[regional supply migration evidence](../docs/evidence/regional-supply-migration.md).

The historical 51-check native supply regression is now an opt-in test
against the canonical modules. From the repository root, with the exact
story parent, completed 260-action `renewal` continuation and matching
upstream sources, run:

```sh
python -m tests.native_supply --sources SRC --base STORY.db --db SUPPLY.db --results supply-results.json
```

It tests disposable SQLite copies, preserves the historical JSON report,
and is intentionally separate from routine unittest discovery.

For a story checkpoint (before regional supply or news), use the canonical
story module:

```sh
python -m rpg_world.story --sources SRC --db STORY.db install --base WORK.db
python -m rpg_world.story --sources SRC --db STORY.db run --count 10 --prefix story
python -m rpg_world.story --sources SRC --db STORY.db verify
```

It also supports `step ID --actor ACTOR` and `view --actor ACTOR`. The
story CLI rejects later-layer checkpoints; select the supply or news layer
instead. See [story migration evidence](../docs/evidence/story-migration.md).

Run the historical 66-check story regression separately from routine CI,
using the exact work parent, completed 100-action `story` continuation
and matching upstream sources:

```sh
python -m tests.native_story --sources SRC --base WORK.db --db STORY.db --results story-results.json
```

Both native story and supply verifiers share the same checkpoint-copy
and report safeguards.

For an exploration checkpoint continuing into the autonomous scheduler
(or an already installed scheduler-only checkpoint), use:

```sh
python -m rpg_world.runtime --sources SRC --db SCHED.db install --base EXPLORE.db
python -m rpg_world.runtime --sources SRC --db SCHED.db run --count 10 --prefix autonomous
python -m rpg_world.runtime --sources SRC --db SCHED.db verify
```

The scheduler also supports `step ID --actor ACTOR --dc DC`. Its CLI
refuses to advance a later-layer checkpoint and identifies the correct
canonical entrypoint. See [scheduler migration evidence](../docs/evidence/scheduler-migration.md).

For the historical scheduled campaign continuing into paid production and
procurement, use the canonical work module:

```sh
python -m rpg_world.economy --sources SRC --db WORK.db install --base SCHED.db
python -m rpg_world.economy --sources SRC --db WORK.db run --count 10 --prefix work
python -m rpg_world.economy --sources SRC --db WORK.db verify
```

The installation requires the exact historical scheduler parent and
copies it without overwriting an existing destination. The work module
also supports `step ID --actor ACTOR` and refuses to run, step or verify
a later layer through the work CLI. See
[work migration evidence](../docs/evidence/work-migration.md).

The complete historical 37-check work regression is an explicit native
test. From the repository root, with the exact scheduler parent,
completed 84-action `work` continuation and matching upstream sources:

```sh
python -m tests.native_work --sources SRC --base SCHED.db --db WORK.db --results work-results.json
```

It checks disposable copies, preserving the original work report
(schema, field ordering and final summary line), and is separate
from routine unittest discovery.

For the social-information continuation of the exact historical regional
supply checkpoint, use the news layer (also the default):

```sh
python -m rpg_world --layer news --sources SRC --db NEWS.db install --base SUPPLY.db
python -m rpg_world --layer news --sources SRC --db NEWS.db run --count 10 --prefix diffusion
python -m rpg_world --layer news --sources SRC --db NEWS.db verify
python -m rpg_world --layer news --sources SRC --db NEWS.db view --actor 142
```

The news layer also supports `step ID --actor ACTOR`, with the same
durable action receipts and shared native clock. The supply CLI refuses
to bypass an installed news layer. See
[news migration evidence](../docs/evidence/news-migration.md).

The full historical 44-check news verifier is an opt-in native
regression. From the repository root, with the exact regional supply
parent, completed 140-action `diffusion` continuation and matching
upstream sources, run:

```sh
python -m tests.native_news --sources SRC --base SUPPLY.db --db NEWS.db --results news-results.json
```

It uses the same disposable-checkpoint and report protections as the
story and supply verifiers, separate from routine unittest discovery.

## Runtime consolidation boundary (pass 83)

All 32 consolidation candidates have been individually reviewed against the
12 canonical Python files. See the
[progress ledger](../docs/evidence/runtime-consolidation-progress.json)
for the shared operation locations and the remaining diagnostic logic.
Historical scenario drivers, benchmark policies and qualification checks
are located in tests/scenarios (formerly migration/consolidated). An extracted callable is not necessarily
a scheduled autonomous action; the existing scheduler layering remains in
place, and native integration and retirement require exact-source evidence.

## Shared runtime audit (pass 84)

The [wiring audit](../docs/evidence/runtime-wiring-audit-pass84.md) distinguishes
scheduler-action reference paths from other runtime entrypoints, isolated
worker modes, candidate diagnostics and helpers with no detected reference.
All scheduler layers now share one CLI dispatcher while preserving their
existing commands and verification guards. Benchmark-only forwarding
wrappers without repository callers were removed; the corresponding
`upstream.run_worker` modes and historical benchmark CLI remain available.

## Shared economic operations (pass 85)

See the [procurement and settlement audit](../docs/evidence/runtime-wiring-audit-pass85.md).
Active and historical paths now share stock reads, native trade dispatch, local seller
eligibility, comparison ledger receipts, staged reservations and competitive proposal
helpers where their policies coincide. No specialist projection creates native stock or
settles an independent authoritative transaction. Reservation checkpoint and competitive
proposal interfaces are explicit, not newly scheduled autonomous actions.

## Shared information operations (pass 86)

See the [information and investigation audit](../docs/evidence/runtime-wiring-audit-pass86.md).
Native evidence publication, actor-specific map verification, room sight and investigation
scoring share underlying operations while preserving provenance and legacy tie policies.
Scheduler retries reuse the saved decision instead of rescoring. Anonymous mission worker
modes share assignment without introducing a new scheduler or authoritative state.
