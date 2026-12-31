# Native player independence audit (A01)

Source baseline: b344ac633fe141681dd3a43cff28326dad8277ca, inspected from the supplied archive without extraction. GitHub path history confirms this is the latest runtime.py change at main 9e55bd96698c831f560c324f9d3370e75703fe5e.

## Existing implementation

- runtime.py:397–401: release_native_camera clears player_actor_id and current_location_id without deleting actors.
- runtime.py:709–724: advance_native_with_instructions clears the camera before native reviews and instruction synchronisation.
- runtime.py:1555–1573: fresh scheduler installation clears the camera before population reconciliation and roster refresh; existing-schema installation returns through self.check before this release. Verify that reopening/restoring an existing world cannot leave a designated actor excluded.
- tests/test_runtime.py:713–727: tests identity preservation, repeated release and transaction rollback.
- tests/test_campaign.py:294–299, 324–340: clock fixture asserts unset camera during native advancement and tests transactional rollback.
- tests/qualify_universal_native.py:25–65: deliberately designates one of two actors, releases it, checks actor-specific views and verifies native instruction decisions for both actors without specialist roster entries.

## Next qualification

1. Trace existing-schema installation, checkpoint restoration and all native advancement entry points; check whether the no-player invariant holds before any native review.
2. Audit remaining upstream consumers of player state for simulation effects; bypass optional interface functionality rather than patching it.
3. Reuse existing tests; add only missing coverage. Run regression and native qualification suites before marking A01 complete.

No runtime changes or upstream patches in this audit. Tests were inspected, not executed. PATCH-06 remains deferred, not proven necessary.

## Lifecycle trace

Verified archive b344ac6 against current runtime.py and state.py path history. Scheduler.install (runtime.py:1543–1573) validates existing schema and returns without clearing camera; fresh installation clears it. advance_native_with_instructions (709–743) clears it before native review, and the scheduler calls this at 2247. state.py:324–345 also exposes lower-level native advancement helpers; direct callers must be audited separately (procurement scenario and state tests use advance_native_day). branch_world_tick (392–408) checks out the exact commit, restores allocators and clock, checks integrity, and does not change player state. rollback_world_tick (421–427) delegates to it. commit_world_tick (357–374) checks clock and integrity but does not enforce player independence. checkpointed_tick (430–450) wraps advancement and checkpointing in a transaction.

Decision: preserve exact historical restoration; do not clear camera state inside checkout. Qualify the scheduler reopening boundary and checkpoint publication invariant before deciding on minimal changes. Native daily scheduler already clears camera before review; no evidence yet that reopening alone executes a review. Audit the lower-level advancement helpers and upstream consumers before claiming universal coverage. Existing scoped patch.object calls in runtime.py:736 are pre-existing integration mechanisms and must eventually be consolidated under the extension-first policy; no new monkey patches introduced.

Next: inspect checkpoint and reopen tests, then implement the smallest verified invariant change with regression coverage. A01 remains in progress. No tests run and no runtime changes in this pass.
