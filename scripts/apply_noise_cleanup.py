#!/usr/bin/env python3
"""Apply the role, pronoun, service-name, company, holiday, and acronym cleanup to a predictions jsonl.

Uses scripts/cleanup/noise_filter.py (drop_noise), which also drops pronouns.
Skips the ordinary-word dictionary and the one-edit typo lists.

Usage:
  python3 scripts/apply_noise_cleanup.py raw.jsonl cleaned.jsonl
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path


def _load_drop_noise():
    """Load the noise filter with typo expansion turned off."""
    root = Path(__file__).resolve().parent / "cleanup"
    pkg = types.ModuleType("cleanup")
    pkg.__path__ = [str(root)]
    sys.modules["cleanup"] = pkg

    def load(name: str, filename: str):
        spec = importlib.util.spec_from_file_location(name, root / filename)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    typos = load("cleanup.typos", "typos.py")
    typos.add_typos = lambda *args, **kwargs: None
    load("cleanup.pronoun_filter", "pronoun_filter.py")
    noise = load("cleanup.noise_filter", "noise_filter.py")
    return noise.drop_noise


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 scripts/apply_noise_cleanup.py raw.jsonl cleaned.jsonl")
    src, dest = Path(sys.argv[1]), Path(sys.argv[2])
    drop_noise = _load_drop_noise()
    kept_before = 0
    kept_after = 0
    comments = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with src.open(encoding="utf-8") as inp, dest.open("w", encoding="utf-8") as out:
        for line in inp:
            if not line.strip():
                continue
            row = json.loads(line)
            spans = row.get("spans") or []
            kept_before += len(spans)
            if not row.get("error"):
                row["spans"] = drop_noise(spans)
            kept_after += len(row.get("spans") or [])
            comments += 1
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(
        f"Cleanup (roles, pronouns, service names, companies, holidays, acronyms; no dictionary, no typos): "
        f"{kept_before} spans -> {kept_after} spans across {comments} comments"
    )
    print(f"Wrote {dest}")


if __name__ == "__main__":
    main()
