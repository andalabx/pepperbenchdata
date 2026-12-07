#!/usr/bin/env python3
"""Check the fact layer's file and entry counts against counts.json.

The count check is a drift guard: adding, removing, or moving a record changes
a per-file count and fails the check until counts.json is refreshed
deliberately with `python3 check_counts.py --update`.

Usage: python3 check_counts.py [--update]
Exit code 1 on any drift.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
COUNTS = ROOT / "counts.json"


def actual_counts():
    per_file = {}
    for f in sorted(DATA.rglob("*.json")):
        rel = f.relative_to(ROOT).as_posix()
        try:
            doc = json.loads(f.read_text())
        except Exception as e:
            raise SystemExit(f"count check: invalid json in {rel}: {e}")
        per_file[rel] = len(doc.get("entries") or []) if isinstance(doc, dict) else 0
    return per_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--update",
        action="store_true",
        help="rewrite counts.json from the current data",
    )
    args = ap.parse_args()

    per_file = actual_counts()
    total = sum(per_file.values())

    if args.update:
        COUNTS.write_text(
            json.dumps(
                {"files": len(per_file), "entries": total, "per_file": per_file},
                indent=1,
            )
            + "\n"
        )
        print(f"count check: updated counts.json ({len(per_file)} files, {total} entries)")
        return 0

    if not COUNTS.exists():
        print(f"count check: no counts file at {COUNTS}")
        return 1

    expected = json.loads(COUNTS.read_text())
    expected_per = expected.get("per_file", {})
    problems = []

    for rel in sorted(set(per_file) - set(expected_per)):
        problems.append(f"unexpected file {rel} ({per_file[rel]} entries)")
    for rel in sorted(set(expected_per) - set(per_file)):
        problems.append(f"missing file {rel} (expected {expected_per[rel]} entries)")
    for rel in sorted(set(per_file) & set(expected_per)):
        if per_file[rel] != expected_per[rel]:
            problems.append(
                f"{rel}: {per_file[rel]} entries, expected {expected_per[rel]}"
            )
    if len(per_file) != expected.get("files"):
        problems.append(f"files: {len(per_file)}, expected {expected.get('files')}")
    if total != expected.get("entries"):
        problems.append(f"entries: {total}, expected {expected.get('entries')}")

    if problems:
        print(f"count check: {len(per_file)} files, {total} entries, {len(problems)} drift")
        for p in problems[:120]:
            print(f"  {p}")
        if len(problems) > 120:
            print(f"  ... {len(problems) - 120} more")
        print("\nIf this change is intentional, run: python3 check_counts.py --update")
        return 1

    print(f"count check: {len(per_file)} files, {total} entries, 0 drift")
    return 0


if __name__ == "__main__":
    sys.exit(main())
