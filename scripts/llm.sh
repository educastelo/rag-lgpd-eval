#!/usr/bin/env bash
# Start a local LLM server on the GPU, run a command, and always stop the server.
# Usage: scripts/llm.sh models/Qwen3-8B-Q4_K_M.gguf rag eval-answers --split tune --configs baseline
set -euo pipefail
model=$(realpath "$1"); shift
name=rag-lgpd-llm

# With the NVIDIA Container Toolkit set GPU_ARGS="--gpus all". Without it (no root needed), the
# device nodes and the host driver libraries are enough.
if [ -z "${GPU_ARGS:-}" ]; then
  GPU_ARGS=""
  for node in /dev/nvidia0 /dev/nvidiactl /dev/nvidia-uvm; do GPU_ARGS+=" --device $node"; done
  libs=/usr/lib/x86_64-linux-gnu
  for lib in libcuda.so.1 libnvidia-ptxjitcompiler.so.1 libnvidia-ml.so.1; do
    GPU_ARGS+=" -v $(realpath $libs/$lib):$libs/$lib:ro"
  done
fi

# shellcheck disable=SC2086
docker run -d --rm --name "$name" $GPU_ARGS --memory "${LLM_MEMORY:-4g}" --cpus 4 \
  -p 127.0.0.1:8081:8080 -v "$(dirname "$model")":/models:ro \
  "${LLAMA_IMAGE:-ghcr.io/ggml-org/llama.cpp@sha256:a59de71babca99f2f7c315d003e62ec13eb9627de139196e6837ebafe3c5fa92}" \
  -m "/models/$(basename "$model")" -c "${LLM_CTX:-6144}" -np 1 -ngl 99 -t 4 \
  --host 0.0.0.0 --port 8080 --jinja --cache-ram 0 > /dev/null
# `docker stop` returns before the container is removed, and the next model needs the same name.
stop() {
  docker stop "$name" > /dev/null
  for _ in $(seq 30); do docker container inspect "$name" > /dev/null 2>&1 || break; sleep 1; done
}
trap stop EXIT
# Reading 5 GB from a busy disk can take minutes.
for _ in $(seq 300); do
  curl -sf http://127.0.0.1:8081/health > /dev/null && break
  sleep 1
done
if ! curl -sf http://127.0.0.1:8081/health > /dev/null; then
  echo "the LLM server did not start:" >&2
  docker logs --tail 20 "$name" >&2
  exit 1
fi
nvidia-smi --query-gpu=memory.used --format=csv,noheader || true
"$@"
