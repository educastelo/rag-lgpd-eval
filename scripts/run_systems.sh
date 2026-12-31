#!/usr/bin/env bash
# Answer a questions file with one or more systems, starting the LLM each one needs.
# Usage: scripts/run_systems.sh QUESTIONS.yaml OUTPUT_FOLDER system [system ...]
# Running it again resumes: saved answers are kept. Set CACHE=1 to reuse reranker scores between
# systems while developing; the retrieval times are then meaningless.
set -euo pipefail
self=$(realpath "$0")
cd "$(dirname "$self")/.."
questions=$1; out=$2; shift 2  # relative to the repository, or absolute
bin=${VENV:-.venv}/bin
# The models are already on disk (scripts/fetch_models.py). Asking the hub about updates would only
# add a way to fail in the middle of a run.
export HF_HUB_OFFLINE=${HF_HUB_OFFLINE:-1}
model_of() { "$bin/python" -c 'import sys; from raglgpd.systems import SYSTEMS; print(SYSTEMS[sys.argv[1]].model)' "$1"; }

# Hidden mode: runs inside llm.sh, with the server up, for systems that share a model.
if [ "${WITH_SERVER:-}" = 1 ]; then
  for name in "$@"; do
    "$bin/rag" answer --questions "$questions" --out "$out" --system "$name" ${CACHE:+--cache}
  done
  exit
fi

while [ $# -gt 0 ]; do
  model=$(model_of "$1"); group=("$1"); shift
  while [ $# -gt 0 ] && [ "$(model_of "$1")" = "$model" ]; do group+=("$1"); shift; done
  WITH_SERVER=1 scripts/llm.sh "models/$model" "$self" "$questions" "$out" "${group[@]}"
done
