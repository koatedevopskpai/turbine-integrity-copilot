FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.7
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY config ./config
COPY data/corpus ./data/corpus
COPY data/embeddings ./data/embeddings
COPY data/procedures ./data/procedures
COPY scripts/run_api.py ./scripts/
RUN uv sync --frozen --no-dev --extra api && useradd --system workflow
USER workflow
EXPOSE 8800
CMD ["/app/.venv/bin/python", "scripts/run_api.py", "--host", "0.0.0.0"]
