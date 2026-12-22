# Recovered exploration loop migration

Reviewed all 30,185 bytes of the latest recovered `loop.py`. Its unchanged
original is `finished-migration/recovered/loop.py` (Git blob
`aee2b9fee0e5be9ff6cb800362fe58f33c20771c`; SHA-256 in the implementation
checksum manifest). This is the recovered social-information archive version,
not either of the earlier historical loop revisions.

## Definition-by-definition coverage

| Original definition(s) | Canonical implementation and review |
| --- | --- |
| `dump, sha, digest, row, val, data, connect, backup, integrity` | `rpg_world/state.py`: all nine definitions AST-identical. |
| `SCHEMA` | `rpg_world/environment.py`: identical SQL for all 15 exploration tables, fields, keys and relationships. |
| `Loop.__init__` | `environment.Loop`: identical upstream imports, Adventure extraction, object-code mapping; source resolution delegated to `upstream.source`. |
| `Loop.worker` | `upstream.run_worker` and native layout/access dispatch. Single-actor access remains compatible; multi-actor access is also supported. Removed an inner `SimpleNamespace` import that shadowed the module import and caused access execution to fail. |
| `init, clock, advance, layout, rooms_at, mask, path, find_room, move, map, retry` | `environment.Loop`: all 11 definitions originally AST-identical; NumPy is now loaded inside `mask` only, for dependency-free registry/guard testing. |
| `perceive` | `environment.Loop.perceive` calls `record_path_knowledge`; observations retain the same actor, physical room, tick, visible objects and payload, with duplicate/conflict guards. |
| `memory` | `characters.CharacterOperations.memory` uses `load_memory`, `observe_outcome`, `store_memory`; same signature, validation and native Maxim feedback at the shared clock with decay disabled. |
| `run` | `environment.Loop.run` keeps transaction receipts, physical path/access/movement/map stages and continuation. Native testimony, recipient-only map reconstruction and verification-objective inference delegated to `information.transmit_map_report`, `reconstruct_received_map` and `map_verification_objective`. |
| `verify_objective` | `environment.Loop.verify_objective` keeps pending-objective validation, scheduled or independent Aevum selection, route and access revalidation, movement and return. Native Loom challenge uses `characters.capacity_check`; direct observation and belief changes use `information.verify_map_with_evidence`; map and Maxim learning persist in the same database. |
| `main` and module entry point | `python -m rpg_world.environment` retains the original init/run/retry/verify CLI and guard against bypassing the installed scheduler. |

The standalone loop refuses a legacy independent integration clock and day
boundary advancement; the canonical scheduler owns native day transitions.
Newer scheduler layers continue to call the same `Loop` and shared tables.

## Local native comparison — 2026-12-22

Python 3.12.16. Used the previously recovered upstream source tree and the
archived native Caerness base, SHA-256
`aa0dd472510eebe08a49c701350d4e39f6de070e58b1d551d1288ecc548b9d0a`
(unchanged before/after). The source archive identities are recorded in the
recovered source manifest; exact Git revision and dependency qualification is
still incomplete. Both copies ran the **unchanged** `test_loop.py` regression
suite, the candidate via a temporary import/CLI adapter to the canonical
package. No mock upstream engines in these native runs.

- All **25 checks passed** in each run: transaction rollback, full replay,
  correct report confirmation, duplicate/conflicting IDs, failed challenge
  without false knowledge/learning, retry, contradiction and subsequent
  source-value learning, closed access and reopening, competing need selection,
  private-room refusal, stale layout rejection, uninvolved actor isolation,
  physical return, shared database integrity and fresh-process restore.
- All seven receipts, 89 stages, 10 rooms, 35 objects, 14 maps, five reports,
  five objectives, five checks, four learning records and 18 visits matched.
  Pending objectives, all test results and exact logical digest matched.
- Final legacy and canonical SQLite files were byte-identical (11,968,512
  bytes, file SHA-256
  `ef03f7ff2aaa9d37e8257dfbf838b3fbfbc1bca93dfbe183eb22feb1a3eb8291`); final logical digest
  `7d006c3adda01df94a32493535c7fec9a7cd21c74dd56280e61137f7db2e9b15`.
- A second candidate run after the lazy NumPy import change also passed all
  25 checks and reproduced the byte-identical database. Only elapsed run time
  differed. Same-host comparison, not independent clean-runner qualification.
- The unchanged recovered `test_scheduler.py` suite also passed all **37
  checks** over 42 canonical scheduler actions using the reproduced exploration
  checkpoint as parent. Five verification actions and three new surveys ran;
  failed objectives were retried, all pending objectives resolved, two native
  days crossed, previous receipts remained intact, and fresh-process/crash
  recovery passed. Final tick 142, day 2; scheduler logical digest
  `afac52e10baa000002897184fc73b70b02257209a8aa432db8014bd45559f3c5`.
  This confirms the scheduled-decision branch and shared clock integration
  against the local recovered fixture. For this run the temporary adapter also
  exposed `sha, data` from state, with a peer `scheduler.py` importing
  `Scheduler, main` from `rpg_world.runtime` and calling main when executed.
- Routine unit tests (11 checks) additionally pass without installed
  site-packages: layout/receipt/clock guards and import isolation exercised
  through small synthetic fixtures. These are not native-engine qualification.

## Reproduction and historical access

Use the canonical CLI for exploration gameplay and verification:

```sh
python -m rpg_world.environment --sources SRC --db COPY.db init --base BASE.db
python -m rpg_world.environment --sources SRC --db COPY.db run first --dc 12
python -m rpg_world.environment --sources SRC --db COPY.db verify
```

The original recovery scripts import peer files by their historical names.
To replay them unchanged, assemble the two recovery directories in a fresh
temporary directory rather than running the incomplete migration directory:

```sh
HISTORICAL=$(mktemp -d)
cp -a migration/recovered/. "$HISTORICAL/"
cp -a finished-migration/recovered/. "$HISTORICAL/"
python "$HISTORICAL/test_loop.py" --sources SRC --base BASE.db --db LEGACY.db --results legacy.json
```

To run that same historical regression against the canonical package, copy
`test_loop.py` to another temporary directory and provide this temporary
`loop.py` import/CLI adapter (do not commit it), with the repository root on
`PYTHONPATH`:

```python
from rpg_world.environment import Loop, main
from rpg_world.state import backup, connect, digest, integrity, val, row, dump
if __name__ == '__main__':
    main()
```

Use a fresh output database for each run. The old test driver and worker are
still pending separate migration; the original loop is preserved intact for
historical evidence. This comparison qualifies the recovered standalone
and scheduler-mediated exploration migration against its local fixture, not every specialist engine,
historical revision or later campaign layer.

## Earlier scheduled-campaign loop revision — 2026-12-22

Reviewed all 29,922 bytes of the scheduled-campaign version, preserved at
`finished-migration/history/unified-scheduled-campaign/loop.py` (Git blob
`dd96281ed48264f24ff9dc71fa344e7a9af76128`; SHA-256
`5eb3a7abf3aa838b7f7e300acec6d0e80f4fb309b6be97904936afba49283d79`).

The complete source diff against the already verified recovered loop shows
only four lines added to the later CLI: reject direct loop commands if
`sched_config` exists. The nine helpers, 17 Loop methods, schema, imports and
every other top-level statement are identical. The coverage table above
therefore covers this entire earlier version as well. No additional game
logic required promotion. The canonical later scheduler-bypass protection is
intentional; the superseded ability to bypass the scheduler is not restored.

- Replayed the earlier version with the real recovered upstream sources,
  the same native base and unchanged 25-check exploration test driver.
  All 25 checks passed; all receipts, counts and pending objectives matched
  the canonical run, with identical logical and byte-level database hashes
  given above. Only elapsed time differed.
- On the saved scheduled-campaign checkpoint, canonical direct-loop verify
  correctly refused access (exit 2); canonical scheduler verify succeeded
  with 42 actions, tick 142, day 2, digest
  `4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`.
  Parent file SHA-256 unchanged before/after:
  `596d3dd22a61bfeac2b8a5305747f6455e5b8a616d49fd1c29c37af7fb4de74c`.
- Added routine CLI tests confirming the direct loop verifier works on a
  standalone checkpoint and refuses run, retry and verify on a scheduler
  checkpoint without changing it. All 12 routine tests passed, including
  with site-packages disabled.

For historical scheduled-milestone reproduction, overlay the matching
`migration/history/unified-scheduled-campaign/` and
`finished-migration/history/unified-scheduled-campaign/` directories
in a disposable workspace. Use the original matching peer worker, test
driver and upstream sources from the recovered scheduled archive. Do not
substitute the later loop version for the historical one when checking
historical provenance. Routine play uses the canonical runtime. The earlier
version's original bytes are preserved; broader upstream qualification
remains outstanding.

## Earliest exploration-investigation loop revision — 2026-12-22

Reviewed all 29,277 bytes of `unified-exploration-investigation-loop/loop.py`.
The unchanged original is
`finished-migration/history/unified-exploration-investigation-loop/loop.py`
(Git blob `48fc8899ba91f7ad31760c059f8f88dad2cc35f3`; SHA-256
`7493a48aee21bca9d407fbda4b057645fc7b6c7706bd80e5743aa286fd6302cf`).

The complete source/AST comparison against both verified successors found
no unique definitions, schema, imports or top-level statements. All nine
state helpers and 15 of the 17 Loop methods are AST-identical. The remaining
two evolved by small additive changes:

- `run`: added optional `defer=False`; when false, the original request
  encoding and immediate verification path remain unchanged. True persists
  an objective for independent scheduler selection without prematurely
  verifying it.
- `verify_objective`: added the optional already-persisted scheduler
  decision. Without it, the original Aevum scoring and selection is used;
  mismatched scheduler actor/objective decisions are refused.
- `main`: the later recovered version adds the scheduler CLI bypass guard
  documented above.

All earlier standalone behaviour is retained. The two additive scheduler
features and the bypass guard stay intact. No duplicate runtime
implementation was needed.

Local replay used the exact earliest loop (its SHA-256 matched the previous
recovered exploration archive copy), the byte-identical historical test
driver and worker, recovered native sources and unchanged Caerness base.
All 25 original checks passed. The complete receipts, test list, counts,
pending objectives, logical digest and final SQLite bytes matched the
canonical replay above (database SHA-256
`ef03f7ff2aaa9d37e8257dfbf838b3fbfbc1bca93dfbe183eb22feb1a3eb8291`).
Only elapsed time differed; the native base SHA-256 remained unchanged. This
is same-host replay, not independent-runner qualification.

Extended the receipt regression to confirm that historical requests
without a defer flag replay unchanged with implicit or explicit false;
a true deferred request is distinct, replays idempotently and rejects
conflicting reuse in either direction. All 12 routine tests passed.

Reproduce the earliest historical snapshot in a disposable directory with
this archived loop and its matching worker and test driver from the original
exploration archive. All three historical loop revisions are now archived;
use the canonical environment and scheduler for current gameplay.
