# Universal native actor architecture

## Governing policy

Caerness is the authoritative world and actor engine. rpg-world is an integration and conversational layer, not a second simulation engine. Port existing functionality with minimum rewriting. No Caerness fork or upstream source patches during the initial migration. Do not monkey-patch or duplicate native behaviour to evade this rule. Defer proven blockers and continue independent patch-free work. Consider minimal patches only after all practical patch-free work is exhausted.

## Invariants

- No designated player. All actors can receive instructions through the same mechanism and retain autonomy. Perspective selection is interface-only.
- Individuals, populations and organisations share the native actor foundation; capabilities and circumstances govern actions, not representation.
- Deterministic highest-utility eligible candidate selection with stable tie-breaking; no selection randomness or tier-dependent temperature. Preserve scoring, knowledge constraints and evaluation records. Do not assume a zero temperature parameter implements argmax.
- Preserve deterministic seeded outcome randomness where applicable; computational representation must not change outcomes.
- Permanent biological identities survive detail transitions. Every living identity has exactly one biological execution owner. Social memberships may overlap; computational membership is separate.
- Persistent social actors may own communal property, hold collective goals and relationships. Distinguish personal, per-member and collective effects; do not blindly multiply effects by population count.
- One authoritative clock, database and activity lifecycle. Instructions preserve autonomous needs. Use verified consequence receipts, not narrative assertions.
- Compression is an optimisation of shared execution. Split only where necessary; merge only equivalent state without losing identity, history or ownership. Computational splits/merges are not social formation/dissolution or births/deaths.
- Exact deterministic replay, rollback and branching remain mandatory.

## Reuse hierarchy

1. Reuse native functionality unchanged.
2. Configure native functionality.
3. Register existing extension interfaces.
4. Compose existing functions and port reusable rpg-world code.
5. Add schema extensions in the authoritative database where necessary.
6. Defer proven blockers; no parallel behavioural workaround.

Candidate integration points (verify against current pinned source before use): DecisionProvider, decide_actor, register_provider, native candidate generation and apply_decision, ProcessRegistry, native memberships, capabilities, possessions, relationships and lifecycle handlers. These are candidates, not verified migration completions.

## Acceptance

Preserve existing regression coverage. Compare singleton, compressed and mixed representations using identical permanent identities and inputs; verify canonical personal and collective outcomes, timing, resources, learning, receipts and rollback. Retain existing paths as regression references until replacements are qualified, then remove redundant execution. Track all work in [the migration tracker](actor-migration-tracker.md); record upstream blockers in [the deferred register](deferred-caerness-patches.md).
