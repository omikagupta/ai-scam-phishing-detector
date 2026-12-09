FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS api
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS ui
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src/ src/
RUN VITE_PUBLIC_DEMO=1 npm run build

FROM nginx:1.30.8-trixie@sha256:755983e0e0e568e4c86297cc91485d7a6f9fb73e42d8a19cdba3eac9e8b8cfc9
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=api /usr/local/ /usr/local/
COPY --from=api /app/.venv /app/.venv
COPY --from=ui /app/dist/ /usr/share/nginx/html/
COPY backend/detector/ detector/
COPY ops/render/run.py ops/render/nginx.conf ./
USER 101:101
RUN python -c "import sqlite3, ssl, psycopg, uvicorn; from detector.api import create_app"
EXPOSE 10000
ENTRYPOINT ["python", "/app/run.py"]
