FROM ghcr.io/astral-sh/uv:0.12.10-python3.12-trixie-slim
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/app/.venv/bin:$PATH"

# Dependencies first, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY app ./app
COPY migrations ./migrations
COPY seeds ./seeds
USER nobody

# One investigation can take about 2.5 minutes in the worst case, so allow 180 seconds.
CMD ["sh", "-c", "flask --app app db upgrade && exec gunicorn 'app:create_app()' --bind 0.0.0.0:8000 --workers 1 --threads 8 --timeout 180"]
