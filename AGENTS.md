# Development policy

Adapted from [CommonGround](https://github.com/n-a-m-e/commonground/blob/main/AGENTS.md) and [Apple SDK conformance](https://github.com/n-a-m-e/apple-sdk-conformance/blob/main/README.md).

## Primary architectural goals

- Use APSW as the canonical Python SQLite interface for authoritative runtime persistence. Prefer its native Session and Changeset APIs for reversible per-tick history; qualify upstream adapters before changing their connection interfaces.
- Store authoritative state in normalized relational SQLite tables with explicit primary keys, foreign keys and typed columns. Minimize JSON: do not use JSON blobs for mutable structured state when relational storage is practical. JSON is permitted at external protocol/configuration boundaries or for unavoidable upstream payloads, with documented rationale.
- Identical initial state, pinned engine versions, seeds and ordered actions must produce identical authoritative state and outcomes. Control randomness, ordering and simulation time; keep wall-clock metadata outside gameplay state.
- Preserve every committed simulation tick and support exact logical rollback, forward restoration and branching without losing existing timelines. Record actions and state hashes; use APSW changesets and checkpoints where qualified. Explicitly capture state not covered by changesets, including schema, sequence counters, unsupported tables and external engine state. Never silently omit state.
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
