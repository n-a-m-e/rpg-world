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
