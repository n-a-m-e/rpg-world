# Development policy

Adapted from [CommonGround](https://github.com/n-a-m-e/commonground/blob/main/AGENTS.md) and [Apple SDK conformance](https://github.com/n-a-m-e/apple-sdk-conformance/blob/main/README.md).

## Highest architectural priority: representation-independent simulation

**This is the governing architecture requirement.** All other goals below
support it. An individual is a population of one. Simulation detail is a
storage and execution optimisation, never a distinct set of game rules.

- Every permanent character identity (human, animal, monster, background
  resident, or externally controlled character) uses the same autonomous
  decision, instruction, scheduling, action, consequence, and lifecycle
  mechanisms. Species, knowledge, capabilities and circumstances can
  affect behaviour; group size, display detail and player focus cannot.
- A population instruction is the same instruction applied to its addressed
  identities, not a separate group decision or a bypass of autonomy.
  Preserve per-identity request eligibility, priority, timing and receipts.
- Maintain one authoritative world, clock, resource ledger and stable
  identity ordering. Random streams and decision deadlines must be
  independent of materialisation, population partition and processing order.
  Caerness is authoritative; extend or reuse upstream mechanisms rather
  than developing another simulation engine or separate group rules.
- Compression must be lossless, including subjective knowledge, memory,
  relationships, possessions, activities in progress and life events.
  Split before any divergent effect; merge only equivalent execution state.
  Changes in observation or representation must not advance time or change
  the objective or subjective outcomes.
- Default to the existing native singleton execution for any work whose
  compressed equivalence is not established. Do not introduce permanent
  singleton-only behaviour, new group-only behaviour, approximate outcomes,
  or duplicate execution ownership in the name of performance.
- Each affected domain must be tested against the ordered native singleton
  reference, with identical logical opening state, seed and inputs, but
  different partitions, extraction orders and detail changes. Compare
  verified effects, full identity-level state, event times and all resource
  and lifecycle consequences. Separate representation metadata from logical
  state and separately require exact historical restoration within each run.
  Include failure, interruption, contention, death and rollback/replay.
- Routine tests are necessary but not sufficient. Qualify the invariants
  together in a continuous autonomous campaign on pinned upstream engines
  using the production scheduler before claiming representation independence.
  Do not claim population coverage from identity reservation alone.
- Prioritise closing representation differences and enabling proven
  lossless batching ahead of new simulation engines, features or performance
  optimisations. New work must preserve this contract and include its
  applicable differential regression evidence.

The [universal population execution architecture](docs/universal-population-execution.md)
is the canonical implementation and acceptance roadmap.

## Supporting architectural goals

- Use DoltLite as the canonical authoritative SQLite engine through the standard Python sqlite3 interface. Bootstrap DoltLite before importing sqlite3 in a fresh runtime process; qualify upstream adapters and prohibit mixed SQLite engines.
- Store authoritative state in normalized relational SQLite tables with explicit primary keys, foreign keys and typed columns. Minimize JSON: do not use JSON blobs for mutable structured state when relational storage is practical. JSON is permitted at external protocol/configuration boundaries or for unavoidable upstream payloads, with documented rationale.
- Identical initial state, pinned engine versions, seeds and ordered actions must produce identical authoritative state and outcomes. Control randomness, ordering and simulation time; keep wall-clock metadata outside gameplay state.
- Preserve every committed simulation tick using DoltLite commits and branches, supporting exact logical rollback and forward restoration without losing timelines. Record actions and deterministic state hashes independently of commit metadata. Explicitly capture external engine state and verify all authoritative tables are versioned.
- Verify forward and reverse restoration, independent deterministic replay, crash consistency and storage efficiency with representative workloads. Do not claim complete rollback until these checks pass.
- Keep Caerness authoritative and specialist engines on shared state. Prefer minimal adapters and current schema only; no legacy save compatibility requirement.

- Prefer maintained upstream implementations, immutable revisions, reviewed dependency locks and minimal Python adapters. No vendoring, forks or submodules by default. Record provenance before executing candidates. This is a personal-use integration project: missing licence metadata is not an execution gate for publicly accessible upstream repositories. Fetch pinned upstream sources into disposable runners; never commit upstream source or publish upstream-containing distributions. Keep licence metadata informational; review permissions separately before any redistribution. No Docker, paid infrastructure or self-hosted runners by default.
- One canonical build/test definition; CI and ChatGPT use the same Python entry points. Nix may provide pinned development tooling but must not be required for gameplay. No non-Python application runtime. Prefer declarative configuration and pinned upstream actions; minimal command glue only when necessary, with rationale. Never regenerate reviewed locks in normal CI.
- Caerness owns objective state, IDs, time and transactions. Specialist state must be persisted in the same database with explicit ownership. Subjective knowledge is not objective truth. No independent authoritative simulation clocks or inventories.
- Use small auditable increments, preserve upstream tests and keep superseded evidence in version history, add positive and negative fixtures, record earliest failing stage. Never weaken tests or count skipped checks as passes. Separate routine CI from independent reproducibility checks. Compare full deterministic distribution payloads and replay results on independent clean runners; record environment and hashes. No qualification without evidence.
- Use read-only CI credentials, no secrets in fixtures or artifacts, no real campaign data in routine CI. Protect validation policy from candidate changes. No automatic publication or campaign mutation from test workflows. Serialize campaign writes and validate checkpoint integrity.
- Keep current requirements and qualification instructions in this repository; use small logically scoped commits. Do not claim integration success from scaffold tests. Record failures and exact upstream revisions. Preserve superseded records in version history.

## Repository layout

The goal is the smallest maintainable repository that delivers the fullest possible simulation. Keep active runtime in `rpg_world/`, declarative inputs and locks in `configuration/`, active verification in `tests/`, documentation in `docs/`, and thin CI orchestration in `.github/workflows/`. Keep superseded implementations and migration records out of the active checkout. Distinguish current qualification from prior results. Introduce new modules only when needed.
