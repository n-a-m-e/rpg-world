# Daily scheduler/meal migration

Original: `finished-migration/prototypes/scheduler-results/run.py` (Git blob
`1e5420448a3689fcc4fde238559a7e74a4c2af71`). The 498-byte driver deleted its
output, copied the previous database with SQLite backup, then ran day.py and
meal.py in that order five times, stopping on subprocess failure and printing
the clock after each complete pair.

The new scheduler-only `daily-meal-probe` command delegates to the canonical
SQLite backup, native day advance, feasible meal planning, scheduler receipt,
native economic settlement, need recovery and integrity checks. It retains
separate day and meal commits and reports only completed pairs, using the
authoritative native day and shared tick. It refuses destructive overwrites.
The historical explicit meal request is scoped to the probe and records the
unmodified autonomous selection in the decision; it never fabricates a meal
or modifies ordinary decision policy. The old day and restore implementations
remain pending separate migration.

## Local evidence (2026-12-22)

- Python 3.12.16, recovered sources from the historical unified-scheduled
  campaign (archive hashes in the recovered source manifest; exact upstream
  revisions are not all verified). Local parent was a scheduler-only copy
  installed from the earlier recovered exploration checkpoint at tick 26,
  not the day-308 legacy prototype parent. Parent logical digest
  `d1d0cf7fd9d074a2060c2aea8481cad082f526ab0db5c449ef1086208d8907b9`.
- Actor 142: all five requested meals completed, days 1–5, checkpoint ticks
  75, 124, 173, 222, 271. Five native meal receipts, one food consumed per
  meal, no coin created; SQLite integrity OK and no foreign-key violations.
  Fresh-process `verify` confirmed tick 271 and all five receipts.
- Two separate local copies produced exactly the same gameplay digest
  `151242617a6988bfbdc8d01fd6f2706fbb0e074ce388eb7672c60f4d2aed7eb2`.
  Parent file SHA-256 unchanged across replay:
  `f2d7de72850d920bb0c5394a0a90c9d0a70feefe1342094ebb517997269ac4b8`.
  These are same-host runs, not independent clean-runner qualification.
- Negative: actor 645 completed four meals (including two native
  purchase/prepare chains), then the fifth day committed but the planner
  returned no feasible meal. No fifth receipt or success checkpoint; database
  integrity OK. This is a recorded failure, not a five-cycle pass.
- Routine tests use an isolated SQLite scheduler double to verify backup,
  order, successful checkpoint output, no overwrite, and fail-fast behaviour.
  They are not upstream engine tests.
- An independent exploratory autonomous action selected map verification and
  hit a pre-existing `SimpleNamespace` local binding error in the access
  worker. This was not part of the explicit daily meal probe and is unresolved.

The original legacy parent and missing meal.py are not reconstructed here.
This evidence verifies the migrated driver against the newer canonical
scheduler, not exact reproduction of the historical day-308 experiment.
