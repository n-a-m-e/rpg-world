# Recovered social-information/news migration — 2026-12-23

The largest remaining migration file was the 21,226-byte
`migration/recovered/news.py`, Git blob
`c6fd5d98c046bdafd14dd979752b4e5389fa0ceb`, SHA-256
`050a8fece4807dad5b2109d580ed8ae2765d1395e9bb81c2cd3ee1e6feba5824`.
The recursive repository tree contained 200 migration blobs and exactly
one file with basename `news.py` (also none already under
finished-migration). A full-file diff against the original recovered
social-information archive copy is empty. Thus there are no divergent
historical same-name revisions to reconcile.

## Complete coverage

The exact parent, information kind and all five news tables are identical
in `rpg_world.information.PARENT, KIND, SCHEMA`. The canonical
`NewsScheduler(SupplyScheduler)` retains the cooperative inheritance
of the original supply, story, work, scheduler and exploration layers,
and one authoritative native Caerness clock/database. All 19 original
methods and CLI were compared:

| Original definitions | Canonical implementation |
| --- | --- |
| `__init__` | Same pinned-source-tree import of the Playing God information and perception APIs; shared `upstream.source` performs the equivalent glob discovery. |
| `installed_news, install_news` | AST-identical schema and exact-parent barrier, idempotent installation, originating evidence and complete verification. |
| `origins` | AST-identical completed production/delivery/wage receipt joins, actual matching worker/payment/day, stable work claim ID, native firsthand evidence and origin-only grants. Historical occurrence time is retained without backdating actual acquisition. |
| `known` | AST-identical native actor-specific evidence grant, accepted belief, acquisition-day and original provenance joins. |
| `news_candidates` | AST-identical current active co-location, previous accepted local social contact, sender's favorable familiar relationship, shareable recent report, pending-request barrier, 144-tick cooldown and two-request cap. |
| `exchange_bias` | Shared `characters.CharacterOperations.memory_bias` restores the same checksum-verified Maxim memory with decay disabled, the same signature, scale 40, mean link prediction and five-place rounding. |
| `decide` | Shared `score_action` delegates to the same native Aevum scorer. Same eligible work bonus from recent actually known third-party reports, contact candidate scores, need thresholds, learned bias and tie-break. No job creation or imaginary income. |
| `news_action, advance` | AST-identical native delayed conversation request and actual response; receiver's relationship direction applies only to tagged exchange; moved or inactive contact cancellation, no imaginary physical meeting, single shared clock and native reply collection. |
| `candidate_report, transmit` | AST-identical own accepted/current access, origin-event age, stable-ID deduplication, sender relationship, real accepted recipient proof, immediate source/parent evidence and hop, native Playing God testimony reliability using recipient-to-sender trust/familiarity, Caerness belief observation. Nonpositive reliability produces no new grant. |
| `collect_news` | AST-identical ordered collection, both disclosures planned before either is delivered, native reply proof, accepted-only social reward/learning, no testimony or learning on cancellation. |
| `scene, pending_news_cues` | AST-identical actor-visible relayed report and immediate source attribution, historical not guaranteed employment, one-time cue delivery. Shared story packet keeps two-cue combined limit, story-first delivery and native narration. |
| `step` | Equivalent shared `action_exists` duplicate barrier and identical before/after origin processing, inherited step and invariant validation. |
| `check` | AST-identical origin/parent/source/hop/timing/attenuation, actual accepted interactions, fulfilled work anchors, recipient/proposer correspondence and delivered cue constraints. |
| `snapshot, summary_news` | AST-identical read-only projection of actual native grants/beliefs and original Playing God diffusion snapshot; persisted contact, native report and delivered cue summary. |
| `main` | Canonical `python -m rpg_world --layer news` (or default news) retains install, run, explicit actor step, view and verify. The shared CLI also selects supply and refuses bypassing a news checkpoint via the supply layer. |

Fifteen methods are directly AST-identical and four are equivalent
shared delegates as described. The earlier recovered integration remains
selective: native Playing God testimony attenuation and diffusion
snapshot are called, not a standalone Playing God world or employment
simulation. No religion/faith, divine action, invented employment,
or broader NPC scheduler roster is introduced by this migration.

## Fresh native replay

Local CPython 3.12.16, actual recovered native source trees from the
original archive manifest (Playing God archive SHA-256
`62179c6356ca54d7baccf3869e040b3344401cb28587a53759c0d0a8a7420a52`).
Matched every active runtime/test source to the repository tree, and
all actual historical peer blobs:

- `supply.py`: `3ccd81ba934c673008957717e3c85803a36d1c94`
- `story.py`: `f7606cf1d1a42c323d7014e0360c45b46f7241d0`
- `work.py`: `04f48234a996f5543edbba49d34c37d4b53f9cbf`
- `scheduler.py`: `984c36c98a05a328fbac83502ec4bc37fd6f86b2`
- `loop.py`: `aee2b9fee0e5be9ff6cb800362fe58f33c20771c`
- `worker.py`: `da69a9cc808200db482b8f2b906f270aa4616e4f`
- Unchanged `test_news.py`: `65411a5236d0fa0fd94636adebb6672c6a745968`

The exact original regional-supply parent (day 20, tick 967) has raw
logical digest
`66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`
and file SHA-256
`e6db1d8f1f19e3edb5ce331fcea8d4be8ca939e2e7bb5c45ae00664c50e0a559`.
Ran the original and current canonical news implementations on two
separate fresh copies, installing and running 140 actions with prefix
`diffusion`. Used the real public canonical module command for
install/run/verify; temporary import/CLI adapters only for the
unchanged historical regression driver.

- Both passed **44/44** original checks, identical names/order and
  **140/140** new action receipts. All **626/626** complete persisted
  action rows (including prior decisions and receipts),
  **500/500** story packets, and all 12 news origins, 21 access rows,
  eight contacts and two cue deliveries match both new runs and the
  original saved verified news checkpoint *exactly*. All report and
  summary fields except raw digest and elapsed time match.
- Both finish day 25, tick 1227. Eight invitations: seven accepted
  and one pending. Twelve actual paid-work origins and nine native
  testimonial edges, including two actual two-hop chains. Two
  report cues reach scheduled characters. Real upstream diffusion
  reach and reliability calculations, immediate parent evidence,
  recipient-to-sender trust, age from occurrence, native belief/access
  isolation and deduplication remain correct. Historical facts do not
  grant global knowledge or guarantee any current job. Revoking
  actual access hides the report and prevents relaying.
- Seven accepted exchanges reinforce native Maxim learning; observed
  report-derived work bonus contributes to one actual eligible work
  decision. Four additional paid jobs, eight completed meals, two
  rations and five market actions continue the physical economy
  on the same clock. The bonus is evidence of decision influence,
  not proof of a different counterfactual decision without it.
  No fictitious jobs, wages or food were created.
- All failure and recovery cases in the unchanged driver passed:
  repeated stable IDs are no-ops, loss of native access hides report,
  injected post-contact-creation failure rolls back receipt/contact/
  belief/clock, pending conversation restores in a fresh process,
  undeliverable separated contact cancels with no testimony or
  learning, and all counterfactual/verification branches leave the
  final logical state intact. All 486 previous actions and 360
  previous packets and the other historical rows remain exact.
- Full gameplay digest of the original, canonical and saved news
  checkpoint:
  `051f09b56bf8fa3b74199ea470dfb939dabbbfc49f3ec60d1248d3c48c7a5443`.
  Raw logical digests of the original and canonical replays:
  `854abaf41570fdab1fd8bcd9f8293cfc7feac28c81772524ae578ae35041c2b4`
  and
  `722bf61159a1b359579693b3d3144674b403eb10bc2636f46724c341dd871d3f`.
  Raw wall-clock audit timestamps are preserved in SQL; the shared
  gameplay digest normalizes the defined native audit fields. Raw
  byte equivalence between independent runs is not asserted.
- On a disposable copy of the saved original news checkpoint,
  tested default news mode of the actual public module: verify,
  view actor 142, and exact duplicate step with explicit original
  actor. All four supply-layer bypass commands (run, step, view,
  verify) refused with exit 2 and the correct layer directive even
  without native source availability. Raw logical state remained
  exactly
  `3e56031548470b8ee87c82b1e7f67ffd11c8de85651c5bb273682ba333c40020`.
  An altered but otherwise valid regional parent was rejected before
  installing news tables, with the input and disposable output
  unchanged. All original source files and parent/saved campaign file
  SHA-256 hashes were unchanged.

Added two dependency-free regression fixtures in
`tests/test_news.py`: actual access and candidate SQL for
current grant/accepted belief/occurrence-age, directed relationship,
co-location, pending request, cooldown and contact cap; forged,
wrong-actor, rejected, different-contact and pending reply proof
refusal, nonpositive reliability and seen-ID deduplication.
Positive native relay and actual reliability calculation are checked
by the real engine replay, not by these isolated SQL fixtures.
**32/32** routine tests pass with site packages disabled.
No production runtime changes were needed.

## Historical reconstruction

The original is preserved byte-for-byte at
`finished-migration/recovered/news.py`. Overlay the matching
recovered peer scripts and original test driver from migration
and finished-migration into a disposable directory. The canonical
temporary `news.py` imports `NewsScheduler, PARENT, main` from
`rpg_world.information`; `loop.py` imports shared state helpers and
`rpg_world.environment.Loop, main`. Both adapters call their imported
main only as standalone scripts. With the exact original regional
parent, install and run count 140 prefix diffusion, then invoke the
unchanged historical driver with actual sources, parent, generated
database and results destination. Do not commit native source trees,
temporary adapters or campaign databases.

The historical Maxim API emits a deprecation warning for
`NAc.load(apply_decay=...)`; retained to preserve historical semantics.
The evidence is local same-host native replay, not independent
clean-runner qualification or proof that all upstream revisions and
dependency locks are independently reproducible.

## Migration of the historical news regression driver (2026-12-23)

At repository head `7c784cfee10eeb17aa31389dbf9ceb37b069aef7`,
`migration/recovered/test_news.py` (13,081 bytes) was the largest
remaining migration file and the only remaining historical file with
that basename. Whole-file diff against the exact recovered
social-information archive's original `test_news.py` was empty.
Original Git blob `65411a5236d0fa0fd94636adebb6672c6a745968`, SHA-256
`7e104b1a4659a6eacb20d7db1b00e60a44afe767edf8228e025f23811c00df38`.

The entire driver is now active at `tests/native_news.py`, alongside
the small routine boundary checks in `tests/test_news.py`.
The 33 static check-call ASTs are identical (names and predicates),
expanding to 44 actual named checks on the historical continuation.
All three explicit assert ASTs are unchanged as well. The original
four CLI parameters and eleven JSON report fields remain. Shared state
helpers and `rpg_world.information.NewsScheduler, PARENT` replace
legacy imports; pending-contact resumption and fresh-process verify
invoke the canonical `python -m rpg_world --layer news` command.
The shared `tests/native_replay.py` wrapper requires assertions and
copies both checkpoints before running any checks, guards distinct
existing inputs and report path aliases, and only emits the historical
report after successful verification. The routine wrapper suite now
also checks the news entrypoint's isolation, missing/aliased inputs
and report protections with small artificial fixtures; it does not
substitute fixtures for the native checks.

From the repository root:

```sh
python -m tests.native_news --sources SRC --base SUPPLY.db --db NEWS.db --results news-results.json
```

To generate a fresh 140-action continuation, use a new destination:

```sh
python -m rpg_world --layer news --sources SRC --db NEWS.db install --base SUPPLY.db
python -m rpg_world --layer news --sources SRC --db NEWS.db run --count 140 --prefix diffusion
python -m tests.native_news --sources SRC --base SUPPLY.db --db NEWS.db --results news-results.json
```

All historical tests remain: exact parent and twelve prior-table
preservation, contiguous Caerness clock, native production and wage
origins, installation-time knowledge, accepted recipient conversation
proof, actual multi-hop lineage, Playing God attenuation, cycle and
duplicate prevention, native access/beliefs, read-only diffusion,
occurrence-age, narration, privacy, Maxim learning and later Aevum
choice, report influence on eligible funded work, real meals and wages,
idempotence and SQLite integrity. The isolation branches test duplicate
transmission, revoked access and rollback, origin-only installation
grants, injected native contact failure and retry, fresh-process pending
contact continuation, cancellation without testimony or learning, and
fresh verification of the unchanged checkpoint.

### Native verification of the port

Verified the active source/test blobs and matching historical script
blobs against the repository tree before execution. CPython 3.12.16,
actual recovered native source trees, exact prior regional supply parent
and saved verified news checkpoint (not the earlier failed experiment).
The original driver uses all seven exact legacy peers documented
above; it runs against a disposable copy of the saved continuation.
The new driver was separately run against that same saved continuation
and a newly generated 140-action canonical continuation.

| Verification | Checks passed |
| --- | ---: |
| Original native driver, saved continuation | 44/44 |
| Canonical native driver, saved continuation | 44/44 |
| Canonical native driver, fresh 140-action continuation | 44/44 |
| Routine tests (`python -S -m unittest discover -s tests -q`) | 38/38 |

The three reports have exactly the same 44 names and order. The legacy
and new saved-continuation reports agree in every field except elapsed
time, including raw digest
`3e56031548470b8ee87c82b1e7f67ffd11c8de85651c5bb273682ba333c40020`.
The exact parent digest is
`66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`.

In the fresh canonical run, all 626 complete persisted scheduler action
rows, 500 story packet rows, 12 origin rows, 21 access rows, eight
contact rows and two cue delivery rows agree exactly with the saved
historical continuation. The gameplay digest of both is
`051f09b56bf8fa3b74199ea470dfb939dabbbfc49f3ec60d1248d3c48c7a5443`,
with no receipt-field normalization needed. The fresh raw digest is
`2b9c1339e63aae86395443b6c14dad3ce56ed4369ecc3f224ff881235a885448`.
The complete native reports match except elapsed time and the raw
audit-dependent digest (including the summary digest). Both complete
day 25, tick 1227, seven accepted news exchanges and one pending, nine
relayed access grants, four additional paid jobs, eight actual meals,
two rations and one eligible work decision influenced by a report.
No fixture substitution or campaign-state mutation was used in the
comparison. The raw database byte hashes of both saved input
checkpoints and all historical test/peer source files were checked
before and after the runs and were unchanged.

The original driver is retained byte-for-byte at
`finished-migration/recovered/test_news.py`. The canonical verifier no
longer requires the temporary adapters described in earlier historical
evidence. No gameplay runtime changes were necessary. This is same-host
native replay evidence, not independent clean-runner reproducibility or
qualification of upstream revisions and dependency locks.
