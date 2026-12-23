# Recovered work-contract migration — 2026-12-23

The largest remaining migration file was `migration/recovered/work.py`
(23,775 bytes, Git blob `04f48234a996f5543edbba49d34c37d4b53f9cbf`,
SHA-256 `fa90ec5e586efb1bbd1deff6ddbfc4ed1e26b9427ec3807b19b684cbd9c17a7a`).
It matches the exact recovered social-information archive source. The
two earlier historical work revisions remain separate migration candidates.

## Complete source coverage

All six work tables are exactly identical in `rpg_world.economy.SCHEMA`.
The standalone `gameplay_digest` function is AST-identical in
`rpg_world.state.gameplay_digest`. All 24 original methods and the CLI
have been reviewed:

| Original methods | Canonical implementation |
| --- | --- |
| `__init__` | AST-identical native Caerness craft and Questless contract, validation, and escrow imports. |
| `cfg, cash, qty, stock, event` | AST-identical configuration, authoritative native balances/material movements and durable event receipt. |
| `transfer` | Delegates to `economy.transfer_cash` with the original non-regional policy: positive amount, sufficient native balance, equal debit/credit, unchanged enterprise update-day, and identical transfer metadata and native day. |
| `install_work` | AST-identical exact-parent guard, escrow and worksite setup, reclassification of eight existing grain units, native recipe/facility/worker assignment, no new money or food. |
| `market_filter` | AST-identical exclusion of reserved worksite and escrow enterprises. |
| `board, save` | AST-identical contract/enum/provenance restoration, next ID, durable cooldowns and SQL upsert. |
| `projection, sync_ledger` | AST-identical transient Questless projection of native accounts, personal wage and reserved output separation, fractional residue preservation, conserved journal transfers and native SQL balance checks. |
| `raw_available, raw_budget, eligible` | AST-identical input capacity, affordability, food, location, activity, and existing-job eligibility constraints. |
| `refresh` | Identical posting conditions, local standing procurement policy, funded reward, deadline, deduplication and evidence; expiry/refund and delayed completed-output reclamation extracted into `economy.reconcile_work_lifecycle` with original SQL, order and checks. |
| `work_plan` | `characters.CharacterOperations.planning_person` performs the same needs/person projection; identical native PopSim shift plan and forecast validation. The real craft duration is not replaced by the planning proxy. |
| `decide` | Same priority for completed accepted jobs, open-funded job eligibility, actual learned work preference and tie-break. Shared character memory loader preserves checksum, file-backed model restoration without decay, and Aevum scorer. |
| `job_action` | Same dispatch and location guard, with original start and delivery bodies extracted into `economy.start_work_job` and `economy.fulfil_work_job`: accept, reserve/consume two real inputs, create/process native order, wait for true native completion, fulfil only for the correct actor, transfer actual output and escrowed reward, retain native evidence, update job, advance clock and learn. |
| `advance, check, summary` | AST-identical shared native midnight lifecycle, board and escrow validation, production/site ownership, job-status consistency, reservation and raw-budget checks, deadline checks and complete persisted summary. |
| `step` | Identical duplicate-before-refresh rule through shared `Scheduler.action_exists`; the base step retains action request/receipt identity and single clock. |
| `main` | Canonical `python -m rpg_world.economy` supports exact-parent install, run, step with optional actor, verify; strengthened later-layer barrier and repaired direct module execution, as below. |

Eighteen methods are directly AST-identical; six retain equivalent
behavior using shared helpers. No native craft, economy, contract,
character, or simulation policy was replaced. The original standing
procurement policy is not Questless scarcity generation, and Questless
seven-day analytics are still not connected. No fabricated history is
substituted for actual native stock observations.

### Direct CLI defect and correction

Before migration, the public module command could install an exact
work checkpoint, but the first `step work:0` failed with exit 1 and
`NameError: name 'reconcile_work_lifecycle' is not defined`. Its
`__main__` invocation preceded the extracted helper definitions.
The failed transaction left the initialized database unchanged (42
prior receipts and raw logical digest
`64f784e6ecaab5e5a2735109f7fb45572cd06d5b5a1aa51ef2f60bf00ea2acbb`).

Moved the module invocation to the end of the file so the extracted
functions are available before any CLI dispatch. The work CLI now
also uses the shared later-layer guard **before** instantiating native
engines, identifies the most advanced installed story, supply or news
entrypoint rather than pointing to archived `story.py`, and accepts
optional argv for direct verification. No gameplay policy was changed.
Added the documented work commands to the runtime README.

## Native verification

CPython 3.12.16, actual recovered native source trees. Verified all
active runtime/test blobs and the recovered source against the
repository before changes. Exact original peer blobs: recovered
`scheduler.py` `984c36c98a05a328fbac83502ec4bc37fd6f86b2`,
`loop.py` `aee2b9fee0e5be9ff6cb800362fe58f33c20771c`, and
`worker.py` `da69a9cc808200db482b8f2b906f270aa4616e4f`.
The unchanged recovered `test_work.py` blob is
`4c5bbe0dad4ed67e952e9747597eaac100f4e99c`.

Both the exact recovered work implementation and the corrected
canonical CLI installed and replayed 84 new autonomous actions on
independent disposable copies of the same original scheduler parent.
Its raw logical digest is
`4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`.
The canonical run specifically invoked `python -m rpg_world.economy`
for install, an explicit `step work:0 --actor 645`, all 84
run-prefix actions (including a duplicate work:0), and verify.
The unchanged native regression driver used temporary import/CLI
adapters solely to preserve its historical file-name imports.

- Both replays passed **37/37** original checks, with identical check
  names/order and all **84/84** committed new receipt payloads.
  All **126/126** persisted action rows (including the original 42
  prior decisions, receipts and action metadata) match the recovered
  replay, canonical replay and historical saved work checkpoint
  exactly. Every report and summary field agrees except elapsed time
  and raw logical digest.
- Both finish on day 6, tick 305. Four work starts and four deliveries
  fulfilled all four contracts, using eight existing input units and
  producing eight output units; sixteen coins paid as wages;
  zero remaining raw inputs and zero escrow. Both NPCs independently
  selected paid work. Six native purchase chains and 13 completed
  meals conserve integrated cash and consume only the actual meal
  food; reserved stock was never purchased. Learned preferences
  re-entered native decision-making.
- All duplicate/restart, rejected early/wrong-actor settlement,
  accepted and unaccepted expiry/refund, completed-output reclamation,
  rollback after injected craft-start and delivery/wage failures,
  deterministic replay, native integrity and hard process interruption
  checks passed. Previous scheduled and exploration receipts are
  unchanged.
- Full gameplay digest of recovered replay, canonical replay and
  historical saved work checkpoint:
  `e6b1d6a19713e9c39602370f76e04c746f83368bb4deb8cd1a5b5023068ee837`.
  The raw logical replay digests are respectively
  `1cebdc1f09c5485a8b677006111e6eb4f80b9a8f441ae6b787e4ea99406d2484`
  and
  `711f51b97e8691ed0f99e9dd4f2fc8f3f197501caae8e1875e0a9998ddfea6df`.
  Raw audit timestamps are retained; only the historical
  gameplay-digest normalization is used for comparison. Byte equality
  of separate replay databases is not claimed.
- Ran the corrected real module's verify and explicit duplicate
  step on a disposable copy of the saved original work checkpoint.
  Both restore the exact saved raw digest
  `d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47`
  without mutation. An altered but valid scheduler parent was rejected
  at the exact-parent check; the input and disposable destination
  remained identical with no work tables installed.
- All three operations (run, step, verify) refused each of the
  saved real story/supply/news checkpoints with exit 2, the correct
  canonical command and unchanged complete logical state, even with
  unavailable native sources. Every original source and input
  checkpoint file SHA-256 was unchanged.

Added two dependency-free tests in `tests/test_work.py` for actual
SQL transfer conservation, fractional residue, metadata, invalid
amounts and rollback, and later-layer CLI guards including the public
module command. **28/28** routine tests pass with site packages disabled.

## Historical reconstruction

Preserve the original work source unchanged at
`finished-migration/recovered/work.py`. For historical replay, overlay
the recovered work, scheduler, loop, worker, and unchanged test_work
files in a disposable directory. For canonical verification, use
temporary `work.py` importing `WorkScheduler, gameplay_digest, main`
from `rpg_world.economy`; the scheduler and loop adapters import
`rpg_world.runtime.Scheduler, main` and
`rpg_world.environment.Loop, main` with `rpg_world.state` helpers.
Use the known exact scheduler parent, install, then run with count
84 and prefix work; run the original driver with the same parent,
generated database, actual sources and result path. Do not commit
native upstream sources, temporary adapters or campaign databases.

This is same-host native equivalence evidence, not independent
clean-runner or exact upstream lock qualification.

## Story-feedback work revision — 2026-12-23

The largest remaining migration file was the 23,713-byte
`migration/history/unified-story-feedback-campaign/work.py`, Git blob
`89d708b67cbc6b5375dadeafbf4cfd37905add66`, SHA-256
`db4789f7daaa00802e3db6c49e552b39429d0fe2353efa9b2ae4d3e63b83c9e7`.
It matches the original story-feedback campaign archive exactly.

### Whole-file comparison

Compared the full file against the already archived recovered work
revision. Only two changes occur in the later file: addition of
`raw_budget(c)` returning eight, and replacement of the literal
`raw_available(c) + 2 * count(work_jobs) == 8` in `check` with the
parameterized conservation check (absolute tolerance 1e-8).
The earlier file has 23 methods; 22 are AST-identical to the recovered
revision. All six schema tables, imports, digest helper (including
interaction and interaction-action audit fields), constants and CLI
are identical. The only changed method is `check`.

The complete coverage table above therefore covers all 23 methods.
Sixteen are directly AST-identical to the canonical methods; the six
shared-delegate methods and the parameterized `check` have been
reviewed. `economy.WorkScheduler.raw_budget` returns eight, as in
the original work/story campaign. `economy.RegionalSupplyOperations`
extends it only by the quantities of actual allocated supply orders;
in-transit, lost, cancelled or quarantined cargo is not counted.
The tolerance accommodates later native fractional roundoff, not
unaccounted discrete input. All other parts of `check` are identical
to the historical file. The newer supply extension, shared state,
corrected direct module entrypoint and stronger later-layer guard
from the recovered migration are deliberately preserved.

### Fresh native verification

CPython 3.12.16 with actual recovered native source trees. Verified
the exact Git blobs of the active modules and tests, and the original
story-feedback work, scheduler (`a9bd00c29a547bd3460049deef8ab9145a9d91f4`),
recovered loop (`aee2b9fee0e5be9ff6cb800362fe58f33c20771c`) and
worker (`da69a9cc808200db482b8f2b906f270aa4616e4f`) peers. Replayed
the exact historical work implementation and the canonical module
(`python -m rpg_world.economy`) on separate disposable copies of the
same original scheduler parent identified above. The unchanged original
work driver (`4c5bbe0dad4ed67e952e9747597eaac100f4e99c`) exercised
both runs using the documented temporary adapters for the canonical
driver imports.

- **37/37** historical checks passed in both runs with identical
  names, order and **84/84** new action receipts. All **126/126**
  persisted scheduler action rows, including decisions, original
  prior receipts and new receipts, match both replays and the
  original saved work checkpoint exactly. Every report field
  except elapsed time agrees, including complete raw logical digest.
  Both reach day 6, tick 305; four actual paid contracts and four
  deliveries process eight input and eight output units; pay 16 coins
  in wages; leave zero escrow and raw input; 13 completed meals and
  six purchase chains conserve integrated cash. Both NPCs independently
  chose work and learned preferences re-enter decision-making.
  The idempotency, expiry, early/wrong actor fulfillment refusal,
  injected start and delivery failure rollback, restart and real
  process-crash checks all passed.
- The shared gameplay digest of both replays and the separately
  saved original work checkpoint is
  `e6b1d6a19713e9c39602370f76e04c746f83368bb4deb8cd1a5b5023068ee837`.
  Both concurrent local runs also have identical raw logical digest
  `9c1d63e5bb57c144a125c2a93fe2a96ea337bdf0c45d2226a2a49b1fb9577ae4`
  and identical physical database SHA-256
  `75323980bafc123079f23079948803a32fcc628a19e1821c501e88944473b3c6`.
  This raw equality is not a guarantee for future runs with distinct
  native wall-clock audit timestamps.
- The [original story-feedback migration replay](story-migration.md#original-story-feedback-revision--2026-12-23)
  already used this exact work peer to replay 100 story actions and
  all 66 historical checks in both implementations. Its additive
  empty news metadata difference is documented there. As a fresh
  compatibility check, ran the unchanged story driver
  (`668323758e358ffe7faea442697c963bedac26a9`) using the current
  canonical story scheduler on a disposable copy of the saved
  story-feedback checkpoint. All **66/66** checks passed, validating
  the 226 persisted scheduler receipts (including 100 story actions)
  and fresh native social, evidence, pattern, learning, rollback,
  cancellation and restart probes. The saved and copied logical
  digests remain identical
  `5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`.
  This is saved-state re-verification and isolated native testing,
  not another complete 100-action replay.
- Tested the changed raw-budget invariant directly using the current
  canonical WorkScheduler, StoryScheduler and SupplyScheduler with
  disposable copies of actual native saved checkpoints. Work and
  story both have budget 8, four jobs and zero raw remainder. The
  tested regional checkpoint (raw logical digest
  `6e7178ee8ad948cbbc0465565d1a3bec8faaaf7fa5e46909f29f71eaa3060d1b`)
  has budget 16, six jobs and four raw units remaining. All three
  pass the normal check. On each copy injected one additional
  raw unit via the native stock operation in a test transaction.
  Each failed specifically at the raw-budget conservation assertion;
  rollback restored the exact original logical digest, and the
  unmodified invariant check passed again. All input script and saved
  database file SHA-256 hashes were unchanged.

Added a dependency-free regression for the earlier eight-unit invariant,
the later real allocated-supply SQL budget, exclusion of unallocated
cargo states, and rejection without mutation of missing or extra input;
unrelated native board/calendar validation is doubled only for this
fixture. **29/29** routine tests pass with site packages disabled.
No production runtime change was required.

Archived the exact original blob at
`finished-migration/history/unified-story-feedback-campaign/work.py`.
For reconstruction, overlay the matching story-feedback history work,
scheduler and story files and the recovered loop, worker, and historical
test drivers as appropriate into disposable directories. The canonical
work CLI and adapter commands are described above. Same-host evidence;
independent clean-runner and exact upstream dependency lock qualification
remain outstanding.

## Original work-contract revision — 2026-12-23

The largest remaining migration blob was the 23,383-byte
`migration/history/unified-work-contract-campaign/work.py`, Git blob
`f783768e0438659c0de4dcaabc20b3f8a7835401`, SHA-256
`db420732dffd642693a7c9ada6f21b59e956676b0d8ffde61102af33a485709d`.
It matches the original work-contract campaign archive exactly.

### Full comparison

Reviewed the full original file against both later archived work
revisions and the active canonical modules. All 23 scheduler methods
are identical to the story-feedback work revision; all six schema
tables, constants, imports and other definitions are identical, with
the two following differences in the later story-feedback revision:

- `gameplay_digest` also normalizes the native trailing audit
  timestamps in `interactions` and `interaction_actions`; the
  original normalized the four earlier native audit tables
  (`enterprise_accounts`, `events`, `world_state`,
  `process_execution_log`). The shared `state.gameplay_digest`
  retains every original normalization and the two later ones.
  This affects replay/provenance digest derivation only; native
  persisted SQL and actual simulation state are not modified.
- The later work CLI rejects a story-installed checkpoint; the
  original work-only CLI lacked that safety barrier. The canonical
  CLI intentionally retains the stronger recent story/supply/news
  guard and corrected module initialization, rather than restoring
  the unsafe earlier continuation path.

The next recovered revision adds only the parameterized eight-unit
raw input budget and tolerance described in the previous section.
Thus the complete coverage table above covers all 23 methods, with
16 directly AST-identical to canonical, six using equivalent shared
delegates, and the one parameterized conservation check already
verified on native work, story and supply checkpoints. All earlier
native posting, expiry, craft, funding, plan and learning behavior,
the exact-parent installation, and legitimate work-only CLI commands
are preserved. No new work or story gameplay policy is introduced.

### Native replay and digest comparison

CPython 3.12.16, using actual recovered native sources, original
matching peer scripts verified byte-for-byte against the repository:
work-contract `scheduler.py`
(`6050f8a450cb169ccfbd204f5c83123e20f123ce`), recovered `loop.py`
(`aee2b9fee0e5be9ff6cb800362fe58f33c20771c`), `worker.py`
(`da69a9cc808200db482b8f2b906f270aa4616e4f`) and original
`test_work.py` (`4c5bbe0dad4ed67e952e9747597eaac100f4e99c`).
Verified active runtime/test blobs before execution.

The [scheduler migration evidence](scheduler-migration.md#all-remaining-scheduler-revisions--2026-12-23)
previously included a complete native 84-action replay of this exact
historical peer. Freshly replayed it again with the current corrected
canonical module, using two independent disposable copies of the
original saved scheduler checkpoint (logical digest
`4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`).
Invoked the actual canonical `python -m rpg_world.economy` install,
run and verify commands; the unchanged historical driver used only
the documented temporary import/CLI adapters.

- All **37/37** original checks passed with identical names/order
  in both runs. All **84/84** new receipts and all **126/126**
  persisted action rows (including prior scheduler action decisions
  and receipts) matched exactly across the two replays and the
  separately saved historical work checkpoint. The work reports
  and summary fields match except elapsed time and raw audit-dependent
  digest. Day 6, tick 305; four actual completed paid contracts,
  eight input units consumed and eight output units produced,
  16 coins in wages, zero escrow and raw remainder, six native
  purchase chains and 13 completed meals. Both actors chose
  work and their learned preferences influence subsequent decisions;
  integrated native cash is conserved. All expiry, duplicate,
  early/wrong-actor redemption, rollback, restart and actual abrupt
  process termination regression checks passed.
- Explicitly computed both the earlier four-table digest and the
  current six-table digest on both new databases, the original
  saved work checkpoint, and the original scheduler parent.
  For each database the two digest functions agree exactly:
  the parent gameplay digest is
  `452737c6d2e69e56f140f9dfe4a51e8eff0c8af3f797036ddfa1c5b1bb7ab844`;
  both new work replays and the saved work checkpoint are
  `e6b1d6a19713e9c39602370f76e04c746f83368bb4deb8cd1a5b5023068ee837`.
  The two interaction tables have no rows in the early work campaign,
  so the added normalization changes no early provenance hash or
  replay behavior. Raw logical digests of the historical and canonical
  replays are respectively
  `65f1744b29f7cc489768c9eb62fea05889e6c2be09583ca73ebef7d48bdbb8de`
  and
  `73e37bbd0f916fa9291914c72c26bb0702e00b3b72ce8f2a5795b72102679eca`.
  Raw file equality is not claimed; native wall-clock audit timestamps
  are retained in the database.
- On a disposable copy of the actual saved story checkpoint, separately
  changed one real `created_at` value in each of the two later
  interaction tables inside a test transaction. Each edit changed
  the raw digest and the original narrower digest, but not the current
  gameplay digest. Each rollback restored all three exact prior
  digests. The original story checkpoint remained raw logical digest
  `5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`.
  All original input script and historical checkpoint file hashes
  were unchanged.

Added a dependency-free regression testing all six historical
audit-normalized tables and an unrelated gameplay table: native
terminal audit timestamps alone are normalized, non-audit payloads
that look like timestamps and authoritative game ticks still affect
the gameplay digest, unrelated table timestamps still affect it, and
the digest operation itself never mutates SQL. **30/30** routine tests
pass with site packages disabled. Prior raw-budget and later-layer
CLI regression fixtures cover the other revision differences.
No production runtime change was required.

Archived the original blob unchanged under
`finished-migration/history/unified-work-contract-campaign/work.py`.
Use matching work-contract history work/scheduler and recovered
loop/worker and test driver for historical reconstruction; the
canonical commands and replay adapters are given above. All three
work.py source revisions have now been individually reviewed and
archived. Same-host native replay evidence, not independent clean-runner
or exact upstream dependency lock qualification.

## Migration of the historical work regression driver (2026-12-23)

At repository head `b066ddec8e9ace352e66c7778caf2d611086a9e8`,
`migration/recovered/test_work.py` (12,301 bytes) was the largest
remaining migration file and the only remaining historical file with
that basename. The full-file diff against the original recovered
work-contract archive's driver was empty. Original Git blob
`4c5bbe0dad4ed67e952e9747597eaac100f4e99c`, SHA-256
`a2baecffd831e9cc762a9382275364accce0c133248f0f5f0bd7a7df76a2df95`.

The complete driver is active at `tests/native_work.py`, complementing
the small routine fixtures in `tests/test_work.py`. All 33 static
check sites are preserved (32 name/predicate ASTs exactly identical;
the remaining restart check changes only the executable argument
list from the standalone script to the canonical CLI). All three
explicit assert ASTs are unchanged. The static sites expand to 37
named checks on the historical native campaign, with the same names
and ordering. The verifier uses the shared state helpers and
`rpg_world.economy.WorkScheduler`; fresh verification, restart and
obsolete scheduler/exploration probes invoke the canonical module
entrypoints. The intentional abrupt uncommitted subprocess exit
imports the current scheduler directly and preserves exit 77 and
the exact pre-transaction digest check.

The four original CLI parameters, all ten historical report fields,
original JSON key order and summary line are preserved, including
`final_digest`, `seconds` and `results` (not the later verifiers'
`canonical_digest`, `elapsed_seconds` and `actions`). The existing
shared `tests/native_replay.py` wrapper adds explicit formatting
options for the work report without adding or removing any report
fields; default formatting and status output for news, story and
supply are unchanged. It prevents aliasing of input/output files,
requires assertions and runs on disposable checkpoint backups.
Routine wrapper tests now cover all four entrypoints, original
report formatting and summary lines, input/output alias and missing
file protections, without loading real campaign data in routine CI.

From the repository root:

```sh
python -m tests.native_work --sources SRC --base SCHED.db --db WORK.db --results work-results.json
```

To generate a new 84-action continuation first, use a new destination:

```sh
python -m rpg_world.economy --sources SRC --db WORK.db install --base SCHED.db
python -m rpg_world.economy --sources SRC --db WORK.db run --count 84 --prefix work
python -m tests.native_work --sources SRC --base SCHED.db --db WORK.db --results work-results.json
```

### Native verification of the port

CPython 3.12.16 with actual recovered upstream trees. Verified the
active runtime/test blobs and the exact legacy driver and four peers
against the repository tree. The legacy original work/scheduler
history peers and recovered loop/worker match the work-contract
archive Git blobs noted above. Used the exact saved scheduler parent
and work continuation in the original driver and the canonical port,
and ran a fresh canonical 84-action continuation from that same parent.

| Run | Checks passed |
| --- | ---: |
| Original driver, saved work continuation | 37/37 |
| Canonical driver, same saved continuation | 37/37 |
| Canonical driver, fresh 84-action continuation | 37/37 |
| Routine tests (`python -S -m unittest discover -s tests -q`) | 39/39 |

The original and canonical saved-state reports agree in every field
apart from elapsed seconds (including raw logical digest
`d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47`).
The shared exact scheduler parent digest is
`4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`.

The fresh replay raw digest is
`e8d5b41cd17166ece0f59d09a34e523d4fbe67e3d4aa3b5f542f8d55718738aa`.
All 126 persisted scheduler rows (decisions, receipt payloads and
metadata), four contract payloads, four jobs, 13 work events, one
work configuration and two worksite records match the saved
historical continuation exactly. The full gameplay digest in both is
`e6b1d6a19713e9c39602370f76e04c746f83368bb4deb8cd1a5b5023068ee837`
with no receipt-field normalization. All three reports match except
elapsed time and the raw audit-dependent digest (including summary
digest). Both complete day 6, tick 305, four actual paid contracts,
eight input units consumed, eight output produced, 16 coins in wages,
zero escrow/raw remainder, six purchase chains and 13 completed meals
with integrated cash and physical grain conserved.

The preserved checks cover prior scheduler/exploration receipts,
contract settlement, native craft and worker assignments, escrow,
payment/meal causality, reserved stock, conservation, native learned
preferences, stock exhaustion, shared time and integrity, exact retry,
work-only checkpoint barriers, injected funding/production rollback,
wrong/early fulfillment rejection, unfinished order restart,
delivery/wage rollback and deterministic replay, both accepted and
unaccepted expiry/refund, real output reclamation, and abrupt process
termination before commit. The original driver and peer/source file
hashes and both saved checkpoint file hashes remain unchanged.

The original driver is archived byte-for-byte at
`finished-migration/recovered/test_work.py`. No temporary canonical
import adapters are now required, and no gameplay runtime changes
were necessary. This is same-host native evidence, not independent
clean-runner reproducibility or exact upstream lock qualification.
