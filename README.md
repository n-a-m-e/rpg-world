# RPG World

The goal is the smallest maintainable repository that delivers the fullest possible simulation.

Python-only integration of Caerness and specialist RPG engines. GitHub Actions and offline ChatGPT gameplay share one headless runtime. All 32 consolidation candidates were individually reviewed through pass 86; exact pinned-native campaign qualification remains pending.

- `rpg_world/`: 12 canonical runtime Python files.
- `configuration/`: engine registry and pinned dependency inputs.
- `tests/`: routine and opt-in native regression checks.
- `docs/`: architecture, provenance and consolidation evidence.
- `migration/consolidated/`: 32 historical scenario and qualification drivers, exercised by verification tests rather than the autonomous runtime.
- `migration/` and `finished-migration/`: historical implementations and evidence retained for reproducibility and checksum validation until retirement is qualified.
- `.github/workflows/`: active CI only.

Routine verification on Python 3.12:

```sh
python -m pip install --only-binary=:all: --no-deps -r configuration/locks/routine-tests.txt
python -m unittest discover -s tests -v
```

See [AGENTS.md](AGENTS.md), [runtime consolidation progress](docs/evidence/runtime-consolidation-progress.json), [runtime documentation](rpg_world/README.md) and [integration plan](docs/integration.md). Passing routine tests does not qualify native engines or authorize removal of historical sources.
