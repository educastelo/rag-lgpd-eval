"""Download only the model files that are used, one at a time.

`snapshot_download` lists the whole repository through the Hub API, which is rate limited for
anonymous clients, and would also fetch a second copy of the weights in ONNX format.
"""

from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

from huggingface_hub import hf_hub_download
from huggingface_hub.errors import HfHubHTTPError

from raglgpd.config import EMBED_MODEL, EMBED_REVISION, RERANK_MODEL, RERANK_REVISION

TOKENIZER = ["sentencepiece.bpe.model", "special_tokens_map.json", "tokenizer.json"]
TOKENIZER += ["tokenizer_config.json", "config.json"]
FILES = {
    (EMBED_MODEL, EMBED_REVISION): [
        "modules.json",
        "config_sentence_transformers.json",
        "sentence_bert_config.json",
        "1_Pooling/config.json",
        *TOKENIZER,
        "pytorch_model.bin",
    ],
    (RERANK_MODEL, RERANK_REVISION): [*TOKENIZER, "model.safetensors"],
}

# Files for llama.cpp go to models/, where scripts/llm.sh expects them.
GGUF = [
    (
        "Qwen/Qwen3-8B-GGUF",
        "7c41481f57cb95916b40956ab2f0b139b296d974",
        "Qwen3-8B-Q4_K_M.gguf",
        "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    ),
    (
        "ibm-granite/granite-3.3-8b-instruct-GGUF",
        "e40e9dd739c7be00fa965c16ce167088190ce114",
        "granite-3.3-8b-instruct-Q4_K_M.gguf",
        "77bcee066a76dcdd10d0d123c87e32c8ec2c74e31b6ffd87ebee49c9ac215dca",
    ),
    (
        "unsloth/gemma-4-12b-it-GGUF",
        "fc034cfff751157913579611efad8462ac1be606",
        "gemma-4-12b-it-Q4_K_M.gguf",
        "0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42",
    ),
]
# Generators compared while building version 2 and not used by it. Fetched only with --all.
REJECTED = [
    (
        "unsloth/Qwen3.5-9B-GGUF",
        "3885219b6810b007914f3a7950a8d1b469d598a5",
        "Qwen3.5-9B-Q5_K_M.gguf",
        "dc2a39aef291f91a9116ad214058da0d86eb648743a124bd8c333787c4b9c91c",
    ),
    (
        "mistralai/Ministral-3-14B-Instruct-2512-GGUF",
        "74fac473c43357d7fb2671713608183cc72496d0",
        "Ministral-3-14B-Instruct-2512-Q4_K_M.gguf",
        "824e0f3373e69b84f2cae46fdcb9bd1ebc6ab3bfc7acc125d818b7b8178cc613",
    ),
]
MODELS = Path(__file__).resolve().parents[1] / "models"


def fetch(
    repo: str, revision: str, name: str, folder: Path | None = None, attempts: int = 6
) -> None:
    """Download one file, waiting longer after each refusal."""
    for attempt in range(attempts):
        try:
            hf_hub_download(repo, name, revision=revision, local_dir=folder)
            print(f"{repo}/{name}", flush=True)
            return
        except HfHubHTTPError as error:
            if error.response.status_code != 429 or attempt == attempts - 1:
                raise
            time.sleep(30 * 2**attempt)


if __name__ == "__main__":
    for (repo, revision), names in FILES.items():
        for name in names:
            fetch(repo, revision, name)
    for repo, revision, name, sha256 in GGUF + (REJECTED if "--all" in sys.argv else []):
        if not (MODELS / name).exists():
            fetch(repo, revision, name, MODELS)
        with (MODELS / name).open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != sha256:
                raise RuntimeError(f"models/{name}: wrong hash; delete it and run again")
        print(f"models/{name}", flush=True)
