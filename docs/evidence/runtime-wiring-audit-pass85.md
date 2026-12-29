# Pass 85 — shared procurement and settlement audit

Focused on reducing duplicate economic behavior without creating another authoritative
inventory, scheduler or runtime module. The 32 previously reviewed migration candidates
remain verification drivers. The native Caerness database retains ownership of stock,
money, actor locations, native contract status and time.

| Repeated operation | Canonical implementation |
|---|---|
| Cash and stock lookup (including location and missing-stock policies) | `economy.native_cash`, `native_stock_quantity` |
| Native offer, optional observation, create/dispatch and fulfillment checks | `economy.offer_and_dispatch_trade`, `create_dispatch_trade`, `dispatch_trade` |
| Local roster-seller and commercial-lot selection | `economy.local_actor_sellers`, `local_market_lot` |
| Comparison ledger purchases and journal sequence | `economy.project_ledger_purchase`, `ledger_entries`, `write_action_economy_journal` |
| Cash transfers across work and regional supply | `economy.transfer_cash` |
| Historical need world and market statistics | `economy.historical_need_world`, `historical_market_stat` |
| Reservation staging and rejected-conflict mutation checks | `economy.reserve_procurement`, `reject_reservation_conflicts` |
| Competition and transactional proposal/presentation | `characters.procurement_candidates`, `economy.competitive_procurement` |
| Council shortfall quantity | `economy.procurement_shortfall` |

Active local meals, regional paid delivery and shipment dispatch use shared native
operations. Local immediate fulfillment is not inferred from a regional shipment.
Actor sellers require co-location and account stock; commercial lots preserve
deterministic ordering, good, native location and market exclusion. Work and regional
cash update policies remain distinct where the native schema requires it, including
updated-day/contract metadata and epsilon handling. Inventory location scope, raw versus
truncated or strict balances, omitted versus supplied metadata, and original non-genesis
journal sequence numbers (including gaps) remain explicit.

The historical contract-board candidate uses the same staged reservation allocation and
conflict check; its original integration_popsim snapshot remains separate from the
optional canonical reservation checkpoint. Rejected or failed staged allocations do
not change the input projection. The latter checkpoint now verifies an existing
checksum before replacing it. Reservations are specialist projections, not native
stock creation. The historical quest-lifecycle competition uses the shared ranker and
proposal/presentation operation, preserving first-input tie resolution in historical mode,
fresh score contexts and the memory field in reports. Actual native acceptance and
specialist settlement remain explicit later steps.

Stricter guards reject nonfinite or invalid transfer terms, missing transfer recipients,
nonfinite reservation amounts and negative procurement targets before mutation.
All historical originals remain unchanged. No new automatic reservation or competitive
procurement scheduling was introduced.

## Structural evidence

The accompanying JSON records a fresh AST function census and direct-call-name
references, as well as added/removed/modified functions relative to pass 84. This is a
direct-name audit, not an updated transitive wiring classification. The prior full
pass-84 reference-path inventory stays intact. Direct-name matches are conservative
and can miss aliases or external calls.

- 12 canonical Python files, unchanged.
- 270 to 281 top-level functions: 12 named shared operations introduced, one redundant
  forwarding helper removed. Canonical source lines went from 4,911 to 4,997; more
  explicit shared operations and validation increased line count by 86 despite removing
  repeated implementation paths.
- Removed `economy.competing_buyer_scores`, a redundant unreferenced sorting wrapper.
  External callers can use
  `sorted(buyer_offer_scores(runtime.score_action, character, world, memory, offers), reverse=True)`.
- Two of 32 candidate scripts now call additional canonical functions; neither was retired.
- Optional reservation checkpoint APIs remain explicit, and metallurgy and other unique
  future gameplay operations remain callable. Do not interpret this as scheduler activation.

## Verification

11 added routine tests cover native stock scope/rounding, local seller eligibility,
offer observation and dispatch metadata/fulfillment/rollback, journal sequence gaps,
invalid cash transfer atomicity, historical projection encoding and prices, checksum
and expiry behavior of reservation snapshots, staged allocation failure, fresh-process
reservation reload using a synthetic PopSim adapter, competition ties and score contexts,
and native proposal/presentation distinct from acceptance/settlement.

All 291 routine tests passed (13.386 seconds in the recorded run). These tests use
synthetic adapters where exact native sources are unavailable. No exact pinned-native
full competition replay, live campaign, or historical checkpoint qualification occurred.
Native qualification is still pending; GitHub was not updated.

Next: audit identity/evidence-led search and mission progression, preserving anonymous
testimony boundaries and the existing native clock and transaction rules.
