# RPG World

The goal is the smallest maintainable repository that delivers the fullest possible simulation.

Python-only integration of Caerness and specialist RPG engines. GitHub Actions and offline ChatGPT gameplay share one headless runtime. All 32 consolidation candidates were reviewed through pass 86; exact pinned-native campaign qualification remains pending.

- `rpg_world/`: 12 canonical runtime Python files.
- `configuration/`: engine registry and pinned dependency inputs.
- `tests/`: routine tests and independent opt-in native verification scenarios.
- `docs/`: architecture, provenance and consolidation evidence.
- `.github/workflows/`: active CI only.

Routine verification runs from a clean checkout without migration scripts, historical campaign databases or upstream checkouts:

```sh
python -m pip install --only-binary=:all: --no-deps -r configuration/locks/routine-tests.txt
python -m unittest discover -s tests -v
```

Historical implementation bytes remain available at [pass-86 commit 1e3127a](https://github.com/n-a-m-e/rpg-world/tree/1e3127a0db0eeaf8e95409e1dd3940aa7e63073a).
See [archive and verification boundary](docs/evidence/test-independence-pass87.md) for the separate archival check. Passing routine tests does not qualify native engines or certify that every historical scenario behaves identically with real sources.

See [AGENTS.md](AGENTS.md), [runtime consolidation progress](docs/evidence/runtime-consolidation-progress.json), [runtime documentation](rpg_world/README.md) and [integration plan](docs/integration.md).
