# Build from the repository root: docker build -f apps/api/Dockerfile .
FROM python:3.13-slim

ENV PYTHONPATH=/app PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/api .
COPY data/seed /seed
ENV SEED_DIR=/seed
# Skips files that are already in models/ (from `make models`), and downloads the rest.
RUN python -m askbase.fetch_models

RUN useradd --system askbase
USER askbase
EXPOSE 8000
CMD ["sh", "start.sh"]
