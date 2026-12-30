ARG PYTHON=python:3.12-slim
FROM ${PYTHON} AS construction
RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --locked --no-dev

FROM python:3.12-slim
WORKDIR /app
RUN useradd --system --uid 10001 repreneuria && mkdir /fichiers && chown repreneuria /fichiers
COPY --from=construction /app /app
ENV PATH=/app/.venv/bin:$PATH DOSSIER_FICHIERS=/fichiers PYTHONUNBUFFERED=1
USER repreneuria
EXPOSE 8000
CMD ["repreneuria", "echelle", "servir", "--hote", "0.0.0.0"]
