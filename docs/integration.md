# Integration sequence

Recover prior integration archive before replacing existing work. Verify upstream URLs, licences, immutable revisions and Python dependencies. Start with Caerness upstream tests, then shared SQLite state and adapters.

The [recovered artifact catalog](evidence/recovered-artifact-catalog.json)
indexes historical Library filenames, byte sizes and recorded creation
timestamps, with their original page and record position. See
[artifact inventory evidence](evidence/artifact-inventory-migration.md)
for the inventory boundaries and exact snapshot checks. It is not a
live Library listing, an upstream revision lock or proof that any
referenced archive has been fully recovered or implemented.

The engine registry separates `historical_revision` (recovered archive-filename evidence) from `revision` (the configured upstream candidate). Historical filename evidence alone does not verify repository identity or archive content and must not enable execution. The original revision map is preserved in `finished-migration/historical-revisions.json`.

The checksum manifest for the implementation recovered from
`unified-social-information-campaign.zip` is preserved in
`configuration/implementation-checksums.json`. All nine SHA-256 entries are
checked by routine CI against the exact recovered originals in
`migration/recovered/` or `finished-migration/recovered/`, with missing,
changed or duplicated originals rejected. Do not regenerate these checksums
for the reorganised runtime; they establish original-source integrity, not
behavioural equivalence or qualification. The original manifest is archived at
`finished-migration/implementation-checksums.json`.

1. Economic needs and quests: Caerness, Questless, Aevum, PopSim, Aeon.
2. Character learning: One Sim, Maxim, Ethosutra.
3. Information propagation: Age of Scribes, One Sim, Aevum.
4. Discovery: Genesis, Adventure.
5. Exploration: Autonomous World, BAKERRRR, Brileta, Emergent RPG Engine, Loom, Aeon.
6. Regional consequences: Voidnodes, Questless, Ethosutra.

Talktown and Playing God remain optional. Every loop requires success/failure paths, persistent consequences, subsequent autonomous decisions, reload, idempotency and shared-state integrity. Use actual upstream functionality, not replacement mock engines. Run short and long seeded simulations and compare independent replay outputs. Final delivery: offline Python bundle with locked dependencies, headless structured input/output and portable SQLite checkpoints; test inside ChatGPT separately. All milestones currently unverified.
