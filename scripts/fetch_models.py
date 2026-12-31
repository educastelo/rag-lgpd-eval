"""Download only the model files that are used, one at a time.

`snapshot_download` lists the whole repository through the Hub API, which is rate limited for
anonymous clients, and would also fetch a second copy of the weights in ONNX format.
"""

from __future__ import annotations

import time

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


def fetch(repo: str, revision: str, name: str, attempts: int = 6) -> None:
    """Download one file, waiting longer after each refusal."""
    for attempt in range(attempts):
        try:
            hf_hub_download(repo, name, revision=revision)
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
