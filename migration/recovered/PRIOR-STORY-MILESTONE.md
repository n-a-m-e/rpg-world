# Unified campaign — relationship, story recognition, and emotional feedback

## Canonical continuation

The only authoritative continuation is `campaign.db`. It extends the exact logical SQLite
checkpoint delivered in `unified-work-contract-campaign.zip` (day 6, tick 305):

`d995730e7352b6a1c5c18183e87ab65c0b7b4fb30d325da2d6b0ae1b43f75f47`

100 additional scheduled actions advance the same clock to day 10, tick 495. All
126 previous scheduled receipts, exploration receipts and the paid-work ledger
are unchanged. This is the same reconstructed campaign ancestry documented in
`PRIOR-WORK-MILESTONE.md`, not recovery of the unavailable day-313 original.
No social relationships, enemies, motives, or dramatic events were seeded in the
canonical run. The recognizer derives an index from the existing native world.

Current entrypoint:

```sh
python prepare_sources.py /path/to/original-archives /path/to/src
python story.py --sources /path/to/src --db campaign.db verify
python story.py --sources /path/to/src --db campaign.db view --actor 142
python story.py --sources /path/to/src --db campaign.db run --count 10 --prefix next
```

The source archives are saved separately in the Library; verify the exact archive
hashes in `source-manifest.json`. The original `caerness.db` is retained in the
manifest for provenance; the runner does not open it in place of this checkpoint.
Python 3.12, numpy, setuptools and gcc were used; Brileta builds its C extension.
No external model API, network or another writable engine save is needed at runtime.
Do not use the old `work.py`, `scheduler.py`, or `loop.py` commands to advance this
campaign; their CLI guards reject the current schema. The prior scheduler remains
composed into `StoryScheduler` and provides all earlier exploration, verification,
family, sleep, craft, wage, and meal chains.

## New feedback loop

1. Caerness is the source of native directional relationships, kinship, actors,
   settlement location and active market stock. Real upstream Talktown recognizers
   inspect a read-only projection of these facts. Persistent derived pattern
   identities have recognized, updated, resolved and reopened lifecycle records.
2. Aevum chooses a voluntary local invitation based on the acting NPC's social
   need, own familiarity, own favorable attitudes and past experience. It also
   sees continued opportunities for work, rest, family and investigation. The
   omniscient pattern index is NOT a utility input. An NPC is never omniscient.
3. The invitation is a native Caerness conversation interaction. A one-day local
   response delay is explicit adapter policy; it is not a physical meeting.
   Native day advancement runs the actual upstream response algorithm and records
   real directional relationship effects. For the tagged invitations only, a
   compatibility wrapper corrects the source/target order of the upstream response
   algorithm's relationship read (recipient's own attitude, not proposer's).
   An undeliverable invitation cancels without constructing an imaginary refusal.
4. The actual native accept/reject action becomes a direct event claim with
   provenance. Only the two participants get evidence access and their beliefs
   are recomputed with Caerness's native belief machinery. A declined invitation
   is not proof of the recipient's motive, hostility, dislike or private beliefs.
5. One Sim appraises the actual event, creates a time-limited moodlet and folds
   the actor's PAD (pleasure, arousal, dominance) state. Neutral Big Five defaults
   are used where the native campaign has no calibrated scores. The adapter
   supplies accepted/rejected event valence of +0.35/-0.35 and 48-tick duration.
6. The upstream Maxim NAc learns from the actual result and updates the same
   native `explore_memory` blob used by investigation and other experience. The
   saved social preference and current emotional state alter later Aevum scores.
   Acceptance gives a modest social-need benefit; a rejection gives none.
7. The native directional relationship changes drive a refreshed Talktown index.
   Separately, a participant's own favorable attitude plus observed refusal can
   meet the upstream asymmetry predicate on an evidence-bounded projection. This
   is qualified as a possible mismatch, never access to another actor's thoughts.
8. A native Caerness narration envelope and template narrator produce the actual
   scene cue. Narration history and deliveries are durable, at most two new cues
   per packet; queued cues do not vanish. Duplicate action IDs are exact no-op
   retries. The actor-specific view can be retrieved without mutating the DB.

All transactional data lives in Caerness SQLite: native interactions, dialogue
reply actions, relationships/history, claims, actor evidence/beliefs, scheduler
receipts, needs, Maxim memory blobs, derived story patterns, moodlet/appraisal
records, and narrative packets/deliveries. One Sim and Talktown do not persist an
independent world or relationship ledger. Replay excludes only native wall-clock
audit timestamps for semantic comparison; exact saved-state checks include them.

## Live continuation results

The initial native projection recognized 131 asymmetric attitudes and 24 mutual
animosities. All 155 remain active at the final tick; one changed basis through
actual relationship effects. Three additional recognizers (sibling animosity,
many adverse relationships, market rivalry) are supported, but the actual
world did not contain qualifying cases; test-only fixtures exercise these and
are rolled back. Talktown's three romantic recognizers are deliberately not
activated: explicit feelings/attraction data are missing and cannot be inferred
from affection, marriage or relationship scores.

Six real local invitations:

| Proposer | Recipient | Native outcome |
|---|---|---|
| Sable Pike | Teren Halloway | Accepted |
| Aven Briggs | Amory Yarrow | Accepted |
| Aven Briggs | Teren Halloway | Accepted |
| Aven Briggs | Casimir Halloway | Rejected |
| Aven Briggs | Aaron Sawyer | Accepted |
| Aven Briggs | Roslyn Beale | Pending |

Five resolved replies create five actual native claims, ten directional native
relationship effects, five emotional appraisals, five Maxim observations and five
new narrator cues. The existing relationship between Aven and Casimir gives a
real, not scripted, story consequence: "Casimir Halloway declined Aven Briggs's
invitation to talk. The reply may indicate a mismatch in attitudes, but does not
establish how the other person feels." Aven's PAD pleasure is negative after the
rejection and the learned social preference in later decisions has changed.
No invitation leads to a claimed physical meeting. The sixth invitation resumes
normally when time advances in a fresh process, verified on a disposable branch.

## Verification

`results.json` contains exact logical digests, summary, action receipts and test
names; `test.log` records the full passed suite. To retest from the previous saved
archive, extract its `campaign.db` into a separate directory and run:

```sh
python test_story.py --sources /path/to/src --base /path/to/prior/campaign.db --db campaign.db --results recheck.json
```

To reproduce the new continuation from the precise parent:

```sh
python story.py --sources /path/to/src --db replay.db install --base /path/to/prior/campaign.db
python story.py --sources /path/to/src --db replay.db run --count 100 --prefix story
python story.py --sources /path/to/src --db replay.db verify
```

Tests cover native directional consequences, provenance/access, private view
isolation, actual emotions, later scores, story lifecycle, repeat delivery and
idempotency, exact rollback, crash recovery, native cancellation, save/reload,
prior work ledger retention, clock and SQLite integrity. All isolated branches
are discarded; only the real autonomous continuation is delivered.

## Remaining scope and limitations

- This is a two-NPC scheduled vertical slice, with a derived pattern scan across
  all active native characters. Other characters respond through native simulation,
  but they are not all on the Aevum activity roster. One invitation per directed
  pair and one pending invitation per initiator are simplified policies; no repeated
  negotiations, actual meetings, third-party reply transmission, or player-camera
  exposure have been implemented. The narrator uses the native template, not LLM
  prose or a separate GM making authoritative events.
- Talktown recognizes dramatic situations; the simulator actually creates them.
  Not all recognizers have canonical live qualifying cases. The neutral emotion
  defaults and relationship thresholds are explicit adapter calibrations.
- Both NPCs still have zero personal coin and food, hunger at 100, and eight
  allocated raw units remain exhausted; no new raw supplies, cash, or meals were
  fabricated. The native employer retains 28 coin and 6.308 finished grain units;
  escrow stays at zero. The previous economic chain cannot repeat without native
  input renewal. Native agriculture or another true supply process plus actual
  Questless market demand should be the next integration priority. A starvation
  consequence/recovery chain is not yet demonstrated.
- Fourteen S/A projects have exercised selected components over successive
  connected milestones (Caerness, Aevum, Maxim, One Sim, PopSim, Emergent RPG,
  BAKERRRR, Age of Scribes, Questless, Loom, Brileta, Autonomous World, Adventure,
  Talktown). That does not imply full upstream feature coverage. Voidnodes, Aeon,
  Genesis, Playing God and Ethosutra still require their novel, nonredundant
  mechanics to be integrated and tested against this same state. Avoid redundant
  simulation subsystems and never replace canonical truth with a second store.