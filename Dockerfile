# CareLedger: one image for the API and the worker (design §5 runtime; decision 068).
# Stage 1 builds the web UI; stage 2 is the Python app, which serves ui/dist itself.

FROM node:24-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

FROM python:3.12-slim AS app
# RapidOCR (onnxruntime + OpenCV) needs these shared libraries on slim Debian.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY careledger ./careledger
COPY data ./data
COPY demo ./demo
RUN uv sync --frozen --no-dev
COPY --from=ui /ui/dist ./ui/dist
# Bake the OCR models into the image so the worker never downloads at run time.
RUN /opt/venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"
ENV PATH=/opt/venv/bin:$PATH CARELEDGER_DATA_DIR=/data CARELEDGER_HOST=0.0.0.0
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "careledger.api"]
