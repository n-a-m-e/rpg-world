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

## Regional-supply scheduler revision — 2026-12-23

Reviewed the 25,937-byte
`migration/history/unified-regional-supply-campaign/scheduler.py`:
Git blob `54c4cd7021dfae1fad2d0331d58999a6d7951a92`, SHA-256
`44a9731d334deef6caa205c0c42767027b843bf37697371a41869e6fb72569fc`.
It matches the original regional-supply archive exactly. The whole-file
diff against the now archived recovered scheduler differs only by one
later branch in `step`: dispatch of `news:exchange:` to
`news_action`. All other methods (13/14), schema, imports, constants,
and CLI are identical. The canonical `runtime.Scheduler.step`
maintains all earlier regional dispatches (`market:bid`,
`market:delivery`, `aid:collect`), the same action/clock/receipt
lifecycle, and the later news-exchange branch. Their native handlers
are in `economy.RegionalSupplyOperations` and
`information.NewsScheduler`. No earlier functionality is removed,
and the stronger later-layer CLI barriers remain.

### Native comparison

CPython 3.12.16, actual recovered source trees. Replayed the exact
regional-supply scheduler with matching recovered `loop.py` and
`worker.py` peers, and the current canonical scheduler, on separate
copies of the exploration parent identified above. Used the unchanged
original 37-check `test_scheduler.py` driver and the same temporary
canonical import adapters. Verified the current active files and
original peer Git blobs against the repository before execution.

- **37/37** historical checks passed on both replays with identical
  names and order. All **42/42** actions, persisted decisions and
  receipts matched exactly. Both reach day 2, tick 142, with four
  native purchases (two external), 11 meals, three independent
  survey objectives, no pending objectives, and conserved coin.
  All remaining summary/count fields and database size match.
- The full gameplay digest of both replays is
  `452737c6d2e69e56f140f9dfe4a51e8eff0c8af3f797036ddfa1c5b1bb7ab844`,
  matching the original saved scheduler checkpoint. Raw logical
  digests differ (regional replay
  `6d358dd68ba3d3a4221728292d292a981b621ad6e2f6f2b75e1cc73c2e3e4142`,
  canonical
  `5a6dc01e1b4eb9221238cac78442cddde4d7bfb815b6bc37fefff83268c33879`);
  the existing gameplay digest excludes only defined native audit
  timestamps. Exact raw byte equality is not asserted.
- The earlier [regional-supply migration replay](regional-supply-migration.md#earlier-regional-supply-revision--2026-12-22)
  already ran all 260 actions and 51 checks in both implementations
  using this exact original scheduler peer. Its additive empty
  news-cue fields and derived work-contract provenance hashes are
  explicitly accounted for there. Historical receipt selection
  included four paid `market:delivery` actions and five
  `aid:collect` rations, but no autonomous unfilled funded bid.
- As an additional compatibility check, ran the unchanged historical
  `test_supply.py` (blob
  `8f6a7d3f74a37acc105d606fb5ff07325c0922e2`) with canonical
  SupplyScheduler and matching CLI adapters on a disposable copy
  of the original saved regional checkpoint. All **51/51** checks
  passed, validating all 260 existing historical receipts and
  executing fresh native transaction-failure, rollback, replay,
  cancellation, delayed awareness, route closure and restart probes.
  The original saved raw digest
  `66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`
  and copied continuation digest were unchanged after the checks.
  Three shipments of four grain, four paid work jobs, four local
  paid deliveries, 13 meals and 52 conserved integrated cash retain
  their original values. This is a re-verification of saved regional
  state plus isolated native branches, not a claim of another full
  260-action replay.
- Explicit native funded-bid test (not a new autonomous policy):
  on separate disposable copies of that saved checkpoint at tick 967
  (day 20), used the exact original regional peer scripts and the
  canonical SupplyScheduler. In a test-only transaction transferred
  four existing coins from the employer (87) to hungry actor 142's
  existing account (105), verified genuine absence of an eligible
  local seller and real funded need, and requested the existing
  eligible `market:bid` through the scheduler's actual decision
  function (recorded the unmodified autonomous selection). Both
  implementations recorded native private unfilled event 57 with
  quantity two, advanced to tick 968, retained four coins and zero
  food on the actor, did not reduce hunger or create an economy
  journal for the bid, and conserved total native cash. Duplicate
  request returned the exact receipt without changes. After dropping
  only the additive empty `news_cues` field, the two receipts
  matched exactly. Each fixture was rolled back and the full saved
  logical digest matched its pre-fixture value. Neither checkpoint
  nor historical source was modified.
- Added one dependency-free routing regression fixture in
  `tests/test_scheduler.py` for the three regional actions and the
  subsequent news branch: correct handler, one receipt, duplicate
  no-op, and midnight replan without a stale handler invocation.
  Uses handler doubles only for this routing test. **25/25** current
  routine tests pass, separate from the real native checks.

No active runtime changes were needed. Archived the exact original
at `finished-migration/history/unified-regional-supply-campaign/scheduler.py`.
For regional reconstruction, overlay exact matching regional-supply
`scheduler.py`, `story.py`, `supply.py` from finished-migration
and recovered `loop.py`, `work.py`, `worker.py` and
`test_supply.py` from migration/finished-migration into a disposable
directory. This is same-host evidence; independent clean-runner and
exact upstream lock qualification remain outstanding.

## Story-feedback scheduler revision — 2026-12-23

Reviewed the largest remaining migration file, the 25,706-byte
`migration/history/unified-story-feedback-campaign/scheduler.py`:
Git blob `a9bd00c29a547bd3460049deef8ab9145a9d91f4`, SHA-256
`814f0dbc029ba5e16e2d9a16d5097987f172c10ce061db188f0a44b92e2e5d86`.
It matches the exact original story-feedback archive.

A full-file diff against the archived regional-supply scheduler changes
only three later dispatch cases in `step` (`market:bid`,
`market:delivery`, `aid:collect`); the later recovered revision adds
news exchange. All eight schema tables, imports, constants, CLI and
the other 13/14 methods are identical. The existing canonical scheduler
preserves work and social delegation to `economy.WorkScheduler.job_action`
and `story.StoryScheduler.social_action`, respectively, and the same
clock, decision, receipt and retry lifecycle. Later regional and
news dispatch and stronger CLI barriers are retained.

### Native verification

CPython 3.12.16, actual recovered sources. Replayed this exact
story-feedback scheduler with its matching recovered `loop.py`,
`worker.py` peers and the current canonical scheduler on separate
copies of the exact exploration parent described above. The unchanged
`test_scheduler.py` driver (blob
`02a7465e9d4ef0075d1a3fca46a97f981fdb623b`) and the documented temporary
canonical adapters were used. All active modules and tests were
verified against the repository tree before execution.

- All **37/37** checks passed in both runs, with identical names
  and order. All **42/42** action receipts and decisions matched
  exactly, as did every result/report field except wall elapsed
  seconds. Both reached day 2, tick 142 with 11 meals, four native
  purchases (two external), three family actions, eight exploration
  verification/survey actions, and no pending objectives.
- Both raw logical digests matched in these concurrent local runs:
  `0fa1b534618d466af74dc5b417b05566a0e0bb2cb4ff22453645458df8fc3a8b`.
  Both gameplay digests match the original saved scheduler
  checkpoint: `452737c6d2e69e56f140f9dfe4a51e8eff0c8af3f797036ddfa1c5b1bb7ab844`.
  The physical database files also had identical SHA-256
  `990c0bb052bffe7b2cb15f23d2a134a383b745eb7ef740bef3533c60cb56d8d1`.
  Exact raw equality here is not a general guarantee about
  native wall-clock audit fields in separate future runs.
- The [original story-feedback migration replay](story-migration.md#original-story-feedback-revision--2026-12-23)
  already used this exact scheduler peer for 100 additional story
  actions and all 66 checks in both implementations. The only
  later receipt/packet difference was additive empty news metadata;
  the complete gameplay state matched after that documented
  normalization.
- As a fresh compatibility test, ran the unchanged historical
  `test_story.py` (blob `668323758e358ffe7faea442697c963bedac26a9`)
  using the canonical StoryScheduler and temporary CLI adapters on
  a disposable copy of the original story-feedback checkpoint. All
  **66/66** checks passed, validating all 100 historical story
  actions, six actual invitations (four accepted, one rejected,
  one pending), actor-specific evidence, private cues, native
  emotional learning, recognition lifecycle, duplicate receipts,
  failed transaction and crash recovery, later continuation and
  cancellation. This is a re-verification of existing historical
  story state plus fresh isolated native branches, not another
  complete 100-action replay. The copy and original saved raw
  logical digest remained exactly
  `5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`.
  Exploration/work parent, original story checkpoint and all
  original input script SHA-256 hashes were unchanged.
- Extended the existing dependency-free routing test to cover
  `work:start:`, `work:deliver:` and `social:invite:` explicitly
  (same correct-handler, persisted-receipt, duplicate and midnight
  replan assertions). Handler doubles verify routing only; they
  do not replace the above real native engine checks.
  **25/25** routine tests pass, including all seven specialist
  routing subcases.

No active runtime changes were required. The original file is
archived unchanged at
`finished-migration/history/unified-story-feedback-campaign/scheduler.py`.
Reconstruct with matching history `story.py`, `work.py` and
recovered `loop.py`, `worker.py`, `test_story.py` and
`test_scheduler.py` as appropriate, overlaying migration and
finished-migration into a disposable directory. This is same-host
native replay evidence, not independent clean-runner or upstream
dependency lock qualification.

## All remaining scheduler revisions — 2026-12-23

The largest remaining migration file was the work-contract scheduler.
The recursive repository tree contained exactly two unarchived files
with basename `scheduler.py` (205 migration blobs overall):

| Original migration path (under `migration/history/`) | Bytes | Git blob |
| --- | ---: | --- |
| `unified-work-contract-campaign/scheduler.py` | 25,621 | `6050f8a450cb169ccfbd204f5c83123e20f123ce` |
| `unified-scheduled-campaign/scheduler.py` | 25,229 | `04839f3030e7b5d398468c522741b21a4f697ea3` |

Their SHA-256 hashes are, respectively,
`e37236d21f4f64c981ed86e37552feb397869a3fbe4dd3c8e7d11a534c549fef`
and `7b89460d5558a3766e70baf2aab6e1e680e62fade585a3387a35554c99d4b9d9`.
The exact original archive copies match the repository Git blobs.

### Complete pairwise diff and coverage

Compared the complete contents of both remaining files, then all ten
pairs among the five chronological revisions (including the three
previously archived schedulers). The following cells give removed /
added source lines, with no diff-context lines counted:

| Earlier → later | Work-contract | Story-feedback | Regional-supply | Recovered/news |
| --- | ---: | ---: | ---: | ---: |
| Scheduled | 1 / 7 | 1 / 8 | 1 / 11 | 1 / 12 |
| Work-contract | — | 0 / 1 | 0 / 4 | 0 / 5 |
| Story-feedback | — | — | 0 / 3 | 0 / 4 |
| Regional-supply | — | — | — | 0 / 1 |

All imports, constants, and eight table definitions are the same across
these revisions. The earliest has 13 scheduler methods and the others
14. Full source and AST comparison against the latest recovered
scheduler shows only the following work-contract changes:

- Add the default empty `market_filter` method and interpolate it in
  the non-roster native seller query in `meal_view`. The canonical
  `Scheduler.market_filter` is empty for the scheduler-only campaign;
  `economy.AccountOperations.meal_view` delegates to the same hook.
  `economy.WorkScheduler.market_filter` excludes both the actual work
  sites and the escrow enterprise. No reserved work stock is exposed
  as ordinary purchasable food.
- Add the `work:` dispatch case in `step`. The canonical scheduler
  retains the identical branch and calls
  `economy.WorkScheduler.job_action`, which dispatches the native
  production start and fulfillment operations. The action receipt,
  common clock, round-robin progression, duplicate/replan and integrity
  lifecycle are retained.
- Guard the old scheduler CLI against a work-layer checkpoint. The
  canonical runtime guards run, step and verify before loading native
  engines, directing the caller to `python -m rpg_world.economy`
  (or the most advanced subsequent installed layer).

The next three historical revisions only add the already-reviewed
social, regional and news branches in `step`. All other methods are
identical across the historical versions, and their canonical coverage
is listed in the complete coverage table above. No earlier alternate
implementation or additional behavior was found.

### Fresh native equivalence replays

CPython 3.12.16; actual recovered native source trees, exact source
blobs verified against the repository, separate disposable databases,
unchanged original historical test scripts, and temporary adapters for
the canonical module names.

1. Replayed the **42** scheduler actions independently with each of
   the two old schedulers and the canonical scheduler from the exact
   original exploration parent (logical digest recorded above).
   All three passed **37/37** original scheduler checks. Each persisted
   decision and action receipt is exactly identical in SQL, and every
   report field other than elapsed time and raw digest matches.
   The shared gameplay digest is
   `452737c6d2e69e56f140f9dfe4a51e8eff0c8af3f797036ddfa1c5b1bb7ab844`,
   also identical to the historical saved scheduler checkpoint:
   day 2, tick 142, 11 meals, four native purchases (two external),
   three family duties, eight verification/survey actions,
   14 activity-learning receipts, no pending objectives.
   The exact earlier scheduled peers are `loop.py`
   (`dd96281ed48264f24ff9dc71fa344e7a9af76128`) and
   `worker.py` (`da69a9cc808200db482b8f2b906f270aa4616e4f`).
   The work-contract peer `loop.py` is the recovered revision
   (`aee2b9fee0e5be9ff6cb800362fe58f33c20771c`).
   Both used the same original scheduler driver
   (`02a7465e9d4ef0075d1a3fca46a97f981fdb623b`).
2. From separate copies of the exact saved scheduler checkpoint
   (raw logical digest
   `4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`),
   installed work and replayed **84** additional autonomous actions
   with the exact work-contract scheduler/work peers and the canonical
   WorkScheduler. All **37/37** checks in the unchanged `test_work.py`
   (`4c5bbe0dad4ed67e952e9747597eaac100f4e99c`) passed in both runs.
   The original `work.py` was
   `f783768e0438659c0de4dcaabc20b3f8a7835401`.
   All 126 persisted old and new action decisions and receipts are
   exactly identical; work report and summary fields agree except raw
   digest and elapsed time. The complete gameplay digest is
   `e6b1d6a19713e9c39602370f76e04c746f83368bb4deb8cd1a5b5023068ee837`
   in both new replays and the original saved work checkpoint.
   Both end on day 6, tick 305. Four starts and four deliveries
   fulfill all four real contracts, consume eight input units,
   produce eight output units, pay 16 coins in wages, leave zero
   escrow, and lead to six native purchase chains and 13 completed
   meals without creating or destroying coin. Both actors
   independently selected paid work and native learned preferences
   re-entered decision-making. Negative and recovery tests exercised
   both obsolete CLI barriers, rejected early/wrong-actor settlement,
   accepted and unaccepted contract expiry, failed craft start and
   delivery/wage rollback, deterministic replays, duplicate receipts,
   fresh process restart, and actual interrupted-process recovery.

Raw logical digests for the three scheduler replays (scheduled,
work-contract, canonical respectively):

- `6fe966e1e1551cc69773e5573e216913ec2fd5579f69bc686537e7cea07a455f`
- `d4ab70fb54b85fa54df963ca56faf45e3745d5618355fae744fd63e1dac912cf`
- `a26299d34303e5ceda1f198f833a81bbc7adf6980b8e908a4379495e08d8e51e`

Raw logical digests for the work-contract replay (historical, canonical):

- `b4f85274830b73e99004c7007196b7d033955d937aef78e0652a31046830ede2`
- `93b8aaad75014830f592c1fec6c240b655eea97cd4bf66dd038c708123023222`

The shared gameplay digest excludes the defined native wall-clock
audit timestamps; raw byte equality is not claimed. Original source
script and all three input/saved checkpoint file hashes were unchanged.
The original saved work logical digest remained
`d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47`.

Added a dependency-free regression using actual seller-selection SQL
for both the empty default market filter and the work-layer exclusion
of reserved work-site stock and escrow stock, with an eligible ordinary
seller and a no-eligible-seller case. Only the planning step is doubled.
No state mutation occurs in the fixture. **26/26** routine tests pass
with site packages disabled. No production runtime changes were needed.

Both original files are preserved byte-for-byte at their corresponding
paths under `finished-migration/history/`; no `scheduler.py` remains
under migration. For reproduction, overlay the exact matching earlier
scheduler, loop, worker, and (for the work layer) work script and test
driver in disposable directories. The canonical adapters import
`Scheduler, main` from `rpg_world.runtime`, `Loop, main` from
`rpg_world.environment` with helpers from `rpg_world.state`, and
`WorkScheduler, gameplay_digest, main` from `rpg_world.economy`.
The native work replay uses install with the original scheduler base
followed by run with count 84 and prefix work, then the unchanged
historical test driver. This is same-host native replay evidence,
not independent clean-runner qualification or a claim that all upstream
versions and dependency locks have been independently qualified.
