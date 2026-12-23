# Recovered regional-supply migration

Reviewed all 28,942 bytes of the recovered social-information archive's
`supply.py`, distinct from its earlier regional-supply campaign revision.
Original Git blob `3ccd81ba934c673008957717e3c85803a36d1c94`, SHA-256
`e8b28c6e86fc794bcf64305d927cdcba72b750036d88ae061178beb819cc4b19`.

The canonical `information.SupplyScheduler(RegionalSupplyOperations,
StoryScheduler)` preserves cooperative method order. No separate inventory,
clock, or authority was introduced.

## Complete definition coverage

All seven schema tables and the exact parent hash are preserved in
`economy.SUPPLY_SCHEMA` and `SUPPLY_PARENT`. The following covers all 29
methods and the original CLI:

| Original definition(s) | Canonical implementation |
| --- | --- |
| `__init__, supply_installed, supply_cfg, supply_event` | `economy.RegionalSupplyOperations`; native ecology, civilian, logistics and Questless tracker imports and state unchanged. |
| `install_supply` | Identical installation logic, renamed parent and schema constants; strict prior story checkpoint, ring-fenced reserve, no created cash or grain. |
| `raw_budget, market_filter, world_projection` | AST-identical: only delivered allocations augment budget; receiving reserve is excluded from local sale and no invented rival. |
| `route` | AST-identical `environment.RegionalNavigation.route`, bound into the supply operations class. |
| `subscribe, demand, procure` | AST-identical: delayed public offers, local demand, route/cost/source validation, actual stock dispatch and savepoint rollback. |
| `move_money` | Shared `economy.transfer_cash` with regional flag, same positivity/balance guard, native day, debit/credit, contract and metadata. |
| `collect_supply` | `economy.reconcile_supply_shipments`: same paid-arrival allocation, conservation checks, cancelled/lost refund, and breach quarantine. |
| `market_signal, no_local_seller, delivery_offer, food_delivery, aid_offer, aid_action` | All AST-identical: poverty vs scarcity, actual stock/seller, stationary paid delivery, emergency ration, native ledger, no instantaneous meal or wage. |
| `decide` | Same candidates and tie-breaking; shared `characters.CharacterOperations.score_action` calls the exact Aevum scorer. |
| `market_bid, tracker, tracker_payload, daily_needs` | AST-identical: observed funded bids, persisted Questless state, real missed meals vs unaffordable demand and no observation fabrication. |
| `advance, check, summary_supply` | AST-identical: collect after native clock advance, reserve/cargo/payment/awareness invariants and reports. |
| `step` | Same lifecycle, duplicate guard delegates to `runtime.Scheduler.action_exists` (same SQL); duplicate receipts never advance time or procurement. |
| `main` | Restored supply CLI via shared `rpg_world`/information command's `--layer supply`: install, run, step, view, verify; rejects direct supply operations on news-installed checkpoints. Default remains news. |

23 methods in the operations class are AST-identical; the unchanged route
is the 24th. Five others delegate to equivalent shared operations or renamed
constants. No duplicated engine code was introduced.

## Verification approach

Use real recovered engines and the saved exact story checkpoint, logical
digest `5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`
and file SHA-256
`e2336de0e14a40ec177fae3b825b839685842881b5b4bc056d835fd4650141b3`.
The native source archive identities are in the recovered source manifest;
not all exact upstream Git revisions/dependency locks are qualified.

Both historical and canonical supply layers are installed on separate
SQLite copies; each runs 260 actions with prefix `renewal`. Both use the
unchanged historical `test_supply.py` verifier, which also exercises
isolated dispatch failure, rollback/replay, fresh-process cargo continuation,
cancellation, and route closure. The canonical test uses only temporary
import/CLI adapters for historical peer filenames. No stand-in upstream
engines are used for the native replay.

Routine fixture tests exercise shipment outcomes (paid, cancelled, lost,
quarantined, still in transit), refusal of inconsistent settlement and
unfunded transfer, idempotent reconciliation, and CLI layer/guard behaviour.
The unit fixtures are not upstream execution qualification.

## Results — 2026-12-22, local CPython 3.12.16

- Both original and canonical runs passed all **51** original checks. All
  **260** action receipts matched exactly, including decisions, outcomes,
  native clock and story narration.
- Both reached native day 20, tick 967. Three shipments (contracts 11, 13,
  16) each delivered and allocated four grain units. Four new paid work
  contracts completed, four local paid deliveries settled, and 13 meals
  consumed exactly 13 units of grain. Integrated participant cash remained
  52 before and after; native background balances and all other summary
  fields matched, excluding the wall-clock audit-dependent digest.
- Full gameplay digests match:
  `9a915991b72a62656eccfae24c4ee9038b3d59c86265f99e0eba9480618ef4d5`.
  Raw logical digests differ (legacy
  `e3d6c525be192810542ae0f2ad156c488489c647afd6f230c08f151b40c881df`,
  canonical
  `76f5656b57ee51177d722ce82dae1b0ece8babd29a202f4dff9bf296f8cb4ddb`).
  The shared gameplay digest excludes only the defined native wall-clock
  audit timestamps; raw database byte equality is not claimed.
- All failure branches passed: post-dispatch injected exception and explicit
  rollback, deterministic replay, no early arrival, native fresh-process
  continuation, cancellation/refund, route closure, and unchanged canonical
  database after isolated probes. The parent file SHA-256 was unchanged.
- The canonical shared CLI verified the separately saved historical supply
  checkpoint at tick 967/digest
  `66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`,
  viewed actor 142 and replayed an existing step with no file modification.
  Default news verify still worked at tick 1298; supply-layer verify against
  that news checkpoint exited 2, and both saved database file hashes were
  unchanged.
- All **15** routine tests passed, also with site-packages disabled.

These are same-host, independent database copies, not independent
clean-runner or immutable upstream dependency qualification. Timing and
raw audit hashes are reported separately rather than treated as equal.

## Historical reproduction

Original source moved unchanged to `finished-migration/recovered/supply.py`.
Historical peer scripts still pending migration can be reconstructed by
overlaying `migration/recovered/` and `finished-migration/recovered/` in
a new disposable directory, using their original matching peer filenames.
For canonical regression, the unchanged historical test driver can be
executed in a separate directory with small import adapters for peer names:
`supply.py` imports `SupplyScheduler, main` from
`rpg_world.information`, `SUPPLY_PARENT as PARENT` from
`rpg_world.economy`, and calls
`main(['--layer', 'supply', *sys.argv[1:]])` as a script; other adapters
delegate to `rpg_world.environment`, `runtime`, `economy` and `story`
and import state helpers. Use `rpg_world.state.gameplay_digest` for the
historical work adapter. Do not commit those temporary adapters or world
databases. Current supply gameplay uses the canonical CLI in
[rpg_world/README.md](../../rpg_world/README.md).

## Earlier regional-supply revision — 2026-12-22

Reviewed the largest remaining migration file, the 28,712-byte
`migration/history/unified-regional-supply-campaign/supply.py` (Git blob
`b212cd67a5526f3ea68583b33c2de3fe7b46505a`, SHA-256
`88be95e511c7775a3f5a6be573964ea8e5fbf71fbab5647220d4d43bfcbd410f`).
The entire file matches the original archived regional-supply source byte
for byte. A whole-file diff against the already-reviewed recovered revision
shows only three added lines in the later CLI: rejecting non-install supply
commands against news-installed databases. All imports, constants (including
all seven schema tables and parent hash), all 29 methods, and every other
top-level AST node are identical. The coverage table above therefore also
covers this revision. Keep the safer later CLI guard, rather than undoing it
to reproduce the older CLI's potential bypass of the news scheduler.

Replayed the exact earlier supply source and its matching regional-supply
archive peers on a fresh copy of the same story checkpoint. The peer Git
blobs match the repository's earlier `history/unified-regional-supply-campaign/
scheduler.py` and `story.py`, and the identical recovered `loop.py`,
`work.py`, `worker.py` and `test_supply.py`. All 260 actions ran with
prefix `renewal` using the actual recovered native engines, not fixtures.
The previously verified canonical run above used the same parent and
unchanged test driver.

- Both reached day 20/tick 967. All 260 action receipts and 260 new persisted
  story packets agree after removing only the additive empty `news_cues`
  field on the canonical side. The earlier story peer did not emit this
  field; the later peer does, even before the news layer is installed. The
  scheduler also has a later news-exchange branch, not taken in the supply
  run.
- Earlier replay raw logical digest:
  `8616007988b7c161b9646c0714302ee4e85e185abd04c29719ec8449d6351327`.
  Its gameplay digest
  `39e9a1f17a77b3b26f1175183d0c2dc4b3237c67617efdd2ac1a2ec9a24765e7`
  matches the original saved historical supply checkpoint's gameplay digest.
  The unmodified canonical gameplay digest is
  `9a915991b72a62656eccfae24c4ee9038b3d59c86265f99e0eba9480618ef4d5`.
- The only remaining difference after removing the empty news fields on an
  **in-memory comparison copy** is the derived `provenance.world_hash` in
  work contracts C-0005 through C-0009. Their evidence chains and every
  other contract field match; the provenance algorithm takes a gameplay
  digest of the then-current state, including the newer receipt fields.
  After also substituting those five earlier hashes on the comparison copy,
  the complete gameplay digest equals
  `39e9a1f17a77b3b26f1175183d0c2dc4b3237c67617efdd2ac1a2ec9a24765e7`.
  No stored receipts, packets, evidence, or provenance were changed in
  either actual replay or saved historical database. This comparison
  intentionally does not assert identical raw historical and current hashes.
- All **51** original regression checks pass in the exact earlier replay
  and in the canonical run. The test names and order match. All remaining
  result/summary fields agree after the above normalization, excluding
  elapsed time and raw digest: three paid four-grain shipments, four
  completed work jobs, four paid local deliveries, 13 meals, and conserved
  52 integrated cash. Native restart, rollback, exact idempotence, reserve
  accounting, route closure and checkpoint barriers pass. Historical
  source/peer and base file checksums remain unchanged.
- All **15** routine tests passed. No active runtime changes were necessary
  for this earlier revision; its unique historical file is preserved
  unchanged at
  `finished-migration/history/unified-regional-supply-campaign/supply.py`.
  For historical reconstruction, use the exact peer revisions noted
  above (overlay the matching migration and finished-migration paths
  into a fresh disposable directory). This is same-host replay evidence,
  not qualification on independent clean runners or a claim that all
  upstream revisions and dependency locks are independently reproduced.


## Migration of the historical supply regression driver (2026-12-23)

At repository head `acfc3c079936f8d8bcebd5389753499c88c939c8`,
`migration/recovered/test_supply.py` (16,189 bytes) was the largest
remaining migration file and the only remaining file with that basename.
A full diff against the exact recovered regional-supply archive's
`test_supply.py` was empty. Original Git blob
`8f6a7d3f74a37acc105d606fb5ff07325c0922e2`, SHA-256
`d149ccfd444e18d1122d9738c20eea329a9aaba2e6c70facd720c19faaa30b38`.

The whole verifier is now active at `tests/native_supply.py`; its 39
static named check call sites (including parameterized shipment and
obsolete-entrypoint checks) have identical predicate and name ASTs.
They expand to **51 actual checks** on the historical campaign. All
original CLI parameters and JSON report fields remain. The imports now
use shared state helpers, `economy.SUPPLY_PARENT` and
`information.SupplyScheduler`. Fresh-process supply verification and
cargo resume invoke `python -m rpg_world --layer supply`; the obsolete
story/work/scheduler/exploration probes invoke their canonical module
entrypoints. Their original failure-code and digest predicates remain.
The wrapper refuses optimized Python execution, rejects aliased inputs
or report destinations, and runs on SQLite backups of both checkpoints.
Routine discovery only tests the wrapper's isolation and pre-existing
small synthetic fixtures; it does not require native campaign data.

Explicit native verification from the repository root:

```sh
python -m tests.native_supply --sources SRC --base STORY.db --db SUPPLY.db --results supply-results.json
```

For a fresh replay instead of a saved continuation, create a new
destination first:

```sh
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db install --base STORY.db
python -m rpg_world --layer supply --sources SRC --db SUPPLY.db run --count 260 --prefix renewal
python -m tests.native_supply --sources SRC --base STORY.db --db SUPPLY.db --results supply-results.json
```

### Coverage and execution evidence

Compared the original test driver (using the exact matching legacy
regional-supply peers) and the canonical port against copies of the
same original saved supply continuation. Also ran a new canonical
260-action supply continuation from the exact prior story checkpoint.
Python 3.12.16; same previously recovered native source tree and
checkpoint inputs, no fixture substitution in any of the native runs.

| Run | Historical checks |
| --- | ---: |
| Exact legacy driver, saved continuation | 51/51 |
| Canonical driver, saved continuation | 51/51 |
| Canonical driver, fresh 260-action continuation | 51/51 |
| Routine suite (separate, `python -S -m unittest discover -s tests -q`) | 33/33 |

All 51 names and their order are identical in the three real reports.
The original vs canonical saved-continuation reports match **every**
field except elapsed time, including the raw logical checkpoint digest
`66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`.
The shared story parent digest is
`5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`.

The fresh continuation has raw digest
`e53e5de490158acc0209668576d28d96240db19f5655334e52d1e1e641dd34bf`
and gameplay digest
`9a915991b72a62656eccfae24c4ee9038b3d59c86265f99e0eba9480618ef4d5`.
Compared all 260 receipts and 260 new story packets; every difference
is the previously documented additive empty `news_cues` field. The
five contract payload differences (C-0005 through C-0009) are solely
their derived `provenance.world_hash` fields. Normalizing these exact
fields only on an in-memory comparison copy produces the full original
gameplay digest
`39e9a1f17a77b3b26f1175183d0c2dc4b3237c67617efdd2ac1a2ec9a24765e7`.
The complete JSON reports also agree with these differences, raw
digest and elapsed time accounted for. Both have three paid regional
shipments, four completed work jobs, four paid local deliveries, 13
meals, and 52 integrated cash conserved. Tests also exercise all
historical receipts, native listings/awareness, shipment allocation,
wages, physical grain, daily need classification, story packets,
idempotence and checkpoint integrity, fresh-process restore, obsolete
entrypoint barriers, injected dispatch failure, rollback/retry,
in-transit restart, cancellation and actual route closure.

Input hashes were checked before and after all runs: the original
source and six legacy peers and both saved input checkpoints are
unchanged. No historical assertion or report field was removed.
The original file is retained byte-for-byte at
`finished-migration/recovered/test_supply.py`. This migrates the test
driver; no production runtime changes were necessary. This remains
same-host native replay evidence, not independent clean-runner or
upstream qualification.
