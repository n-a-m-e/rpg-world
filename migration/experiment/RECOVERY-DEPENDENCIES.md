# Historical experiment dependencies

Recovered from prior ChatGPT conversation references and original experiment files.

- `five_chain/test.py`, `chain_next/test.py`, and `integration_round2/test.py` depend on the initial `integration_trial/caerness.db` fixture.
- The original integration_trial/test.py source has not been recovered. Earlier conversation references identify results.json, genesis_retry.json, caerness.db, village.json, one.db and quest.json as preserved outputs, but their current availability is unverified.
- five_chain combines Caerness, Genesis, Questless, One Sim and World History.
- seven_chain combines Caerness, Aevum, Maxim, Loom, The Playing God, Genesis and Text Adventures.
- Historical absolute paths in recovered scripts require the original layout or an equivalent runner setup.

This is a recovery note, not a new implementation or evidence of a successful rerun. Upstream engine source must be fetched by runners, not vendored. Recover or reproducibly regenerate the required initial fixture before certifying these experiments.
