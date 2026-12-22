# Original experiment runtime layout

Recovered historical reproduction information; not a new implementation or a verified rerun.

The closed-loop experiment imports engine, questless, sim.engine, Aevum, Maxim and WorldSim. It copies integration_trial/caerness.db for each branch and sets CAERNESS_DB_PATH to that copy.

Historical source locations:
- newtests/Caerness-master
- /tmp/rpgtest/questless-*
- /tmp/rpgtest/world-history-*
- /tmp/rpgtest/meditrader-*
- /tmp/benchnew/Aevum-main/src
- /tmp/benchnew/Maxim-main/src

The causal-chain experiment creates branch-{factor}.db from the same initial fixture, applies hail conditions, uses Simulation.from_scenario with scenarios/baseline.toml and saves quest.save.

The round-two integration experiment requires integration_trial/caerness.db, quest.json and results.json for trade, history and weather experiments.

Original integration_trial outputs referenced in chat: results.json, genesis_retry.json, caerness.db, village.json, one.db and quest.json. Their availability and the original test.py remain unverified. Do not treat reconstructed substitutes as original artifacts.
