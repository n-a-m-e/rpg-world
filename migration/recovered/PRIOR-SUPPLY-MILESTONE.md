# Unified campaign — recurring regional supply, employment and meals

## Canonical continuation

`campaign.db` is the only writable campaign state. Exact logical parent is day 10,
tick 495, in `unified-story-feedback-campaign.zip`:

`5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47`

This is the same reconstructed campaign lineage, not a reset or replacement. As
previously documented, the original saved world used a later native day before
its reconstruction; the inherited opening inventory and distant agricultural
schedule are preserved as-is. No future-dated harvest is replayed or described
as a new event. All 226 earlier scheduler receipts, prior exploration and story
packets, and completed work jobs are retained unchanged.

```sh
python prepare_sources.py /path/to/original-archives /path/to/src
python supply.py --sources /path/to/src --db campaign.db verify
python supply.py --sources /path/to/src --db campaign.db view --actor 142
python supply.py --sources /path/to/src --db campaign.db run --count 10 --prefix next
```

`source-manifest.json` pins the original source archives already saved separately.
The prior runtime used Python 3.12, numpy, setuptools and gcc; no external model or
network API is required after preparing sources. The original `caerness.db` in the
manifest is provenance only, and is not opened in place of the new checkpoint.
The old story, work, scheduler and exploration CLIs reject this schema. All their
prior capabilities are composed into the single entrypoint `supply.py`.

## Closed supply -> work -> nutrition feedback loop

The live local native agricultural field's next harvest is day 635, and there
are already public grain offers at neighboring towns. Instead of advancing time
artificially or creating a new field/harvest, the receiving enterprise imports
owned existing regional grain. The same local NPCs and structural employer remain.

1. Existing native Caerness grain stock is available remotely through actual
   ordinary public market offers. A bounded enterprise-level subscription records
   native offer awareness with travel-route information lag; no invented factor
   or omniscient NPC knowledge. Only offers that have arrived can be accepted.
2. A local standing procurement policy observes real poor, hungry prospective
   workers, depleted raw input, employer stock target, and available cash. It
   chooses from received public listings by route duration and actual quoted price.
   Four-portion lots, a four-travel-day subscription boundary, and reserve funds
   for one wage are explicit adapter policy, not recovered world lore.
3. The employer moves real money into a zero-initial-balance ring-fenced native
   receiving account. A native Caerness trade contract removes the actual source
   stock and creates real cargo. Native logistics moves it along actual routes on
   the shared campaign clock. No cargo appears locally before it arrives.
4. Native cash-on-delivery payment settles the purchase at the quoted public price.
   Only fully paid, physically arrived grain is allocated to unsorted-grain input
   on the native employer's account. This is a conservation-preserving material
   classification, not additional stock. Cancelled/lost cargo gets no allocation;
   unspent reserve returns. A breached delivery is quarantined for restitution,
   never counted as paid input. At most one unclosed supply order is allowed.
5. A real Questless job offer is escrow-funded from the employer. The previous
   standing procurement policy posts only eligible jobs, and the actual board
   accepts, fulfils, expires and refunds them. Work requires real raw inputs,
   native craft orders, and upstream PopSim planning, with Aevum choosing activity.
6. PopSim prohibits exertion at its nourishment floor. Instead of overriding that
   physical constraint, at-floor prospective workers may accept one existing
   finished-food ration from the employer, only if a funded open job and actual
   work input exist. This is stationary local receipt, not a forced task or an
   immediate meal. Native stock and a Questless goods ledger both record the
   transfer. It is a disclosed in-kind support policy (not deducted from wages),
   limited to one grant per actor/day and one per actor/contract. The ration can
   be consumed by the actual PopSim `prepare` plan, which permits eating at zero
   nourishment. No reward is granted until the meal is eaten.
7. When a native craft order completes on a later day, the actor delivers the
   actual output and receives the previously reserved four-coin wage. Maxim
   learns from the completed paid work; its history affects future decisions.
8. At the nourishment floor a funded actor can request **stationary same-location
   seller delivery** at the existing calibrated provisioning price (two portions,
   four coin). The seller performs a real native local merchant contract and the
   Questless cash/food ledger balances exactly. The actor is not pretending to
   travel or work. PopSim then plans and executes an actual meal from personal
   food, reduces hunger and records the associated learning. The old regular
   purchase-and-prepare chain remains available if the actor is not at the floor.
9. Subsequent real shortfall, raw exhaustion, available public offers and actual
   funds drive further import and employment. The social, rumour/investigation,
   family, sleep and story/narration loops still run on the same clock.

## Questless observed needs

Actual local affordability, hunger, food, and decisions appear in scheduler
receipts. Observed failed **funded** local market requests (if a genuine local
seller cannot satisfy the request) have their own native event and action. The
upstream Questless NeedTracker aggregates only actual completed daily observations:
missed food access and unaffordability are poverty, not scarcity; a day with an
actual meal is not counted as wholly missed. A failed bid is only emitted for an
actual funded local request with no available seller, not when a planning recipe
fails for another reason. The observed scope is the calibrated two-portion meal
purchase, not every potentially available form of food or price in the world.

Its persistent state and records are stored in SQL; no Questless world tick is
run and no independent market histories are invented. Two observed hunger/cash
poor actors do not imply a scarcity quest: the canonical run observes 12 poor
actor-days across 10 recorded days (first partial), and zero affordable unfilled
scarcity days. Questless's full scarcity-triggered `ContractBoard.generate` and
seven-day outcome analytics are not yet connected; the paid processing board
remains a real upstream board with standing employer posting policy. This avoids
misclassifying poverty to manufacture a quest. Need tracking uses a documented
patience of two observed scarcity days when no native equivalent exists.

## Actual run: 260 additional autonomous actions

The continuation reaches day 20, tick 967. Three imports deliver 12 portions:

| Source | Shipment day | Arrival day | Quantity | Actual native price total |
|---|---:|---:|---:|---:|
| Highford | 12 | 14 | 4 | 4.5047795262 |
| Highford | 15 | 17 | 4 | 4.5047795262 |
| Cairnholt | 18 | 20 | 4 | 5.4465251262 |

All three native contracts settle and all cargo is physically allocated. Total
paid purchase cost is 14.4560841787 existing coin. Four further actual processing
contracts are fulfilled (each pays four gross coin); a fifth new job is processing
with its wage funded in escrow and real input consumed. Both scheduled actors
participate. Five existing-food rations, four stationary native paid seller
deliveries, and thirteen actual meals are recorded. No ration or paid delivery
counts as a meal before actual consumption. Current employer raw stock is 2;
finished grain is 1.308; employer cash is 9.5439158213, worker cash and food are 0,
and work escrow is 4; there is one incomplete actual craft order. Native food
conservation counts the two units physically embodied in the work-in-process.

Grain across native commercial stock, cargo and work-in-process declines by
exactly thirteen units (the actual meals). Integrated employer, workers,
receiving account, escrow and two regional suppliers conserve 52 existing coin.
The otherwise autonomous native background economy records an unrelated 4.29
revenue increase in the Red Board betting-market books; this is verified against
its native enterprise account ledger, not claimed to be part of the integrated
commerce chain. No funds were minted in the new integrated chain.

Roslyn's prior pending social invitation resolved, another social contact was
made and resolved through the previous story chain. All previous 100 narrative
packets are byte-for-byte retained and 260 additional packets are appended. No
private knowledge is copied into unrelated characters' views.

## Reproduction and checks

`results.json` contains exact logical digests, test outcomes, native summary and
new action receipts. `test.log` records the regression tests. To retest the
current canonical archive against the immediate prior saved archive:

```sh
python test_supply.py --sources /path/to/src --base /path/to/prior/campaign.db --db campaign.db --results recheck.json
```

To replay the auto-selected continuation in a new file:

```sh
python supply.py --sources /path/to/src --db replay.db install --base /path/to/prior/campaign.db
python supply.py --sources /path/to/src --db replay.db run --count 260 --prefix renewal
python supply.py --sources /path/to/src --db replay.db verify
```

Exact save/release checks include native timestamps; deterministic gameplay replay
comparison excludes only unrelated native wall-clock audit timestamp fields.
Tests include cargo custody, awareness receipt, regional settlement, coin and
material conservation, valid physical-floor assistance, actual native paid jobs
and meals, receipts and story continuity, no-op retries, transactional failures,
route changes, cancellation, pending shipment restoration and CLI guards. Native
cancellation and route tests use isolated branches, never the canonical database.

## Remaining scope

- Renewed procurement is **finite** and conserves supplies and budgets. It is not
  self-renewing food creation: larger future supply chains, actual harvest renewal
  at their native schedule, and other profitable production are still required.
  Both actors are near the hunger floor at the end because time and the original
  hunger drift remain real constraints; the integration has not balanced their
  sustainable nutrition or implemented starvation/death recovery. This is a
  functioning repeated vertical slice, not a claim the settlement economy is
  permanently self-supporting. No freight fee is specified by the native dispatch
  operation; the original route timing/closure behavior is used.
- The in-kind assistance and same-settlement seller delivery are explicit adapter
  service policies. A native route is not a physical meeting with a merchant;
  no fictitious carrier, named employer or remote character was inserted.
- Actual broader credit, late-delivery restitution and long-duration native
  market-cycle interactions require further testing. No quarantined cargo was
  allocated in the run, and no permanent immunity from route delays is assumed.
- All previous selected capabilities from 14 of the 19 Tier S/A projects remain
  connected. Full upstream feature coverage and all five other projects (Voidnodes,
  Aeon, Genesis, Playing God and Ethosutra) are not yet integrated. Useful remaining
  distinct capabilities should be added incrementally without a second world store.