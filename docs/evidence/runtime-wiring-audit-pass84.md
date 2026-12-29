# Pass 84 — canonical duplication and scheduler-wiring audit

## Scope and result

All 12 canonical Python files were inspected, with shared operations extracted in place. The 32 candidate drivers and historical sources were retained. This is a structural/behavioral regression pass, not pinned-native qualification or authorization to activate formerly diagnostic policy.

| Metric | Pass 83 | Pass 84 |
|---|---:|---:|
| Canonical Python files | 12 | 12 |
| Canonical Python lines (including comments and blanks) | 4,958 | 4,911 |
| Scheduler CLI command implementations (scheduler, work, story, supply/news) | 4 | 1 |
| Unused direct worker forwarding functions removed | 0 | 11 |
| Routine regression tests | 272 | 280 |

The shared CLI keeps the historical entrypoints, command arguments, layer-specific installation/verification/summary methods, layer guards, per-action transaction boundaries, and explicit meal probe. Connections are closed deterministically. The scheduler-layer help order and incidental namespace imports may differ. No scheduler action types, checkpoint schema, authoritative world calendar, or native dependency locks were added or changed.

## Duplicate mechanisms consolidated

| Operation | Shared implementation |
|---|---|
| Scheduler CLI parsing, install/copy, verify/view, individual step and multi-step execution | `runtime.scheduler_cli`, with ordered layer definitions shared by `_later_layer_command` |
| Awake need drift and scheduler-specific sleeping/skipped actor intervals | `characters.advance_actor_minds` |
| Read-only verified Maxim memory restoration | `characters.read_actor_memory` (meal/family and work preferences plus general memory bias) |
| Actor-owned outcome observation and checkpoint persistence | `characters.record_actor_outcome` (action completion, report accuracy, reply appraisal, mediation and explicit outcome learning) |
| Recipient-perspective social response, local presence gate and undeliverable cancellation | `characters.local_contact_responses`; story and news retain their separate receipt tables and cancellation messages |
| Explore/run and retry trace stage/result writers | `environment.exploration_trace` |
| Work/meal planning observation envelopes | `runtime.perceived_state` |
| Native majority vote projections and challenge execution in legacy and configurable worker modes | `upstream.majority_tally`, `upstream.mediation_challenge` |

The registered clock, existing observation timestamp/first-link policies, actor identifiers, original stage ordering, exact JSON serialization, memory checksum, native contact cancellation reasons and nested patch restoration remain explicit.

Removed 11 unreferenced public forwarding functions from `upstream.py`: `questless_harvest_benchmark`, `goblets_population_benchmark`, `meditrader_harvest_benchmark`, `life_season_benchmark`, `evoforge_scarcity_benchmark`, `one_sim_plan_benchmark`, `worldseed_harvest_benchmark`, `world_history_harvest_benchmark`, `maxim_reversal_benchmark`, `aevum_decision_benchmark`, and `espionage_pending_benchmark`. No remaining call/import was found in repository Python sources; the worker mode and bounded benchmark driver are retained. Direct external imports of those convenience names must change to `run_worker(root, "<same mode name>", {})`, or supply the original request dictionary for `espionage_pending_benchmark`. Benchmark functions with distinct request defaults or result aggregation were retained. Earlier archive passes preserve the removed wrappers. This is an intentional small API cleanup, not deletion of the benchmark capability.

## Static wiring inventory

The companion `runtime-wiring-audit-pass84.json` lists every top-level canonical function definition, line location, conservative category, internal reference and detected candidate/test references. Counts exclude class methods, although methods and aliases participate in graph traversal. Static paths over-approximate dynamic dispatch and do not prove native execution; dynamic import/code-string/external usage can be missed. A worker dispatcher reference does not establish that a particular mode is used in autonomous play. Category counts are mutually exclusive (action path first, then other runtime path, worker path, candidate path, test path, and no detected path).

| Classification | Top-level functions |
|---|---:|
| Potential scheduler-action reference path | 48 |
| Other runtime entrypoint reference path | 18 |
| Worker-dispatcher reference path | 8 |
| Historical candidate reference path | 166 |
| Test-reference path only | 0 |
| No detected reference path | 30 |
| Total | 270 |

The majority of extracted candidate helpers are not shown as reachable from the existing scheduler's step entrypoints. Their presence in canonical files should not be reported as an active autonomous subsystem. The audit found no basis to retire the 30 remaining unreferenced functions: some compose unique future gameplay behavior (investigation progress, competitive procurement, mediation feedback, verified correction, reservations) and some encapsulate nontrivial benchmark policies. The compatibility `economy.__getattr__` is intentionally dynamic.

### Prioritize subsequent wiring review

1. Continue with contract and reservation lifecycle: compare existing work/supply settlement with external contract proposal, reservation, terminal reconciliation and competitive allocation, preserving a single native ledger and avoiding a second board with authoritative stock.
2. Connect local evidence-led exploration/search and anonymous investigations through candidate selection and explicit mission receipts; never publish identity-specific conclusions on the basis of anonymous testimony.
3. Gate native health, material aging/crafting, discovery, ritual and mediation actions on the same world clock and observed native outcomes, not independent diagnostic schedules.
4. Recover exact sources and checkpoints; run native replay, independent rollback and whole-chain checks before scheduling new behavior or retiring originals.

## Verification boundary

Eight new routine tests cover shared CLI routing and early later-layer rejection, transactional run rollback and continued step, parent protection, explicit DC, nested story/news handlers and cancellation, scoped restoration, shared mind projection and trace receipts, actor-specific read-only memory/learning and native worker request shapes using doubles. All 280 routine tests passed. No live campaign, native provider or historical checkpoint was executed. No historical original was altered. GitHub was not updated by this archive pass.
