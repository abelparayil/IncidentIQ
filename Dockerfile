# One image for everything: Flask serves both the API and the built React app.
FROM node:22.23.5-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.12.10-python3.12-trixie-slim
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/app/.venv/bin:$PATH"

# Dependencies first, so a code change does not reinstall them.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --compile-bytecode

COPY backend/wsgi.py ./
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/seeds ./seeds
COPY --from=web /web/dist ./web
USER nobody

# One worker, because wsgi.py migrates and seeds at startup. An investigation can take about
# 2.5 minutes in the worst case, so allow 180 seconds.
CMD ["sh", "-c", "exec gunicorn wsgi:app --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 8 --timeout 180"]
