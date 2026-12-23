# Historical artifact inventory migration

Reviewed the largest remaining file at Git head
`f6fbda2ef652be62f72326e98d2a106263f026e4`:
`migration/library-inventory-page-1.json` (13,293 bytes).
Its basename was unique in the repository; there were no other old
same-name copies to diff. The original Git blob is
`ec0df3bf7c3621a99edb5680387831cfd574ee2f`, SHA-256
`48d1fd5f92e2ceb3e5bdaa2ee8643c162f06084b196a966fa0953fce272b8e05`.

This file is a historical metadata snapshot rather than a script. Each
entry contains exactly a filename, size in bytes and creation timestamp;
the page also records `complete: false`. It has no executable behavior.
The 100 entries identify prior campaign archives and smaller integration
experiments, including distinct renamed artifacts. None are assumed to
have identical content simply because their names or sizes resemble
one another.

Reviewed and diffed the two companion pages as well, to avoid fragmenting
the active inventory. They have the same schema and incomplete marker
but disjoint exact filenames:

| Original page | Records | Git blob |
| --- | ---: | --- |
| 1 | 100 | `ec0df3bf7c3621a99edb5680387831cfd574ee2f` |
| 2 | 54 | `5e9819db5e721426c0ada4c7a2c2af50a6fc6ed2` |
| 3 | 29 | `88ea91c72bc139d39f9b3fed1c71843d1da6684a` |
| Total | 183 | |

The full pairwise text diffs of the three distinct pages showed no
shared exact filenames; every record is retained. There are 23
`Caerness-unified-…` / `unified-…` size-matched name pairs (19 on
page 1 and four on page 2). Their creation timestamps and exact names
are retained independently rather than deduplicated: metadata alone
cannot establish byte identity.

## Canonical catalog

[recovered-artifact-catalog.json](recovered-artifact-catalog.json)
is a searchable, filename-keyed catalog of all 183 recorded artifacts.
It retains each record's size and exact timestamp, original page and
one-based position; the page metadata records counts, incomplete
flags, verified Git blob IDs and SHA-256 of the original snapshots.
The original snapshots can be reconstructed in exact recorded order.
The original bytes remain in the repository and their hashes are
verified by `tests/test_artifact_catalog.py`, which locates each
snapshot in exactly one of migration or finished-migration. Routine
tests also reject changed metadata, dropped records, false
completeness, and missing, changed or duplicate original snapshots.
The historical library listing remains incomplete.

Only the selected basename is retired in this increment:
`finished-migration/library-inventory-page-1.json` preserves the
original bytes unchanged. Pages 2 and 3 have different filenames and
remain in migration for their own archival review, but their metadata
is already represented losslessly in the catalog.

No Library refresh, binary archive download or gameplay runtime change
was needed to migrate this metadata. The catalog does not assert that
the referenced 183 artifacts are available now, that their binary
contents match, or that their individual functionality is implemented.
It is recovery provenance, not executable configuration, a complete
listing, or independent qualification evidence.

Verification: fetched the exact three Git blobs and validated their
Git hashes; compared all 183 entries and reconstructed each page in
order; ran `python -S -m unittest discover -s tests -q` (**37/37**).
