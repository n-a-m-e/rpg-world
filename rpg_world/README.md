# Canonical runtime candidate

First source-preserving extraction from migration/recovered. State helpers and character projections are shared; the historical scheduler inheritance and checkpoint guards remain. `information.py` temporarily contains regional supply and news layers to preserve dependency order without extra modules. Run `python -m rpg_world --help` with required dependencies installed. Not yet qualified; original migration files remain unchanged. Historical checkpoint and exact upstream sources are required for gameplay.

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
