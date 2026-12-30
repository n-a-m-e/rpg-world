# Universal character simulation: milestone 1

## Authority and upstream constraint

Pinned Caerness b1185903d6a23cbe1ba49bb5755d1a42a762582a already reviews actors
in due-day/actor-ID order. Its `engine.simulation._review_actor` explicitly skips
autonomous decisions for the configured `player_state.player_actor_id`. The
integrated runtime leaves that camera unset; a character focus is an external
client concern, not simulation authority. Native reviews are still executed by
Caerness itself.

The existing specialist roster remains a calibrated vertical slice. It cannot
be expanded by blindly giving every actor an invented enterprise and human
need snapshot. Native actor profiles and native domain objects remain
authoritative. Native and specialist scheduling currently lack unified activity
ownership: native reviews may still produce actions while the integrated
specialist scheduler is active. The next milestone must resolve that overlap.

## Instruction contract

`sched_instructions` references native actor identities instead of the fixture
roster. Records are relational and versioned, with activation and optional
expiry ticks, priority, cancellation, and distinct native-decision or specialist
action consumption receipts. Supported kinds are one-time selection (`once`),
repeated preference (`prefer`), and exact candidate exclusion (`avoid`).
Highest priority wins, then oldest issue tick, then lexical instruction ID.
An avoidance filters lower-priority requests; fallback hold/idle cannot be
excluded. Instructions never create a candidate. An ineligible request waits
until eligible or expiry. No wall-clock time or random draws are added.

Native action keys are prefixed with `native:`; discover them using
`native-choices --actor ID` (read-only). A request is handled at the character's
next native review, not immediately, and uses Caerness candidate generation,
audit, and mutation APIs. In the absence of a matching request/avoidance, native
selection is unchanged. Specialist choices continue using their existing
decision/receipt machinery and the same instruction table.

Example: `instruct rest-request --actor ID --choice native:hold:current_commitments --ticks 96 --priority 10`.
Use `--kind prefer` or `--kind avoid` for persistent behaviour, `--delay N`
for time-based activation, and `cancel-instruction ID --actor ID` to cancel.
These are action-key preferences/restrictions, not semantic goals or spatial
constraints. Exact location restrictions, urgent need interruption, completing
instructions only when a long-running activity genuinely finishes, and
integrating the legacy direct specialist choice interface remain future work.

## Next scheduling milestone

Use a fixed half-hour frontier (already authoritative) with persistent due
activity rows and deterministic actor-ID tie-breaking. Advance the clock once
per frontier; native day processes execute once on midnight. A discrete-event
optimization can skip empty intervals only once equivalent replay is proven.
Convert specialist operations to start/progress/finish handlers against their
native state, not a shim that suppresses synchronous clock updates. Preserve
native travel and craft due dates and avoid advancing their clocks twice.
Aevum currently owns only fixture mind snapshots; determine biological needs
from actual actor capabilities before enrolling other species. No claim of
universal concurrency, species support or a seven-day settlement constraint
is made by this milestone.
