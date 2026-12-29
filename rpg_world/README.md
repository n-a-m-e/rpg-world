# Canonical runtime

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

Install, run and verify from a compatible parent database with matching upstream
sources, using disposable copies:

```sh
python -m rpg_world.runtime --sources SRC --db SCHED.db install --base EXPLORE.db
python -m rpg_world.runtime --sources SRC --db SCHED.db run --count 10 --prefix autonomous
python -m rpg_world.runtime --sources SRC --db SCHED.db verify

python -m rpg_world.economy --sources SRC --db WORK.db install --base SCHED.db
python -m rpg_world.economy --sources SRC --db WORK.db run --count 10 --prefix work
python -m rpg_world.economy --sources SRC --db WORK.db verify

python -m rpg_world.story --sources SRC --db STORY.db install --base WORK.db
python -m rpg_world.story --sources SRC --db STORY.db run --count 10 --prefix story
python -m rpg_world.story --sources SRC --db STORY.db verify

python -m rpg_world --layer supply --sources SRC --db SUPPLY.db install --base STORY.db
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db run --count 10 --prefix renewal
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db verify

python -m rpg_world --layer news --sources SRC --db NEWS.db install --base SUPPLY.db
python -m rpg_world --layer news --sources SRC --db NEWS.db run --count 10 --prefix diffusion
python -m rpg_world --layer news --sources SRC --db NEWS.db verify
python -m rpg_world --layer news --sources SRC --db NEWS.db view --actor 142
```

The layers support explicit action steps (`step ID --actor ACTOR`); runtime
also accepts `--dc DC`. Story and supply support actor-specific views. The
scheduler uses durable receipts, and retries reuse saved decisions rather than
rescoring.

## Explicit verification

To check one day and a feasible meal on a scheduler-only parent:

```sh
python -m rpg_world.runtime --sources SRC --db PROBE.db daily-meal-probe --base BASE.db --actor 645
```

The probe refuses to overwrite a destination and stops on the first failure.
It is not an autonomous campaign policy.

Native verifiers use matching source revisions and trusted checkpoint pairs,
with the stated continuations:

| Verifier | Parent | Continuation |
|---|---|---|
| `tests.native_work` | Scheduler | 84 work actions |
| `tests.native_story` | Work | 100 story actions |
| `tests.native_supply` | Story | 260 renewal actions |
| `tests.native_news` | Supply | 140 diffusion actions |

Run from the root, e.g.:

```sh
python -m tests.native_work --sources SRC --base SCHED.db --db WORK.db --results work-results.json
```

These verifiers use disposable checkpoint copies and are separate from routine
unittest discovery. Test scenario drivers are in `tests/scenarios/`.
Explicit adapters and benchmark worker modes need not be scheduled autonomous
actions. Native qualification also requires independent replay and source
validation.
