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

See [development policy](AGENTS.md), [runtime documentation](rpg_world/README.md), and [integration plan](docs/integration.md).
