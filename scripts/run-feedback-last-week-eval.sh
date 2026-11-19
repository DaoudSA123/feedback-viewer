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
#
# Extra args (except --out) are forwarded to scripts/predict_names.py.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DATA="$ROOT/eval-data/feedback_last_week_eval.ndjson"
PRED_DIR="$ROOT/eval-data/predictions/feedback-last-week"
RESULTS_DIR="$ROOT/eval-results-feedback-last-week"
JAVA_COMMON=(--data="$DATA" --results-dir="$RESULTS_DIR" --unlabeled)

MODEL_ID="${1:-}"
if [[ -z "${MODEL_ID}" ]]; then
  echo "Usage: $0 <gliner|xlm-roberta-ner|spacy-xx|gliner-xlm> [predict_names.py options...]"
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

python3 scripts/predict_names.py "$MODEL_ID" \
  --data "$DATA" \
  --out "$PRED_OUT" \
  "${PRED_ARGS[@]}"

./scripts/run-name-eval.sh "$MODEL_ID" "$PRED_OUT" "${JAVA_COMMON[@]}"