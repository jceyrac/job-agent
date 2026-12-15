# ── Stage 1: build the React front (Node, build-time only) ──────────────────
FROM node:20-alpine AS frontend
WORKDIR /app/web
COPY web/package.json ./
# `npm install` (no committed lockfile yet) — the lockfile is generated on first
# build and then switched to `npm ci` for determinism.
RUN npm install
COPY web/ .
RUN npm run build

# ── Stage 2: Python app (the shared base of every runtime target) ───────────
FROM python:3.11-slim AS app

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

# ── Stage 3: the generic CV render harness (spec 054; Node, build-time only) ─
# `render/` holds no personal data: the identity comes from the data file.
FROM node:20-slim AS harness
WORKDIR /app/render
COPY render/package.json ./
RUN npm install --omit=dev
COPY render/ .

# ── Target `cv`: the cv-runner image (spec 054) ──────────────────────────────
# App + Node (the binary only) + the harness + LibreOffice Writer + Carlito +
# poppler (pdftoppm for the page images). Built with `--target cv`; the default
# target (the last stage, `runtime`) is exactly the app image, unchanged.
FROM app AS cv
COPY --from=harness /usr/local/bin/node /usr/local/bin/node
COPY --from=harness /app/render /app/render
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    fonts-crosextra-carlito \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*
# Non-root user. HOME on a tmpfs at run time (LibreOffice profile and temp files).
RUN useradd --system --uid 10001 --home-dir /tmp --shell /usr/sbin/nologin cvrunner
USER cvrunner
ENV HOME=/tmp HARNESS_DIR=/app/render NODE_PATH=/app/render/node_modules

# ── Default target (keep LAST): the runtime image, identical to the app stage ─
FROM app AS runtime
