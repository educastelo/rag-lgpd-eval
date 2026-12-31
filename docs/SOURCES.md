# Sources, versions and licences

Hashes and retrieval times are in [`corpus.lock.json`](../corpus.lock.json). Licences were read at
the publisher's own page on 2026-12-31.

## Documents

| Document | Version | Origin | Licence or legal status | In this repository |
|---|---|---|---|---|
| LGPD, Law 13.709/2018 | Compiled text, already including the 2026 amendments (Law 15.352/2026) | [planalto.gov.br](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) | Texts of laws are not protected by copyright: [Law 9.610/1998, art. 8](https://www.planalto.gov.br/ccivil_03/leis/l9610.htm) | Script and short quotes |
| EU AI Act, Regulation (EU) 2024/1689, Portuguese | Consolidated text of 2026-07-27, CELEX 02024R1689-20260727 | [Publications Office](https://publications.europa.eu/resource/celex/02024R1689-20260727) | Commercial and non-commercial reuse allowed: [EUR-Lex legal notice](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html) and Decision 2011/833/EU. © European Union, 1998-2026 | Script and short quotes |
| ANPD guide, processing agents and DPO | v2.0, Apr 2022 | [gov.br/anpd](https://www.gov.br/anpd/pt-br/centrais-de-conteudo/materiais-educativos-e-publicacoes) | Site notice: CC BY-ND 3.0. No licence printed in the PDF | Script and short quotes |
| ANPD guide, information security for small agents | v1.0, Oct 2021 | same page | same | same |
| ANPD guide, cookies | v1.0, Oct 2022 | same page | same | same |
| ANPD guide, legitimate interest | v1.0, Feb 2024 | same page | same | same |
| ANPD guide, the DPO's role | v1.0, Dec 2024 | same page | same | same |

Decisions:

- **No document text is redistributed.** CC BY-ND forbids sharing derivatives, and text split into
  chunks could be read as one. The download script fetches each file from its publisher. The
  evaluation set and the saved answers contain short attributed quotes.
- **The consolidated AI Act is used instead of the 2024 Official Journal version.** Regulation
  (EU) 2026/1744 moved several deadlines in July 2026, so the original text would give outdated
  answers. Consolidated texts have no legal value and leave out the recitals; only the Official
  Journal is authentic.

## Models

| Model | Use | Revision | Licence |
|---|---|---|---|
| [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | Embeddings | `5617a9f6` | MIT |
| [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | Reranking | `953dc6f6` | Apache-2.0 |
| [Qwen/Qwen3-8B-GGUF](https://huggingface.co/Qwen/Qwen3-8B-GGUF), Q4_K_M | Answers | `7c41481f` | Apache-2.0 |
| [google/gemma-4-12B-it](https://huggingface.co/google/gemma-4-12B-it), as [unsloth/gemma-4-12b-it-GGUF](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF), Q4_K_M | Answers and second look, version 2 | `fc034cff` | Apache-2.0 |
| [unsloth/Qwen3.5-9B-GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF), Q5_K_M | Compared for version 2, not used | `3885219b` | Apache-2.0 |
| [mistralai/Ministral-3-14B-Instruct-2512-GGUF](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512-GGUF), Q4_K_M | Compared for version 2, not used | `74fac473` | Apache-2.0 |
| [ibm-granite/granite-3.3-8b-instruct-GGUF](https://huggingface.co/ibm-granite/granite-3.3-8b-instruct-GGUF), Q4_K_M | Faithfulness judge | `e40e9dd7` | Apache-2.0 |

Model weights are downloaded from these pages and are not in the repository.

## Main software

| Component | Version measured | Licence |
|---|---|---|
| llama.cpp server (container) | build 13810 (2bbde6cd1), CUDA image `sha256:a59de71babca` | MIT |
| Qdrant server / client | 1.21.0 | Apache-2.0 |
| sentence-transformers | 6.3.0 | Apache-2.0 |
| transformers | 5.27.1 | Apache-2.0 |
| PyTorch (CPU) | 2.16.0 | BSD-3-Clause and other permissive licences |
| FastAPI | 0.170.8 | MIT |
| pypdfium2 | 5.16.1 | BSD-3-Clause / Apache-2.0 |
| Beautiful Soup | 4.15.0 | MIT |
| lxml | 6.2.1 | BSD-3-Clause |
| NumPy | 2.6.0 | BSD-3-Clause |
