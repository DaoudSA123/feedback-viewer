#!/usr/bin/env python3
"""Convert synthetic non-Latin v2 CSV into eval NDJSON for NameRedactionBaselineEval."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


def convert(src: Path, dst: Path) -> int:
    with src.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    out_lines: list[str] = []
    for row in rows:
        text = row["text"]
        lang = row["language"]
        spans_raw = json.loads(row["spans_json"] or "[]")
        spans = []
        names = []
        for s in spans_raw:
            start = int(s.get("start_utf16", s["start"]))
            end = int(s.get("end_utf16", s["end"]))
            cp_start = int(s["start"])
            cp_end = int(s["end"])
            if text[cp_start:cp_end] != s.get("text", ""):
                raise SystemExit(f"Bad span text for {row['record_id']}: {s}")
            if start != cp_start or end != cp_end:
                raise SystemExit(
                    f"UTF-16 offset mismatch for {row['record_id']}: "
                    f"cp={cp_start}:{cp_end} utf16={start}:{end}. "
                    "Extend converter to map code-point → UTF-16 before using Java scoring."
                )
            spans.append(
                {
                    "start": start,
                    "end": end,
                    "text": s["text"],
                    "type": s.get("type", "PERSON"),
                }
            )
            names.append({"text": s["text"], "start": start, "end": end})

        should = row["should_redact"]
        tags = [row["split"], should, row["format_variant"], row["context_type"]]
        if row.get("script"):
            tags.append(row["script"])
        if row.get("has_emoji") == "yes":
            tags.append("emoji")
        notes = (row.get("notes") or "").strip()

        url = (
            "https://www.canada.ca/fr/services/prestations/essai-noms-synthetiques.html"
            if lang == "fr"
            else "https://www.canada.ca/en/services/benefits/synthetic-pi-name-test.html"
        )
        opposite = (
            "https://www.canada.ca/en/services/benefits/synthetic-pi-name-test.html"
            if lang == "fr"
            else "https://www.canada.ca/fr/services/prestations/essai-noms-synthetiques.html"
        )

        pi = {
            "recordId": row["record_id"],
            "split": row["split"],
            "shouldRedact": should,
            "label": row["label"],
            "originGroup": row.get("script") or "",
            "formatVariant": row["format_variant"],
            "contextType": row["context_type"],
            "structureTags": [],
            "names": names,
            "spans": spans,
            "script": row.get("script") or "",
            "hasEmoji": row.get("has_emoji") == "yes",
        }
        if notes:
            pi["notes"] = notes

        doc = {
            "_id": row["record_id"],
            "url": url,
            "urlEntries": len(rows),
            "problemDetails": text,
            "language": lang,
            "problemDate": "2026-11-05",
            "timeStamp": "2026-11-05T12:00:00Z",
            "title": "Synthetic PI name test v2 (non-Latin)",
            "dataOrigin": "Synthetic PI test v2 non-Latin",
            "tags": tags,
            "processed": "true",
            "airTableSync": "false",
            "personalInfoProcessed": "false",
            "autoTagProcessed": "false",
            "processedDate": "2026-11-05",
            "institution": "ESDC / EDSC",
            "theme": "benefits",
            "section": "msca",
            "oppositeLang": opposite,
            "deviceType": "Desktop",
            "browser": "Chrome",
            "piTest": pi,
        }
        out_lines.append(json.dumps(doc, ensure_ascii=False))

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(out_lines)} rows -> {dst}")
    return len(out_lines)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--src",
        type=Path,
        required=True,
        help="Path to synthetic_names_v2_non_latin.csv",
    )
    parser.add_argument(
        "--dst",
        type=Path,
        default=root / "eval-data" / "synthetic_names_v2_non_latin.ndjson",
        help="Output NDJSON path",
    )
    args = parser.parse_args()
    if not args.src.exists():
        print(f"Missing CSV: {args.src}", file=sys.stderr)
        return 1
    convert(args.src.resolve(), args.dst.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
