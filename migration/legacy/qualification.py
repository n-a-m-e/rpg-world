"""Validate upstream suite evidence independently of upstream exit status."""
import json
from pathlib import Path

def qualify(report, expected):
    expected = set(expected)
    if not expected:
        raise ValueError("No expected tests")
    rows = Path(report).read_text().splitlines()
    if not rows or not rows[-1].startswith("TOTAL "):
        raise ValueError("Incomplete report")
    seen = {}
    for line in rows[:-1]:
        row = json.loads(line)
        name = row["test"]
        if name in seen:
            raise ValueError("Duplicate test: " + name)
        seen[name] = row["status"]
    if set(seen) != expected or any(s != "PASS" for s in seen.values()):
        raise ValueError("Missing, unexpected or unsuccessful tests")
    if json.loads(rows[-1][6:]) != {"PASS": len(expected)}:
        raise ValueError("Inconsistent totals")
    return len(seen)
