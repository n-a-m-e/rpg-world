# Unified paid-work and contract campaign

## Continue from this checkpoint

**campaign.db is the sole canonical continuation database.** The exact logical parent
is the day-2, tick-142 database in unified-scheduled-campaign.zip:
`4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25`.
That parent incorporates the earlier reconstructed exploration campaign; the original
day-313 database was unavailable. This update does not recreate or replace the
parent world. It preserves its prior receipts and native data.

The delivered continuation ends at day 6, tick 305. Prepare original source
archives using the retained exact SHA-256 manifest. Keep one writable campaign DB.
The previous direct exploration and scheduler CLIs refuse to run on this database;
all advancement must pass through `work.py`.

```sh
python prepare_sources.py /path/to/original-archives /path/to/src
python work.py --sources /path/to/src --db campaign.db verify
python work.py --sources /path/to/src --db campaign.db run --count 10 --prefix next
```

The source archives are already separately saved in the user's Library. This ZIP
does not duplicate them. No network or model API calls are needed after preparing
sources. The prior environment used Python 3.12, Numpy, setuptools and gcc.

## New complete vertical slice

1. Read local native Caerness cash, stock, actor position and Aevum needs.
2. A standing job policy posts a two-portion procurement contract only when a
   local worker is out of food and cash, the employer needs processed stock, the
   employer holds enough input, and the employer can fund the entire reward.
3. A real Questless ledger escrows 4 existing coin in a native escrow enterprise.
   Native SQL cash transfers and journal receipts mirror the actual transactions.
4. Restore the Questless ContractBoard from SQL, use upstream board acceptance,
   and select work among Aevum-scored eligible actions. PopSim's actual bounded
   planner validates authority, input, cash and output prerequisites.
5. Reserve/consume two raw grain units in a worker's native tracked craft order.
   Assign the actual actor as the native site worker. Production is not credited
   instantly: native Caerness day processing completes the order and creates a
   craft output lot at a reserved work account. PopSim's one-tick shift is a
   conditional quantity forecast, not the authoritative production duration.
6. The actor independently returns to the scheduler when native production has
   completed. Accepted obligations are prioritized. Questless's real fulfil
   method transfers the two delivered portions back to the employer and pays
   the funded reward to the actual personal provisioning account.
7. Maxim learns from the completed job; its restored prediction enters subsequent
   Aevum work preference scores. No work reward is recorded at order acceptance.
8. The existing Aevum/PopSim/native merchant/Questless meal chain consumes the
   wages in a real purchase, then consumes food and updates needs and learning.
9. The next job is considered using the same durable state. Expiry refunds
   escrow, and an expired accepted order's real output is reclaimed without
   paying its worker; no material or payment is created by an expired offer.

The original exploration, investigation, family, sleep and meal chains remain
available in the same scheduler. No new investigation was triggered in this
run, because the previous run had resolved its objectives and transmitted its
known room maps. Their original receipts are preserved.

## State and conservation

- World calendar, locations, native craft orders, raw and finished stocks,
  monetary balances, quest contract metadata, memories, actor needs, knowledge,
  objectives, and receipts are in one SQLite database.
- The existing native structural grain enterprise 87 supplies all inputs and
  wages. At installation eight of its existing 18.308 grain units were explicitly
  reclassified as unprocessed grain; no grain or coin was created. The two
  new local processing sites, recipe, standing procurement policy, and zero
  balance escrow account are integration calibration, not recovered campaign facts.
- The work-site output lot is reserved; other meal plans cannot claim it.
  Questless actor delivery projection uses the work site's reserved food, and
  the personal native account for pay. Questless and PopSim projections do not
  persist separate balances. Fractions of native stock remain untouched.
- Coin remains 28 across employer, workers and escrow; four completed contracts
  pay 16 gross coin over time, which recirculates in actual meal purchases.
  Eight grain units are converted from raw inputs to eight finished portions;
  13 portions are actually consumed in 13 completed meals.
- All money movement is native SQL cash transfer data. Work posting, acceptance,
  input reservation, native order and receipt commit in the same transaction.
  Completion on a later native day and subsequent delivery are separately durable,
  with delivery, wage and ledger receipt atomic. Duplicates return original receipts.

## Verification

See results.json and test.log for results and full action receipts.
To re-run the 37 integration checks against a copy of the original checkpoint:

```sh
python test_work.py --sources /path/to/src --base /path/to/day2/parent.db --db campaign.db --results recheck.json
```

To reproduce the autonomous continuation in a new file:

```sh
python work.py --sources /path/to/src --db replay.db install --base /path/to/day2/parent.db
python work.py --sources /path/to/src --db replay.db run --count 84 --prefix work
```

The regression tests check exact rollback and fresh process digest, replay
with only native wall-clock audit timestamp differences excluded, native craft
inputs and outputs, actual transfers, early and wrong-actor fulfillment, expiry,
crash recovery, previous receipts, meal links, and both obsolete CLI guards.
The prior native bookkeeping remains untouched. Native field history and
agricultural scheduling were not modified.

## Remaining integration (not claimed complete)

The Questless board **lifecycle and escrow** use real upstream operations; the
local standing procurement posting policy is an adapter and does **not** yet
use Questless's native persistent market-scarcity NeedTracker / generate
algorithm or seven-day outcome analytics. We did not fabricate market
history to invoke them. Contract provenance stores actual stock, input and
funding observations and a gameplay digest. Actual native agricultural harvests
and raw replenishment are not yet connected to the new processing recipe.

All eight calibrated raw units are exhausted at this checkpoint. Both NPCs have
zero personal food and cash, the employer retains 6.308 finished grain units
and 28 coin, and escrow is empty. No further work offer can be funded with
nonexistent inputs. Next, use real native production/harvest and persistent
market demand to replenish job inputs, then link the upstream Questless need
tracker and generated board to that state. Do not simply refill stock or advance
the calendar artificially. The native opening field's existing harvest schedule
is preserved and should be inspected before choosing how replenishment works.

This is a two-NPC vertical slice, not a complete merger of every Tier S/A
project nor a full settlement-level economy. The calibrated local work
site is represented at the regional location level; interior movement
remains the exploration chain's responsibility. Work posting does not yet model
multi-location journeys, labor-market competition, or independent firms.