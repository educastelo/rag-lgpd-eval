FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 HF_HOME=/models/hf RAG_HOME=/app OMP_NUM_THREADS=6
WORKDIR /app

# CPU build of torch: the GPU, when present, is used by the LLM container only.
COPY constraints.txt ./
RUN pip install --no-cache-dir -c constraints.txt torch --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -c constraints.txt .
COPY corpus.yaml corpus.lock.json ./
COPY eval ./eval

RUN useradd --create-home app && mkdir -p data results /models/hf && chown -R app /app /models
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30m \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
CMD ["sh", "-c", "rag download && rag ingest && rag serve --host 0.0.0.0"]
