#!/usr/bin/env bash
# Score one NER model on the last-week real feedback export (unlabeled).
#
# Prerequisite: convert the Mongo JSON export once:
#   python3 scripts/convert_feedback_mongo_json.py \
#     /path/to/feedback-last-weekk.json \
#     -o eval-data/feedback_last_week_eval.ndjson
#
# Usage:
#   ./scripts/run-feedback-last-week-eval.sh gliner
#   ./scripts/run-feedback-last-week-eval.sh gliner --threshold 0.7
#   ./scripts/run-feedback-last-week-eval.sh xlm-roberta-ner --threshold 0.5
#   ./scripts/run-feedback-last-week-eval.sh gliner4j --threshold 0.5
#   ./scripts/run-feedback-last-week-eval.sh gliner4j --threshold 0.5 --cleanup
#
# Extra args (except --out) are forwarded to scripts/predict_names.py.
# gliner4j skips Python and is scored by the same Java report writer.
# --cleanup runs scripts/apply_noise_cleanup.py on those spans (roles, pronouns,
# acronyms, companies, holidays). It does not apply the dictionary or the typo lists.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DATA="$ROOT/eval-data/feedback_last_week_eval.ndjson"
PRED_DIR="$ROOT/eval-data/predictions/feedback-last-week"
RESULTS_DIR="$ROOT/eval-results-feedback-last-week"
JAVA_COMMON=(--data="$DATA" --results-dir="$RESULTS_DIR" --unlabeled)

MODEL_ID="${1:-}"
if [[ -z "${MODEL_ID}" ]]; then
  echo "Usage: $0 <gliner|gliner4j|xlm-roberta-ner|spacy-xx|gliner-xlm> [options...]"
  exit 1
fi
shift

if [[ ! -f "$DATA" ]]; then
  echo "Missing $DATA"
  echo "Convert your export first:"
  echo "  python3 scripts/convert_feedback_mongo_json.py /path/to/feedback-last-weekk.json"
  exit 1
fi

mkdir -p "$PRED_DIR"

PRED_OUT="$PRED_DIR/${MODEL_ID}.jsonl"
PRED_ARGS=()
args=("$@")
i=0
while [[ $i -lt ${#args[@]} ]]; do
  a="${args[$i]}"
  if [[ "$a" == --out ]]; then
    i=$((i + 1))
    if [[ $i -lt ${#args[@]} ]]; then
      PRED_OUT="${args[$i]}"
    fi
  elif [[ "$a" == --out=* ]]; then
    PRED_OUT="${a#--out=}"
  elif [[ "$a" == --data || "$a" == --data=* || "$a" == --results-dir || "$a" == --results-dir=* || "$a" == --unlabeled ]]; then
    :
  else
    PRED_ARGS+=("$a")
  fi
  i=$((i + 1))
done

echo "============================================"
echo " Last-week feedback eval: ${MODEL_ID}"
echo "============================================"
echo "Data: $DATA ($(wc -l < "$DATA") comments)"
echo "Predictions: $PRED_OUT"
echo "Results: $RESULTS_DIR"
echo

if [[ "$MODEL_ID" == "gliner4j" ]]; then
  threshold="0.5"
  apply_cleanup=0
  java_extra=()
  i=0
  while [[ $i -lt ${#PRED_ARGS[@]} ]]; do
    a="${PRED_ARGS[$i]}"
    if [[ "$a" == --threshold ]]; then
      i=$((i + 1))
      threshold="${PRED_ARGS[$i]}"
    elif [[ "$a" == --threshold=* ]]; then
      threshold="${a#--threshold=}"
    elif [[ "$a" == --cleanup ]]; then
      apply_cleanup=1
    else
      java_extra+=("$a")
    fi
    i=$((i + 1))
  done
  if [[ "$apply_cleanup" == 1 ]]; then
    RAW_OUT="$PRED_DIR/gliner4j-raw.jsonl"
    CLEAN_OUT="$PRED_DIR/gliner4j-updated.jsonl"
    RUN_ID="gliner4j-updated"
    python3 - "$RESULTS_DIR/runs.json" "$threshold" "$RUN_ID" <<'PY'
import json, sys
path, threshold, run_id = sys.argv[1], sys.argv[2], sys.argv[3]
with open(path, encoding="utf-8") as f:
    doc = json.load(f)
doc["activeDatasetId"] = "feedback-last-week"
doc["activeRunId"] = run_id
dataset = next(d for d in doc["datasets"] if d["id"] == "feedback-last-week")
run = next((r for r in dataset["runs"] if r["id"] == run_id), None)
if run is None:
    run = {"id": run_id, "results": {}}
    dataset["runs"].append(run)
run["label"] = f"GLiNER4j {threshold} + updated cleanup"
run["notes"] = (
    "GLiNER4j ONNX (fastino/gliner2-privacy-filter-PII-multi, INT8), "
    f"person label, threshold {threshold}. "
    "Updated cleanup is scripts/cleanup drop_noise: roles, pronouns, nationalities, "
    "countries and cities, federal and provincial service names, company and product names, "
    "holidays, Government of Canada acronyms, and spans of 1-3 letters. "
    "The earlier GLiNER4j cleanup tab is unchanged. "
    "No ordinary-word dictionary and no typo lists."
)
run.setdefault("thresholds", {})[run_id] = f"{threshold} + updated cleanup"
run.setdefault("results", {})
with open(path, "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"Active last-week run -> {run_id} (threshold {threshold}, updated noise cleanup)")
PY
    dump_args=(--dump-predictions="$RAW_OUT" --dump-only)
    if ((${#java_extra[@]} > 0)); then
      ./scripts/run-name-eval.sh gliner4j \
        "${JAVA_COMMON[@]}" \
        "--gliner4j-threshold=${threshold}" \
        "${dump_args[@]}" \
        "${java_extra[@]}"
    else
      ./scripts/run-name-eval.sh gliner4j \
        "${JAVA_COMMON[@]}" \
        "--gliner4j-threshold=${threshold}" \
        "${dump_args[@]}"
    fi
    python3 scripts/apply_noise_cleanup.py "$RAW_OUT" "$CLEAN_OUT"
    ./scripts/run-name-eval.sh "$RUN_ID" "$CLEAN_OUT" "${JAVA_COMMON[@]}"
    exit 0
  fi
  python3 - "$RESULTS_DIR/runs.json" "$threshold" <<'PY'
import json, sys
path, threshold = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    doc = json.load(f)
doc["activeDatasetId"] = "feedback-last-week"
doc["activeRunId"] = "gliner4j"
dataset = next(d for d in doc["datasets"] if d["id"] == "feedback-last-week")
run = next((r for r in dataset["runs"] if r["id"] == "gliner4j"), None)
if run is None:
    run = {"id": "gliner4j", "results": {}}
    dataset["runs"].append(run)
run["label"] = f"GLiNER4j {threshold}"
run["notes"] = (
    "GLiNER4j ONNX (fastino/gliner2-privacy-filter-PII-multi, INT8), "
    f"person label, threshold {threshold}. No cleanup filters."
)
run.setdefault("thresholds", {})["gliner4j"] = threshold
run.setdefault("results", {})
with open(path, "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"Active last-week run -> gliner4j (threshold {threshold})")
PY
  if ((${#java_extra[@]} > 0)); then
    ./scripts/run-name-eval.sh gliner4j \
      "${JAVA_COMMON[@]}" \
      "--gliner4j-threshold=${threshold}" \
      "${java_extra[@]}"
  else
    ./scripts/run-name-eval.sh gliner4j \
      "${JAVA_COMMON[@]}" \
      "--gliner4j-threshold=${threshold}"
  fi
  exit 0
fi

python3 scripts/predict_names.py "$MODEL_ID" \
  --data "$DATA" \
  --out "$PRED_OUT" \
  "${PRED_ARGS[@]}"

./scripts/run-name-eval.sh "$MODEL_ID" "$PRED_OUT" "${JAVA_COMMON[@]}"