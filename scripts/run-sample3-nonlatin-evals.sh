#!/usr/bin/env bash
# Evaluate models against Sample 3 — synthetic non-Latin names v2
# (Arabic, Chinese, Japanese, Korean, Inuktitut syllabics).
#
# Results are written to eval-results-nonlatin/ (separate from Sample 1/2).
#
# Usage:
#   ./scripts/run-sample3-nonlatin-evals.sh
#   ./scripts/run-sample3-nonlatin-evals.sh --quick   # first experiment config only

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DATA="$ROOT/eval-data/synthetic_names_v2_non_latin.ndjson"
PRED_DIR="$ROOT/eval-data/predictions/sample3-nonlatin"
RESULTS_DIR="$ROOT/eval-results-nonlatin"
RUNS_JSON="$RESULTS_DIR/runs.json"
JAVA_COMMON=(--data="$DATA" --results-dir="$RESULTS_DIR")
QUICK=0
if [[ "${1:-}" == "--quick" ]]; then
  QUICK=1
fi

mkdir -p "$PRED_DIR" "$RESULTS_DIR"

if [[ ! -f "$DATA" ]]; then
  echo "Missing labeled data: $DATA" >&2
  echo "Convert the CSV first (see scripts/convert_synthetic_v2_csv.py)." >&2
  exit 1
fi

if [[ ! -f "$RUNS_JSON" ]]; then
  echo "Missing $RUNS_JSON — recreate the empty Sample 3 results folder first." >&2
  exit 1
fi

set_active_run() {
  local run_id="$1"
  python3 - "$RUNS_JSON" "$run_id" <<'PY'
import json, sys
path, run_id = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    doc = json.load(f)
doc["activeDatasetId"] = "synthetic-v2-non-latin"
doc["activeRunId"] = run_id
datasets = doc.setdefault("datasets", [])
found = None
for d in datasets:
    if isinstance(d, dict) and d.get("id") == "synthetic-v2-non-latin":
        found = d
        break
if found is None:
    found = {
        "id": "synthetic-v2-non-latin",
        "label": "Sample 3 — Synthetic non-Latin v2",
        "notes": "Labeled synthetic names in Arabic, Chinese, Japanese, Korean, Inuktitut (520 comments).",
        "runs": [],
    }
    datasets.append(found)
runs = found.setdefault("runs", [])
if not any(isinstance(r, dict) and r.get("id") == run_id for r in runs):
    runs.append({"id": run_id, "label": run_id, "notes": "", "thresholds": {}, "results": {}})
with open(path, "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"Active Sample 3 run -> {run_id}")
PY
}

run_gliner() {
  local threshold="$1"
  local tag="$2"
  local out="$PRED_DIR/gliner-t${tag}.jsonl"
  echo
  echo "======== GLiNER threshold=${threshold} ========"
  python3 scripts/predict_names.py gliner \
    --data "$DATA" \
    --out "$out" \
    --threshold "$threshold"
  ./scripts/run-name-eval.sh gliner "$out" "${JAVA_COMMON[@]}"
}

run_opennlp() {
  local threshold="$1"
  echo
  echo "======== OpenNLP threshold=${threshold} ========"
  ./scripts/run-name-eval.sh opennlp \
    "${JAVA_COMMON[@]}" \
    --opennlp-threshold="$threshold"
}

run_external_no_threshold() {
  local model="$1"
  local out="$PRED_DIR/${model}.jsonl"
  echo
  echo "======== ${model} (no threshold) ========"
  python3 scripts/predict_names.py "$model" --data "$DATA" --out "$out"
  ./scripts/run-name-eval.sh "$model" "$out" "${JAVA_COMMON[@]}"
}

run_xlm() {
  local threshold="$1"
  local tag="$2"
  local out="$PRED_DIR/xlm-roberta-ner-t${tag}.jsonl"
  echo
  echo "======== XLM-RoBERTa threshold=${threshold} ========"
  python3 scripts/predict_names.py xlm-roberta-ner \
    --data "$DATA" \
    --out "$out" \
    --threshold "$threshold"
  ./scripts/run-name-eval.sh xlm-roberta-ner "$out" "${JAVA_COMMON[@]}"
}

echo "============================================"
echo " Sample 3 — non-Latin synthetic v2"
echo " Data: $DATA"
echo " Results: $RESULTS_DIR"
echo "============================================"

# 1) Original run — GLiNER 0.5, OpenNLP none, XLM-RoBERTa, spaCy
set_active_run "original"
run_gliner 0.5 0.5
run_opennlp 0.0
run_external_no_threshold xlm-roberta-ner
run_external_no_threshold spacy-xx

if [[ "$QUICK" -eq 1 ]]; then
  echo
  echo "Quick mode done. Open: $RESULTS_DIR/index.html"
  exit 0
fi

# 2) Threshold 0.7
set_active_run "threshold-0.7"
run_gliner 0.7 0.7
run_xlm 0.7 0.7
run_opennlp 0.7

# 3) GLiNER 0.6 / OpenNLP 0.5 / XLM 0.6
set_active_run "gliner-0.6-opennlp-0.5"
run_gliner 0.6 0.6
run_xlm 0.6 0.6
run_opennlp 0.5

# 4) GLiNER 0.55 / OpenNLP 0.3 / XLM 0.55
set_active_run "gliner-0.55-opennlp-0.3"
run_gliner 0.55 0.55
run_xlm 0.55 0.55
run_opennlp 0.3

# 5) GLiNER 0.4 / OpenNLP 0.2 / XLM 0.4
set_active_run "gliner-0.4-opennlp-0.2"
run_gliner 0.4 0.4
run_xlm 0.4 0.4
run_opennlp 0.2

echo
echo "Sample 3 suite finished. Open: $RESULTS_DIR/index.html"
