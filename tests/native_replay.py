"""Shared opt-in verification CLI; never write to the supplied checkpoints."""
import argparse
import json
import tempfile
from pathlib import Path

from rpg_world.state import backup


def verify_on_copies(argv, description, base_help, db_help, run_checks, *,
                     sort_keys=True, success_message=None):
    if not __debug__:
        raise RuntimeError("Native regression requires assertions enabled")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--sources', required=True)
    parser.add_argument('--base', required=True, help=base_help)
    parser.add_argument('--db', required=True, help=db_help)
    parser.add_argument('--results', required=True, help='JSON report path')
    args = parser.parse_args(argv)
    base, db, results = (Path(p).resolve() for p in (args.base, args.db, args.results))
    if not base.is_file() or not db.is_file():
        parser.error('Both input checkpoint files must exist')
    if base.samefile(db):
        parser.error('Parent and continuation must be distinct files')
    if results in (base, db) or (results.exists() and
                                  (results.samefile(base) or results.samefile(db))):
        parser.error('Report must not overwrite either input checkpoint')
    # Even the verifier and historical no-op retries use disposable copies.
    # The caller owns the inputs; native test branches must never mutate them.
    with tempfile.TemporaryDirectory(prefix='rpg-native-replay-') as tmp:
        parent = Path(tmp) / 'parent.db'
        continuation = Path(tmp) / 'continuation.db'
        backup(base, parent)
        backup(db, continuation)
        report = run_checks(argparse.Namespace(
            sources=args.sources, base=str(parent), db=str(continuation)))
    results.write_text(json.dumps(report, indent=2, sort_keys=sort_keys))
    message = (success_message(report) if success_message is not None
               else f"ALL {report['passed']} CHECKS PASSED")
    print(message, flush=True)

