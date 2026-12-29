# Pass 86 — information, perception and investigation audit

Continue the 32-candidate consolidation into the existing 12 canonical Python files.
Do not schedule anonymous investigation or mission projection automatically, create a
second world clock, identify an unknown witness, or treat a belief as objective truth.

| Repeated operation | Shared implementation |
|---|---|
| Native add-evidence then recipient observation | `information.record_claim_evidence`, used by active map/news and historical testimony |
| Age-gated work report selection and validation | `NewsScheduler.fresh_reports` |
| Accepted belief lookup | `information.accepts_claim` |
| Standalone investigation versus routine needs | `information.objective_actions`, `objective_decision` |
| Actual room sight and visible objects | `environment.visible_path_objects`, `rooms_containing` |
| Return, stop and ask-local search replanning | `information.search_replan` |
| Authored location leads and local observations | `information.publish_location_lead`, `environment.note_local_actor` |
| Anonymous witness follow-up inference | `information.anonymous_report_inference` |
| Anonymous mission assignment and progression | Shared `upstream.py` worker branch |

The standalone exploration decision preserves the original investigation/rest/meal/family
first-option tie ordering. Historical objective replay retains family/meal/rest first.
The active scheduler still applies its own broader eligible candidate policy and lexical
tie rules: once it has saved a decision, retry no longer scores the four standalone actions
only to discard them. The scheduler-selected investigation is checked for actor and identity
match. A fresh native observation is still needed to resolve the map.

Per-room object perception now shares the same sight splitter and room geometry traversal
with historical object discovery. Active integer room ordering and the specialist's string
room keys, sorted object lists, per-room provenance and legacy flattened result shape
remain unchanged. The unused one-line `Loop.rooms_at` convenience method was removed
after converting its only repository caller. External use can be replaced by
`rooms_containing(enumerate(layout['rooms']), *xy)`.

News transmission revalidates all persisted sender report fields before publication,
not merely claim/evidence IDs; altered text, confidence, reliability, origin, contract,
or hop is rejected. The original accepted native recipient response proof, age policy,
parent evidence and reliability calculation remain mandatory. Received-map reconstruction
and objective creation check ownership of the originating map and consistent room/site
provenance. Missing accepted belief fails closed. Map resolution requires the investigator
to be present, the claim still accepted, and a persisted verification visit at the
current shared tick. Anonymous physical observation checks real presence of both
participants and does not overwrite named-location memory.

The informant-search candidate now invokes the shared ranker instead of its own
return/stop/ask scoring, preserving the historical separate local urgency envelope,
first-input tie policy, return destination and fresh clock context. The earlier redundant
first score of the ask-local option (always overwritten by calibrated urgency) is omitted.
The deception candidate uses shared authored location reports and local perception; no
remote target location is retrieved for planning. Witness inference shares one rule
implementation; identity verification alone never yields responsibility.

Both isolated anonymous Aeon worker modes now use the same native recruitment and
assignment calls. The pending mode remains seed 7, seven days, snapshot-only output and
no result at the supplied tick. Progress mode retains explicit seed, duration, snapshot
and RNG output/restore, and terminal results. Historical future probes deep-copy their
input for independent comparison and do not advance the real database. The optional
canonical espionage checkpoint uses the common checksummed JSON reader and rejects
invalid or reversing clocks. Legacy mission and RNG persistence formats remain
separate; the optional checkpoint is not automatically scheduled.

## Structural counts

- Canonical Python modules: 12, unchanged.
- Canonical source lines: 4,997 -> 4,984 (13 fewer).
- Candidate Python source lines: 6,584 -> 6,581 (3 fewer).
- Top-level canonical functions: 281 -> 283 (two shared helpers added; no top-level
  function removed, one redundant class convenience method removed).
- Three candidate scripts modified: informant search, deception journey, cross refresh.
  All 32 remain reviewed and retained as verification drivers.
- Companion JSON is a direct-name AST reference census, not transitive scheduler reachability
  or proof of actual native execution. Previous evidence stays intact.

## Verification boundary

11 new tests exercise genuine versus altered news provenance and rolled-back publication,
native add/observe keyword preservation, both historical objective tie policies, report
ownership and acceptance, remote/stale/rejected map verification and rollback, shared
per-room sight, local-only search ranking with urgency, anonymous inference and remote
observation rejection, both anonymous mission worker modes in a fresh synthetic subprocess,
recorded scheduler decision reuse without rescoring, and optional mission checkpoint
clock/checksum/rollback behavior.

All 302 routine tests passed. Native pinned upstream sources and original qualifying
checkpoints remain unavailable to this pass. No live campaign, exact native mission
replay or full native news replay occurred. All historical original Python files remain
byte-identical. GitHub was not modified.

Next audit: compare health, activity learning and social action resolution; preserve
one native health/relationship authority, and distinguish historical calibration from
autonomous eligibility.
