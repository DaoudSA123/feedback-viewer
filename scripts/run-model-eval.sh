#!/usr/bin/env bash
# One-command evaluate for an external single model:
#   1) create guesses with Python
#   2) score those guesses with the same Java report writer used for OpenNLP
#
# Usage:
#   ./scripts/run-model-eval.sh gliner
#   ./scripts/run-model-eval.sh gliner --threshold 0.7
#   ./scripts/run-model-eval.sh xlm-roberta-ner
#   ./scripts/run-model-eval.sh xlm-roberta-ner --threshold 0.8
#   ./scripts/run-model-eval.sh spacy-xx
#   ./scripts/run-model-eval.sh gliner-xlm --merge-gliner ... --merge-xlm ...
#
# Extra args after the model id are forwarded to scripts/predict_names.py
# (e.g. --threshold, --data, --out, --merge-gliner, --merge-xlm).
#
# For the original OpenNLP baseline, use:
#   ./scripts/run-name-eval.sh opennlp

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

MODEL_ID="${1:-}"
if [[ -z "${MODEL_ID}" ]]; then
  echo "Usage: ./scripts/run-model-eval.sh <gliner|xlm-roberta-ner|spacy-xx|gliner-xlm> [--threshold N] ..."
  exit 1
fi
shift

case "${MODEL_ID}" in
  gliner|xlm-roberta-ner|spacy-xx|gliner-xlm) ;;
  opennlp)
    echo "For OpenNLP, run: ./scripts/run-name-eval.sh opennlp"
    exit 1
    ;;
  *)
    echo "Unknown model nickname: ${MODEL_ID}"
    echo "Supported: gliner, xlm-roberta-ner, spacy-xx, gliner-xlm"
    exit 1
    ;;
esac

# Forward dataset / prediction / results-dir paths to the Java scorer.
# predict_names.py accepts "--data PATH" / "--out PATH"; the Java eval wants "--data=PATH"
# (and optional "--results-dir=...") plus an optional predictions path as the 2nd positional.
JAVA_EXTRA=()
PRED_OUT=""
args=("$@")
i=0
while [[ $i -lt ${#args[@]} ]]; do
  a="${args[$i]}"
  if [[ "$a" == --data=* || "$a" == --results-dir=* ]]; then
    JAVA_EXTRA+=("$a")
  elif [[ "$a" == --data && $((i + 1)) -lt ${#args[@]} ]]; then
    i=$((i + 1))
    JAVA_EXTRA+=("--data=${args[$i]}")
  elif [[ "$a" == --results-dir && $((i + 1)) -lt ${#args[@]} ]]; then
    i=$((i + 1))
    JAVA_EXTRA+=("--results-dir=${args[$i]}")
  elif [[ "$a" == --out=* ]]; then
    PRED_OUT="${a#--out=}"
  elif [[ "$a" == --out && $((i + 1)) -lt ${#args[@]} ]]; then
    i=$((i + 1))
    PRED_OUT="${args[$i]}"
  fi
  i=$((i + 1))
done

echo "============================================"
echo " Model evaluation: ${MODEL_ID}"
echo "============================================"
echo "Project folder: $ROOT"
echo
echo "Step A: Creating guesses with Python..."
python3 scripts/predict_names.py "${MODEL_ID}" "$@"
echo
echo "Step B: Scoring guesses and writing reports..."
if [[ -n "${PRED_OUT}" ]]; then
  ./scripts/run-name-eval.sh "${MODEL_ID}" "${PRED_OUT}" "${JAVA_EXTRA[@]}"
else
  ./scripts/run-name-eval.sh "${MODEL_ID}" "${JAVA_EXTRA[@]}"
fi
