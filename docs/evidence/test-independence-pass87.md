# Pass 87: test independence

Routine CI runs on a checkout containing neither migration nor finished-migration.
The runtime remains 12 Python modules. The 32 reviewed verification drivers
are under tests/scenarios; they are test orchestration, not runtime modules.

- Reservation tests independently assert the action envelopes, projected state,
  rejected conflicts and unchanged SQL state.
- Restore tests check the SQL snapshot size, fulfilled contract, balances,
  unique next ID, no active contract and fresh-process invariants.
- The rumor and spatial-worker tests assert explicit results and negative cases
  without invoking their original implementations.
- Registry and coverage checks validate the archive inventory. Library page
  metadata remains in docs/evidence/source-pages, not historical executable code.
- Runtime boundary checks enforce 12 modules and no imports from tests or migration.

## Archived evidence and separate reproduction

The original checkout is preserved at commit
`1e3127a0db0eeaf8e95409e1dd3940aa7e63073a`, tree
`adfb0a8f9e0a3b5b40d4eb8cfedb69bc81bfa51b`.
The inventory records original paths, byte lengths, SHA-256 and Git blob IDs.
To verify the actual original bytes (without executing any archived code):

```sh
git worktree add --detach ../rpg-world-pass86 1e3127a0db0eeaf8e95409e1dd3940aa7e63073a
python -m tests.archive_provenance ../rpg-world-pass86
```

Older evidence documents retain their historical paths. Refer to that immutable
checkout when following their original reproduction instructions. Opt-in native
replay still requires exact trusted source revisions and checkpoint fixtures;
some profiles use explicitly supplied isolated worker commands. No native
qualification or final retirement certification follows from synthetic tests.
The clean checkout is a proposed change on the consolidation PR, not a rewrite
of Git history.
