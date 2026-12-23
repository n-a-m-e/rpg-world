# Recovered autonomous scheduler migration

Reviewed all 26,027 bytes of `migration/recovered/scheduler.py`, the
social-information archive revision, Git blob
`984c36c98a05a328fbac83502ec4bc37fd6f86b2`, SHA-256
`448cbcfefc9a940bd68eac1d48a2e124ae8eb1c5545e3ad87b3c5b538b01f395`.
It matches the original recovered social-information archive byte for byte.
Earlier scheduler revisions remain separate historical review candidates.

## Complete coverage

The eight scheduler tables in `rpg_world.runtime.SCHEMA` exactly match
the original schema. `Scheduler(Loop)` still uses the one native
Caerness database, exploration subday clock, shared persisted receipts
and specialist projections. No independent calendar, inventory or
authority was introduced. All 14 original methods and CLI were reviewed:

| Original definitions | Canonical implementation |
| --- | --- |
| `__init__` | Same native Questless, Caerness, PopSim, Aevum and One Sim imports; shared `upstream.source` does equivalent directory discovery. |
| `install, check, advance` | AST-identical: calibration provisioning, exact recorded parent digest, integrity and memory hashes, real native day transitions, shared clock, per-actor drift/sleep, no midnight with active interior movement. |
| `accounts` | AST-identical `economy.AccountOperations.accounts`, including rejection of fractional roster balances. |
| `partners` | AST-identical `characters.CharacterOperations.partners`, active actual colocated kin. |
| `market_filter` | AST-identical extension point for later layers. |
| `meal_view` | `economy.AccountOperations.meal_view` uses the same roster or observed native stock, affordability/co-location checks and bounded native plan. `characters.CharacterOperations.planning_person` reproduces the original person/needs projection. |
| `decide` | Same candidates, hunger/fatigue/family thresholds, observed-room surveys and deterministic tie-break. `information.pending_map_objectives` joins only the actor's own accepted belief; `characters.load_memory` and `score_action` delegate to the same validated Maxim state and native Aevum scorer. |
| `learn` | Shared character operations preserve event signature, time/valence, the first link's observation timestamp, native memory serialization/hash and the durable activity-learning record. |
| `reward_need` | AST-identical shared character operation, including rounding and recent activity. |
| `meal` | AST-identical: real native trade, external fractional residue checks, Questless and PopSim agreement, exactly one consumed food, preserved coin and learning. |
| `family` | AST-identical: real current kin, native activity resolution, single clock advance, individual co-location perception, private native event and learning. |
| `step` | Same duplicate request conflict checks, round-robin actor, decision, midnight replan, actual verification/survey and later work/story/news/market dispatch, sleep/idle, result and invariants. Shared `action_receipt`, `register_action`, `complete_action` use original SQL and serialization; `action_exists` is the later-layer duplicate barrier. |
| `main` | `python -m rpg_world.runtime` retains install, run, step (including explicit actor/DC) and verify, plus the already-migrated daily-meal probe. Hardened the later-layer CLI barrier, before engine imports, to point to the most advanced installed work/story/supply/news module rather than archived `work.py`. The probe shares the barrier when checking its disposable copy. No simulation logic changed. |

Six scheduler methods are directly AST-identical; three moved
methods (accounts, partners and reward_need) are also AST-identical.
The remaining five use equivalent shared delegates as listed.
The historical five-day explicit meal probe is separately recorded
in [daily meal probe evidence](scheduler-daily-meal-probe.md);
it is not substituted for ordinary autonomous decisions.

## Native replay — 2026-12-23

CPython 3.12.16; actual recovered native source trees from the archive
manifest, not stand-ins. Not all upstream Git revision/dependency locks
are independently qualified. The original exploration parent checkpoint
had logical digest
`7d006c3adda01df94a32493535c7fec9a7cd21c74dd56280e61137f7db2e9b15`
and file SHA-256
`ef03f7ff2aaa9d37e8257dfbf838b3fbfbc1bca93dfbe183eb22feb1a3eb8291`.
The matching original peers are recovered `loop.py` (blob
`aee2b9fee0e5be9ff6cb800362fe58f33c20771c`) and `worker.py`
(`da69a9cc808200db482b8f2b906f270aa4616e4f`).

Both original and canonical code ran the unchanged recovered
`test_scheduler.py` (Git blob
`02a7465e9d4ef0075d1a3fca46a97f981fdb623b`)
on separate disposable copies of the exact parent. Only temporary
import/CLI adapters were used for canonical module names. Results:

- **37/37** historical checks passed in both runs with identical
  check names and order. All **42/42** committed action receipts and
  their persisted decisions matched exactly; every report field
  except raw digest and elapsed time matched, including database
  file size (12,570,624 bytes).
- Both reached day 2, tick 142 from day 0, tick 40. Activities:
  five verifications, three surveys, eleven meals, three family
  duties, eleven sleeps and nine idle actions. Actual failed
  verification retained its objective, then the scheduler retried
  and closed it; independent recipients resolved the three new
  objectives. Previous exploration receipts remained exact.
- Four native purchases, two from external native stock, settled
  real trade contracts. The eleven meals conserved coin and consumed
  one food each. Both actors' final roster accounts matched
  (actor 142: 8 cash/1 food; actor 645: 0 cash/0 food). All
  registered actors shared the same clock and two real midnight
  events. Three co-location perceptions and 14 activity-learning
  receipts were retained; failed verification did not create learning.
- All four injected rollback/replay trials, duplicate no-op retries,
  fresh-process logical restore, deliberate pre-commit process death,
  SQLite recovery, integrity and memory checks passed. The earlier
  exploratory access-worker issue recorded in the daily-meal-probe
  notes did not recur in the actual native verification actions
  exercised here; no claim is made about other untested scenarios.
- Full gameplay digest of both new runs and the separately saved
  original scheduler checkpoint:
  `452737c6d2e69e56f140f9dfe4a51e8eff0c8af3f797036ddfa1c5b1bb7ab844`.
  The unchanged original test driver's narrower audit normalization
  gives exactly the same result as the shared gameplay digest.
  Raw logical digests differ (original replay
  `1cf2aa67c644fecd6b7ed1579981bf456544bcda24b0ba1bd55a6f3557161390`,
  canonical
  `7aae5e2bd58b2370e26a04d0cb5fd15f40b319a0cb7c43194eae9e475161aa44`).
  Native wall-clock audit timestamps are retained in SQL; raw byte
  equality is not claimed. All original input and parent file hashes
  remained unchanged.

After updating the CLI, separately verified the saved historical
scheduler checkpoint (raw digest
`4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`)
and replay copy, including the existing exact `autonomous:0`
duplicate receipt. On another fresh disposable parent copy, the
canonical install, run for two actions, and explicit step for the
third action matched the historical receipts. The updated CLI refused
each of the four later-layer saved checkpoints with exit 2 and the
correct canonical entrypoint, even without native sources. All seven
parent/saved/replay database file SHA-256 hashes were unchanged.

Added five dependency-free tests for conflicting duplicate parameters,
actor-specific accepted pending objectives, fractional roster-balance
rejection, later-layer CLI barriers, and later-layer meal-probe rejection
without advancement. **24/24** routine tests passed with site packages
disabled. These fixtures complement, not replace, native replay.

## Historical reconstruction

Preserved the original file unchanged at
`finished-migration/recovered/scheduler.py`. Overlay matching original
peer files in a disposable directory. For canonical regression, execute
the original `test_scheduler.py` with temporary peer adapters:
`scheduler.py` imports `Scheduler, main` from `rpg_world.runtime`;
`loop.py` imports `rpg_world.state` helpers and
`rpg_world.environment.Loop, main`. Each adapter calls its imported
main only as a script, with the repository on the import path. Never
commit adapters, native source trees or campaign databases.

This is same-host native replay evidence, not independent clean-runner
qualification or a claim that all source versions and upstream locks
are independently reproduced.
