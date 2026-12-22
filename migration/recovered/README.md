# Unified campaign — source-preserving social information feedback

## Canonical checkpoint and reproduction

One writable SQLite campaign, one authoritative native Caerness clock. The exact
logical parent is the preceding regional supply milestone, day 20 tick 967:
`66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c`.
The same previously reconstructed campaign lineage is retained. No new world,
independent Playing God simulation, parallel NPC saves, or replayed harvests.
Original source archives are separately saved in Library and pinned in
`source-manifest.json`. The Playing God original is included in this checkpoint
as an additional convenience; all other pinned source archives remain required.

```sh
python prepare_sources.py /path/to/original-archives /path/to/src
python news.py --sources /path/to/src --db campaign.db verify
python news.py --sources /path/to/src --db campaign.db view --actor 142
python news.py --sources /path/to/src --db campaign.db run --count 10 --prefix next
```

Use fresh action IDs for new activity. Duplicate IDs return the already recorded
result without consuming time. Old supply CLI refuses this schema; the inherited
story, work, scheduler, and exploration CLIs remain guarded. For a fresh full
reproduction, install from the prior regional-supply campaign.db into a new
database and run 140 steps with prefix `diffusion`. The verification tests
require that exact parent as `--base`. Native timestamp fields may differ on
independent reproduction, but preserve actual game state and action sequence.

## Selected Playing God contribution

The upstream `playing_god.core.information._testimony_reliability` and
`diffusion_snapshot` functions execute directly from the original pinned source.
The native project's employment-specific `select_testimony` is deliberately
not called: completing one fixed-term contract does not prove employment
status. This adapter's generic selection operates on Caerness's individual
belief and evidence access, with the same stable information ID, original
source/day, hop counter, age bound and reliability attenuation. No separate
Playing God agent or world state is persisted. This is selective integration,
not full integration of the entire upstream game.

1. An actual native craft order completes, its actual output is delivered by
   the worker, and the native commercial cash transfer pays the previously
   escrowed wage. Read only completed work receipts: the historical delivery
   action, paid wage, worker, contract, production order and native cash transfer
   must agree. A work fact is identified by `work_info:C-...`.
2. Caerness creates the native information claim and firsthand evidence for
   the worker only. On installation eight old actual work receipts are imported
   into the worker's own current knowledge. Their historical origin times are
   preserved without backdating evidence acquisition. Later work facts arise
   after actual successful delivery.
3. Aevum scores possible local news exchanges against existing needs, plans
   and learned preferences. Only known, previously accepting, favorably regarded
   familiar contacts in the same native settlement are considered. A character
   needs their own eligible shareable report. Planning never sees the
   prospective recipient's private beliefs. Two directed requests per contact
   with three-day cooldown, own relationship preference and positive
   Maxim-derived score bias are explicit adapter policy.
4. A native Caerness conversation invitation and one-day response runs on the
   same clock. Caerness's native response uses the recipient's relationship
   direction for these tagged invitations only, as in the previous milestone.
   A moved/inactive recipient cancels the undeliverable exchange. Acceptance
   must have a genuine native reply action. A local communication is not proof
   of a physical meeting.
5. Each willing participant can offer one fresh-to-recipient stable report
   after consent. Candidate disclosures in each direction are determined
   before either is delivered. A sender must actually have native evidence
   access and accept the claim. Receiver's already-seen ID is a deduplication
   handshake, not private knowledge used to select an activity. Only completed
   paid-work experiences are shareable in this policy; earlier private reply
   evidence, private motivations and religious affiliation are not offered.
6. The original Playing God function limits each new testimonial edge to
   min(sender native belief confidence × .85, sender evidence reliability ×
   .85, .50 + .30×recipient trust + .20×recipient familiarity), using native
   relationship values normalized to [0,1]. Provenance references the exact
   immediate parent evidence, original source and original day; no new identity
   is created at a relay. After 30 days from original occurrence the report
   cannot be re-transmitted, regardless of when it was last heard.
7. Native Caerness belief formation consumes the evidence. One origin per
   contract and one report per holder prevent confidence amplification by
   repetition or cycles. Evidence reliability strictly decays, whereas native
   belief confidence is independently computed by Caerness and is not
   incorrectly equated with the evidence reliability. No report is forced into
   an accepted belief. Revoking native evidence access removes its ability
   to be shared or narrated.
8. A newly accepted social exchange gives a modest social-need benefit and
   positive Maxim association. Subsequent candidate scores incorporate actual
   observed successful exchanges; cancellation does not reinforce behavior.
   No learning assertion that hearsay is true. Recent third-party accepted work
   reports contribute a modest Aevum score bonus only to an otherwise already
   eligible funded work opportunity. No new job, promise, wage or food
   is created by rumour.
9. The original Playing God snapshot recomputes actual reach, informed actors,
   original identity, depth and native confidence read-only; no alternative
   belief store. The subjective Caerness narration packet may include at most
   two new cues combined with prior story cues. The actor must currently have
   native access and accept the report; scene views do not reveal unrelated
   actors' reports. Each report is delivered as a new cue once and clearly
   credited to its immediate teller, not objective current employment status.

## Actual continuous run

140 further activities reach day 25, tick 1227. The 486 earlier scheduler
receipts and 360 earlier narrative packets remain untouched; there are 626 and
500 total now. Twelve historical or newly paid work facts have native claims.
Eight news contacts form: seven accept, one is still pending. Nine testimony
edges are created, including two real independently sourced two-hop chains.
Every relay has real native evidence, authority and actual social reply.

* C-0007: Sable Pike → Teren Halloway → Aven Briggs. Evidence reliability
  1.000000 → .719100 → .611235. Aven's separate native claim confidence is .806.
* C-0009: Aven Briggs → Teren Halloway → Sable Pike. The same original report
  also reaches Aaron Sawyer, Roslyn Beale and Milo Halloway. Six actors in
  total, with max depth two. None received a fictitious wage for hearing it.
* Aven's accepted C-0007 testimony adds 6.448 points to the competing score for
  a genuinely funded C-0012 job at action `diffusion:105`. It is selected,
  truly processed, delivered and paid four coins at `diffusion:127`.
  This is measured influence on the score, not a claim that the job would
  necessarily have been rejected without the report.
* The existing economy completes four more paid work contracts, eight actual
  meals, one additional four-portion native regional import, two rations,
  and three paid local deliveries. Two funded local food requests are actually
  unfilled; Aven's C-0012 wage does not magically produce a meal. The world's
  food/coin scarcity persists. At the cutoff Aven has 4 coin and no food,
  Sable has no coin or food, employer cash is 4.097390695073393 and finished
  grain is 1.308000000000007. Future supply must still be economically funded.
* Seven completed social exchanges train Maxim; two narrative report cues reach
  the scheduled actors, while other holders retain their own native evidence.
  There is no assertion that all residents autonomously schedule: the existing
  primary roster remains Aven and Sable, with other characters acting through
  native interactions.

## Verification and scope

`results.json` and `test.log` record 44 passing checks: preserved earlier
receipts and maps, continuous native time, real production/payment provenance,
two-hop identity and attenuated reliability, unique evidence, current native
access, recipient-limited narration, successful learning feedback, actual
work-score feedback, idempotent retries, integrity, native fault rollback,
fresh-process pending contact restoration, undeliverable cancellation,
and unchanged canonical digest after tests. A separate check confirms the old
supply CLI refuses to advance this schema. The canonical final digest is
`3e56031548470b8ee87c82b1e7f67ffd11c8de85651c5bb273682ba333c40020`.

Religious affiliation, prayer, miracles, faith, divine intervention and
counterfactual-world branches are not connected: the current campaign has not
established character-specific religious affiliations. No NPC faith or motives
were invented. The selected useful addition is provenance-controlled social
diffusion only. The prior integrated kernels remain, with their previously
documented limitations. Full Tier S/A system coverage is not achieved.