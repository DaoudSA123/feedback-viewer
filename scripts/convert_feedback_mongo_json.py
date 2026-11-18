#!/usr/bin/env python3
"""Convert a MongoDB-style feedback JSON array export into eval NDJSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

UNLABELED_PI = {"split": "", "shouldRedact": "", "spans": []}


def normalize_id(raw) -> str:
    if isinstance(raw, str):
        return raw
    if isinstance(raw, dict) and "$oid" in raw:
        return str(raw["$oid"])
    raise SystemExit(f"Unsupported _id shape: {raw!r}")


def convert(src: Path, dst: Path, *, id_prefix: str = "") -> int:
    with src.open(encoding="utf-8") as f:
        rows = json.load(f)
    if not isinstance(rows, list):
        raise SystemExit("Expected a JSON array at the top level")

    dst.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with dst.open("w", encoding="utf-8") as out:
        for i, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                continue
            text = (row.get("problemDetails") or "").strip()
            if not text:
                continue
            raw_id = row.get("_id")
            if raw_id is None or raw_id == "":
                doc_id = f"{id_prefix}FB-{i:05d}"
            else:
                oid = normalize_id(raw_id)
                doc_id = f"{id_prefix}{oid}" if id_prefix else oid
            doc = {
                "_id": doc_id,
                "problemDetails": row.get("problemDetails", ""),
                "language": row.get("language") or "",
                "piTest": row.get("piTest") if isinstance(row.get("piTest"), dict) else UNLABELED_PI,
            }
            out.write(json.dumps(doc, ensure_ascii=False) + "\n")
            written += 1

    print(f"Wrote {written} comments to {dst}")
    return written


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "src",
        type=Path,
        help="MongoDB JSON array export (e.g. feedback-last-week.json)",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=root / "eval-data" / "feedback_last_week_eval.ndjson",
        help="Output NDJSON path",
    )
    parser.add_argument(
        "--id-prefix",
        default="",
        help="Optional prefix for _id (e.g. LW-)",
    )
    args = parser.parse_args()
    if not args.src.exists():
        print(f"Missing input: {args.src}", file=sys.stderr)
        return 1
    convert(args.src.resolve(), args.out.resolve(), id_prefix=args.id_prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())