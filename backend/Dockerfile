# syntax=docker/dockerfile:1

# Backend image: the API and the reading worker, with the OCR models baked in.
# The same image runs both: the API by default, the worker with `python -m app.worker`.
#
# Build (from the repository root):
#   docker build --platform linux/amd64 -t lv-backend:dev backend
#
# PaddlePaddle 3.3.1 publishes a Linux wheel only for x86_64, so this image is always
# linux/amd64. On Apple Silicon Docker Desktop runs it under Rosetta emulation.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.13


# --- base: Python plus the system libraries OpenCV and Paddle load at run time -------
FROM ${PYTHON_IMAGE} AS base

# Fail early with a clear message instead of a confusing "no wheel" error from uv.
RUN arch="$(uname -m)"; [ "$arch" = "x86_64" ] || { \
      echo "Build with --platform linux/amd64: PaddlePaddle has no Linux wheel for $arch." >&2; \
      exit 1; }

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# libgl1 + libglib2.0-0: OpenCV. libgomp1: OpenMP, used by Paddle.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
 && rm -rf /var/lib/apt/lists/*


# --- deps: the virtual environment, built from uv.lock only --------------------------
# Only pyproject.toml and uv.lock are visible here, so a code change does not
# invalidate this (slow, ~1.3 GB) layer.
FROM ${UV_IMAGE} AS uv
FROM base AS deps

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-dev --no-install-project


# --- models: download the OCR models once, at build time -----------------------------
# Depends on the venv and the two model names, not on our code, so it is cached
# until a dependency or a model name changes.
FROM deps AS models

ARG OCR_DETECTION_MODEL=PP-OCRv6_medium_det
ARG OCR_RECOGNITION_MODEL=PP-OCRv6_medium_rec
ENV PADDLE_PDX_CACHE_HOME=/models

# Creating the reader downloads both models and loads them once, which also proves
# Paddle works inside this image.
RUN /app/.venv/bin/python -c "\
import os; \
from paddleocr import PaddleOCR; \
PaddleOCR( \
    text_detection_model_name=os.environ['OCR_DETECTION_MODEL'], \
    text_recognition_model_name=os.environ['OCR_RECOGNITION_MODEL'], \
    use_doc_orientation_classify=False, \
    use_doc_unwarping=False, \
    use_textline_orientation=False, \
)"


# --- runtime: what actually runs -----------------------------------------------------
FROM base AS runtime

ARG OCR_DETECTION_MODEL=PP-OCRv6_medium_det
ARG OCR_RECOGNITION_MODEL=PP-OCRv6_medium_rec

# A fixed, unprivileged user. Nothing in the container runs as root.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --create-home app \
 && mkdir -p /data/photos \
 && chown -R app:app /data

WORKDIR /app

# Venv, models and code: what changes least comes first, so a code change rebuilds only the last layers.
# Code and venv belong to root, so the app user cannot change them.
COPY --from=deps /app/.venv /app/.venv
# PaddleX writes lock and temp files next to its models, so this one is the app user's.
COPY --from=models --chown=app:app /models /models
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

ENV PATH="/app/.venv/bin:$PATH" \
    PADDLE_PDX_CACHE_HOME=/models \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
    OCR_DETECTION_MODEL=${OCR_DETECTION_MODEL} \
    OCR_RECOGNITION_MODEL=${OCR_RECOGNITION_MODEL} \
    PHOTO_DIR=/data/photos

USER app
EXPOSE 8000
VOLUME ["/data/photos"]

# The API answers within seconds: it loads the OCR models for panel labels in the background. The
# worker has no HTTP port; docker-compose.yml turns this check off for it.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]

# One API process: requests run in its thread pool. More capacity = more containers.
CMD ["uvicorn", "app.main:create", "--factory", "--host", "0.0.0.0", "--port", "8000"]
