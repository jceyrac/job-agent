# ── Stage 1: build the React front (Node, build-time only) ──────────────────
FROM node:20-alpine AS frontend
WORKDIR /app/web
COPY web/package.json ./
# `npm install` (no committed lockfile yet) — the lockfile is generated on first
# build and then switched to `npm ci` for determinism.
RUN npm install
COPY web/ .
RUN npm run build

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
