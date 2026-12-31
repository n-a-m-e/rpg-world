# A01 regression coverage and qualification gaps

Inspected supplied archive b344ac633fe141681dd3a43cff28326dad8277ca in place. Latest path history at main 14b3b41 confirms test_state.py 303de8e, test_runtime.py b344ac6, test_campaign.py 8ff4512 and qualify_universal_native.py 5763344.

| Existing test | Evidence | Reuse |
|---|---|---|
| test_state.py:366–388 | Checkpoint rebinds clock after speculative rollback | Preserve |
| test_state.py:390–397 | Reopen reads persisted tick | Extend with explicit player-state expectations |
| test_runtime.py:209–218 | Installation preserves parent database | Preserve |
| test_runtime.py:713–727 | Camera release preserves actor identity and caller rollback | Reuse |
| test_campaign.py:294–297,324–345 | Native advancement sees unset camera; transaction rollback restores digest | Reuse |
| qualify_universal_native.py:25–65 | Two native actors receive instructions without designated player | Reuse |

## Missing explicit guarantees in inspected coverage

1. Existing-schema Scheduler.install and subsequent native review with an initially designated actor.
2. Direct state.advance_native_day and advance_to_native_day paths: both call simulation.advance_connection without explicit release in state.py:324–345. Test with a native advancement stub asserting no designated player, including caller rollback. Check schema-optional fixtures and actual callers before changing shared helper placement.
3. Newly published authoritative checkpoints satisfy no-player invariant; test both fast and normal commit paths, without silently mutating historical snapshots.
4. Exact branch/rollback restoration remains unchanged; subsequent advancement must clear any legacy designation before review. Compare digests and preserve allocator/clock restoration.

Next implementation: add focused regression coverage for direct native advancement and reuse the existing release operation at a shared boundary without circular imports or duplicate SQL. Do not introduce upstream patches. Reopening alone need not mutate state if all authoritative execution boundaries enforce the invariant. Decide checkpoint admission policy after auditing callers and existing fixtures. No tests executed in this documentation pass; A01 remains in progress.
