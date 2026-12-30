# RPG World

Python-only integration of Caerness and specialist RPG engines using a shared headless runtime. The objective is the smallest maintainable repository that delivers the fullest possible simulation.

- `rpg_world/`: 12 canonical runtime Python files.
- `configuration/`: engine registry and dependency locks.
- `tests/`: routine tests and opt-in native verification scenarios.
- `docs/`: current architecture and qualification instructions.
- `.github/workflows/`: CI.

Routine verification on Python 3.12:

```sh
python -m pip install --only-binary=:all: --no-deps -r configuration/locks/routine-tests.txt
python -m unittest discover -s tests -v
```

Routine tests require no external campaign databases or upstream checkouts. Native integration qualification requires reviewed upstream revisions and trusted checkpoints and is not established by routine CI.

The runtime targets the current schema; older integration save formats are not supported. Layer installation validates the actual supplied parent and records its checksum rather than requiring archived campaign hashes.

See [development policy](AGENTS.md) and the [runtime and integration guide](docs/runtime-and-integration.md).

Verification scenario drivers are test-only orchestration and are not imported by the autonomous runtime. Opt-in native replay requires supplied reviewed sources and trusted checkpoint fixtures; some profiles require an explicit isolated worker. Routine CI does not certify those native integrations.
