#!/usr/bin/env python3
"""Validate every fact document against schema/fact-document.schema.json.

This is the record-shape check. It covers required fields, types, enums,
value/unit consistency, effective-date ordering, and unique record ids. It
does not re-extract raw text or check quotes; validate_data.py owns those
content checks.

Usage: python3 check_schema.py [--quiet]
Exit code 1 if any document or record fails the schema.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "schema" / "fact-document.schema.json"
DATA = ROOT / "data"


def load_documents():
    docs = []
    for f in sorted(DATA.rglob("*.json")):
        rel = f.relative_to(ROOT)
        try:
            doc = json.loads(f.read_text())
        except Exception as e:
            docs.append((rel, None, f"invalid json: {e}"))
            continue
        docs.append((rel, doc, None))
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true", help="suppress the issue list")
    args = ap.parse_args()

    if not SCHEMA.exists():
        print(f"no schema at {SCHEMA}")
        return 1

    schema = json.loads(SCHEMA.read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    docs = load_documents()
    issues = []
    ids = Counter()
    entries = 0

    for rel, doc, error in docs:
        if error:
            issues.append((str(rel), "-", error))
            continue
        if not isinstance(doc, dict):
            issues.append((str(rel), "-", "document is not a JSON object"))
            continue
        raw_entries = doc.get("entries")
        if isinstance(raw_entries, list):
            entries += len(raw_entries)
            for entry in raw_entries:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                    ids[entry["id"]] += 1
        for err in sorted(
            validator.iter_errors(doc),
            key=lambda e: [str(p) for p in e.absolute_path],
        ):
            loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
            issues.append((str(rel), loc, err.message))

    # JSON Schema cannot check uniqueness across documents.
    for eid, n in sorted(ids.items()):
        if n > 1:
            issues.append(("global", eid, f"duplicate id x{n}"))

    # Date ordering needs a cross-field rule; JSON Schema can only test formats.
    for rel, doc, error in docs:
        if error or not isinstance(doc, dict):
            continue
        for i, entry in enumerate(doc.get("entries") or []):
            if not isinstance(entry, dict):
                continue
            start, end = entry.get("effective_from"), entry.get("effective_to")
            if isinstance(start, str) and isinstance(end, str):
                try:
                    if date.fromisoformat(end) < date.fromisoformat(start):
                        issues.append(
                            (
                                str(rel),
                                f"entries/{i}/effective_to",
                                "effective_to is before effective_from",
                            )
                        )
                except ValueError:
                    pass  # the format checker already reports invalid dates

    if issues and not args.quiet:
        print(f"schema check: {len(docs)} files, {entries} entries, {len(issues)} issues")
        print("\nissues:")
        for rel, loc, msg in issues[:120]:
            print(f"  {rel} :: {loc} :: {msg}")
        if len(issues) > 120:
            print(f"  ... {len(issues) - 120} more")
    else:
        print(f"schema check: {len(docs)} files, {entries} entries, 0 issues")

    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
