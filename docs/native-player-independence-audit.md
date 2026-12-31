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
