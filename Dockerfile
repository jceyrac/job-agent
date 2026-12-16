# ── Stage 1: build the React front (Node, build-time only) ──────────────────
FROM node:20-alpine AS frontend
WORKDIR /app/web
COPY web/package.json ./
# `npm install` (no committed lockfile yet) — the lockfile is generated on first
# build and then switched to `npm ci` for determinism.
RUN npm install
COPY web/ .
RUN npm run build

# ── Stages for the `cv` target (spec 054, cv-runner) — built only with --target cv ─
# The generic CV render harness (Node, build-time only). `render/` holds no
# personal data: the owner's identity comes from the data file at render time.
FROM node:20-slim AS harness
WORKDIR /app/render
COPY render/package.json ./
RUN npm install --omit=dev
COPY render/ .

# Heavy, rarely-changing layers FIRST (LibreOffice, Carlito, poppler, python deps),
# the repo code LAST, so a normal commit rebuilds only the last layers.
# LibreOffice is PINNED (PO, 2026-12-16): the container render is the reference, so a
# silent LibreOffice upgrade must not change page layout. Bump the pin deliberately.
FROM python:3.11-slim AS cv-base
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libxml2-dev libxslt-dev curl \
    libreoffice-writer=4:26.8.3.1-0+deb13u1 fonts-crosextra-carlito poppler-utils \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=harness /usr/local/bin/node /usr/local/bin/node
COPY --from=harness /app/render /app/render

FROM cv-base AS cv
COPY . .
RUN pip install --no-deps -e . && mkdir -p /app/data
ARG GIT_SHA
# Runs as root with every capability dropped (compose, C1 amended by the PO): the data
# volume is root-owned. HOME is a tmpfs at run time (LibreOffice profile, temp files).
ENV GIT_SHA=${GIT_SHA} HOME=/tmp HARNESS_DIR=/app/render NODE_PATH=/app/render/node_modules

# ── Stage 2: Python runtime (no Node) ───────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# System deps for lxml, JobSpy build tools
RUN apt-get update && apt-get install -y \
    gcc \
    libxml2-dev \
    libxslt-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN pip install --no-deps -e .

RUN mkdir -p /app/data

# The built front (static assets) — served by the API at `/` (spec 046, FR-001).
COPY --from=frontend /app/web/dist /app/web/dist

# Bake the commit SHA into the image so /health can report the running version
# (the image has no `.git`). Kept last so apt/pip layers stay cached across
# commits — only this final ENV layer varies with GIT_SHA.
ARG GIT_SHA
ENV GIT_SHA=${GIT_SHA}
