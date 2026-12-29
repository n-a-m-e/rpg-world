"""Opt-in byte verification of a separate pass-86 checkout; never execute it."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / 'docs/evidence/archived-tree-pass86.json'


def record(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                git_blob=hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest())


def verify_archive(checkout, files):
    checkout = Path(checkout).resolve(strict=True)
    actual = {}
    for directory in ('migration', 'finished-migration'):
        for p in (checkout / directory).rglob('*'):
            if not p.is_file() or '__pycache__' in p.parts:
                continue
            relative = p.relative_to(checkout).as_posix()
            if relative.startswith('migration/consolidated/'):
                continue
            actual[relative] = p
    missing = set(files) - set(actual)
    extra = set(actual) - set(files)
    if missing or extra:
        raise ValueError(f'Archive inventory mismatch: missing={sorted(missing)}, extra={sorted(extra)}')
    for path, entry in files.items():
        if record(actual[path].read_bytes()) != entry:
            raise ValueError(f'Archive file changed: {path}')
    return len(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    inventory = json.loads(INVENTORY.read_text())
    print(f'Verified {verify_archive(args.checkout, inventory["files"])} archived files; native qualification remains outstanding.')


if __name__ == '__main__':
    main()
