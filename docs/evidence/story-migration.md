# Recovered story scheduler migration

Reviewed all 28,553 bytes of `migration/recovered/story.py` (the recovered
social-information revision, not the two earlier story revisions).
Git blob `f7606cf1d1a42c323d7014e0360c45b46f7241d0`, SHA-256
`c68fb640ced8ad183f6156ee9ec8eb621a04768b3d6a9fc9f656a27b825d1ae1`.
The file matches the original social-information archive byte for byte.

## Complete coverage

The exact parent checksum and all seven story schema tables are identical
in `rpg_world.story`. The scheduler inherits from the canonical work
scheduler, so the native clock, authoritative state and transactions
remain shared. The top-level `attitude`, `Person` and `Town` definitions
(including all methods) are AST-identical in `rpg_world.characters`.
All 21 story scheduler methods were compared:

| Original definitions | Canonical implementation |
| --- | --- |
| `__init__` | Same native Caerness, One Sim and Talktown imports and print-syntax-only conversion; upstream directory discovery uses equivalent `upstream.source`. |
| `story_installed, install_story, recognizer` | AST-identical; exact parent barrier, schema installation, index verification and commit. |
| `world_projection, patterns, refresh_patterns` | AST-identical; native directional attitudes, kinship and actual live local commodity competition, all five recognition predicates, stable pattern identities and transitions. |
| `mood` | AST-identical; native clock, One Sim neutral defaults, live moodlet decay and PAD fold. |
| `learning_bias` | Shared `characters.CharacterOperations.memory_bias` loads verified Maxim memory without offline decay and applies the same 100-scale mean prediction calculation. |
| `candidates` | AST-identical; active colocated familiar favorable targets, no duplicate/pending invitation. |
| `decide` | Shared `score_action` delegates to the same Aevum native scorer; scores, learned social preference, mood and tie-breaking unchanged. |
| `social_action, advance` | AST-identical; real delayed native invitation, correct recipient relationship direction only for tagged interactions, cancellation on lost co-location, no imaginary physical meeting. |
| `collect_replies` | Shared `information.EvidenceOperations.record_reply` (via `environment.Loop.create_claim`) preserves exact native direct-action evidence, access grants and beliefs. Shared memory load, observation and save helpers preserve event signature, outcome, valence, clock, delay, last-observed timestamp and validated memory hash; `first_link=False` preserves the specific observed link. Mood appraisals and acceptance-only social reward remain unchanged. |
| `visible_cues, scene, packet` | AST-identical; participant-access and accepted-belief gated observations, qualified asymmetric-attitude cues, at most two newly delivered cues, later news cue support and native narration without global/private knowledge leakage. |
| `step` | Same duplicate barrier, parent scheduler transition, pattern/cue update and checks; shared `runtime.Scheduler.action_exists` and `complete_action` execute the identical SQL. |
| `check, verify_full, summary_story` | AST-identical; native participant/evidence and packet/clock invariants, recomputed active index and original summaries. |
| `main` | Canonical equivalent `python -m rpg_world.story` supports all five commands. Updated the later-layer barrier to reject supply/news before loading engines, and direct the caller to the corresponding canonical command rather than an archived script. No simulation logic changed. |

16 of 21 scheduler methods are AST-identical; the other five were reviewed
against their shared delegates as above. No engine implementations were
duplicated or replaced.

## Native replay — 2026-12-23

Local CPython 3.12.16, using actual recovered upstream source trees. The
exact work checkpoint has logical digest
`d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47`
and file SHA-256
`a69983b9d727810033a0f9f0a917b50e99a1c74d9e1171f4d8d77528285c14df`.
The source archive identities are in the recovered manifest; exact
upstream revision/lock reproducibility is not independently qualified.

Installed the exact recovered story scheduler and the canonical story
scheduler on separate copies of that parent. Ran 100 actions with
prefix `story` through each CLI, then the unchanged historical
`test_story.py` (Git blob `668323758e358ffe7faea442697c963bedac26a9`)
on both copies. For the historical run, all original matching peer
source blobs were verified; for the canonical run, temporary import/CLI
adapters delegated to active modules only. No fixture substitutes were
used for native replay.

Results:

- Both passed **66/66** original checks, with identical test names and
  ordering. All **100/100** action receipts matched exactly, including the
  newer empty news-cue field; all report fields matched except elapsed
  time and raw audit-dependent digest.
- Both reached native **day 10, tick 495**, carried forward all 126 prior
  scheduler receipts and exploration receipts and preserved the paid-work
  ledger, depleted raw supply and participant cash/food accounts.
- Both recognized 155 native patterns (131 asymmetric attitudes and 24
  mutual animosities), recorded one update, and produced exactly 100
  narration packets and five distinct delivered verified cues. Native
  invitations: four accepted, one rejected, one pending.
- Direct reply evidence and participation boundaries, recipient-direction
  consequences, mood appraisal and decay, persisted Maxim learning and
  its effect on subsequent Aevum choices all passed. All five native
  recognition predicates were exercised, including isolated sibling,
  commercial rivalry and many-adverse-relationship fixtures.
- Duplicate no-ops, read-only scene projection, fresh-process continuation,
  rollback and replay, crash before commit, pattern resolution/reopening,
  pending invitation cancellation without fictitious refusal, evidence
  isolation and SQLite checks all passed. No historical input source or
  base checkpoint hash changed.
- Full gameplay digest (both runs):
  `ddb42fc4391240c761dd031d32c29554453144ccc718ae5a53256ab7b344d8c3`.
  Raw logical digests differ: original
  `a3dd3859bd91e4b1569364e81b32ca842d7ffbc4d48b9623996ea95c232fc570`,
  canonical
  `0f9aae4c819ea74ed96e329dfc063ed857e8ce5b5a34bb8e8c10c9277e6bd6a6`.
  The existing shared gameplay digest excludes only defined native
  wall-clock audit timestamps; raw database byte equality is not claimed.
- Added three dependency-free routine tests for cue access/acceptance/
  timing boundaries, stable pattern identity and transitions, and the
  hardened later-layer CLI guard. All **18** current tests pass with
  site packages disabled. These fixtures supplement, not replace, the
  native regression checks.

After updating the CLI guard, the canonical module independently verified
the saved historical story checkpoint (logical digest
`5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`)
and the newly replayed canonical checkpoint, viewed actor 142 and
replayed `story:0` with its exact existing receipt. Both later-layer
saved checkpoints refused story verify with exit 2 even without native
sources, routing to supply/news respectively. All four database file
SHA-256 hashes were unchanged.

The original native Maxim API emits a deprecation warning for
`NAc.load(apply_decay=...)` in the legacy run. The existing equivalent
canonical call is retained for exact historical memory semantics. Future
upstream API compatibility and independent clean-runner qualification
remain separate from this same-host migration evidence.

## Historical reconstruction

The original is preserved unchanged at
`finished-migration/recovered/story.py`. Reconstruct its matching
`loop.py`, `scheduler.py`, `work.py`, `worker.py` and
`test_story.py` by overlaying the recovered and finished-recovered
directories in a fresh disposable directory. For canonical regression,
use the unchanged driver with temporary peer adapters: `story.py`
imports `StoryScheduler, attitude, PARENT, main` from
`rpg_world.story`; `loop.py` imports state helpers and
`rpg_world.environment.main`; `work.py` imports
`rpg_world.state.gameplay_digest` and `rpg_world.economy.main`;
`scheduler.py` imports `rpg_world.runtime.main`. Each CLI adapter
invokes its imported main only when run as a script. Keep the repository
on the import path. Use fresh checkpoint copies and do not commit the
adapters, native engines or databases.

## Regional-supply story revision — 2026-12-23

Reviewed the largest remaining migration file, the 28,139-byte
`migration/history/unified-regional-supply-campaign/story.py`:
Git blob `d1754e1a503ab772a441ddc4be4f4181df6633c5`, SHA-256
`fa0a09abba746203bc2d43237e02ae91e2bc434d35b8b43cab5a53bb2a863788`.
The repository file matches the original regional-supply archive exactly.

The whole-file diff against the already-reviewed recovered story source
above changes only `StoryScheduler.packet`. All imports, constants,
seven schema tables, three character projection definitions, 20 of 21
scheduler methods and the CLI are identical. The later packet retains
the local invitation, ration, meal, paid delivery and work narration
and adds optional news cue delivery within the same two-cue budget,
plus a news-exchange summary and the additive `news_cues` field.
The canonical scheduler preserves all of these behaviors, including
the earlier story-only packet when no news layer is active (except for
the newer empty field). Keep the newer field and later-layer CLI guard.

### Native comparison

Replayed the exact regional-supply story file and matching peers on a
fresh copy of the work checkpoint identified above, using the recovered
native sources. Peer Git blobs match the regional-supply history
`scheduler.py` and the recovered `loop.py`, `work.py`, `worker.py`.
The original unchanged `test_story.py` driver was taken from the
recovered story-test archive, Git blob
`668323758e358ffe7faea442697c963bedac26a9`. Compared against the
previous canonical replay from the same checkpoint and test driver.

- All **66** historical checks passed in both runs, with identical names
  and ordering. All **100** action receipts and 100 persisted story
  packets agree after removing only the additive empty `news_cues`
  field in the canonical new receipts/packets. Both reach day 10, tick
  495 with 155 recognized patterns, one update, four accepted invitations,
  one rejected and one pending, and five distinct delivered cues.
- The earlier raw logical digest is
  `750420ae9328b3779d759f620d5c74989bef30d008b758a5c07b079bbea85b2b`.
  Its gameplay digest
  `5ea4bec53e2e9b3bbfb99a312b1643cb1ba03e06949e4aa082d2d8a983856ff0`
  matches the independently saved original story checkpoint's gameplay
  digest. The unmodified canonical gameplay digest is
  `ddb42fc4391240c761dd031d32c29554453144ccc718ae5a53256ab7b344d8c3`.
  After removing those 200 empty fields from the new rows on an
  **in-memory comparison copy only**, its full gameplay digest matches
  the earlier digest exactly. All other report fields, excluding raw
  digest and elapsed time, match. Native audit timestamps are excluded
  by the existing gameplay digest; raw byte equality is not asserted.
  All actual replay and parent databases retain their original receipts.
- All failure, privacy, mood/learning, life-cycle, native crash/restore
  and conservation checks passed. The base file and all historical
  input script checksums were unchanged.
- The earlier supply replay in [regional-supply migration evidence](regional-supply-migration.md#earlier-regional-supply-revision--2026-12-22)
  already used this exact story peer. Its 260 historical and canonical
  receipts matched after the additive empty news field was removed,
  and its 51 regression checks passed in both implementations. The
  distinct derived work provenance hashes in that supply replay are
  explicitly documented there.
- Added a routine packet regression fixture in `tests/test_story.py`:
  three story reminders must be delivered once across successive
  packets, story cues take priority over news in the shared two-cue
  limit, and ration/local purchase/meal/funded wage narration must
  distinguish delivery from consumption. It uses the canonical packet
  logic and real canonical news-cue selection with a stand-in narrator,
  not a replacement for native tests. **19/19** routine tests passed.

No runtime change was needed for this revision. Preserved original bytes
at `finished-migration/history/unified-regional-supply-campaign/story.py`.
For reconstruction, use matching peer revisions as above (overlay the
recovered/finished and regional-supply history directories in a disposable
directory with the named actual matching peers). This is local same-host
replay evidence, not independent clean-runner qualification; future native
Maxim API compatibility and exact upstream dependency locks remain separate.
