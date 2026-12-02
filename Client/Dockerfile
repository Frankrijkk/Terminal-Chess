FROM python:3.14-slim

# uv, copied from its official image
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Install dependencies first, so this layer is cached until pyproject/uv.lock change
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Only the code the server needs (the terminal client and tests stay out)
COPY server ./server
COPY logic ./logic
COPY models ./models
RUN mkdir -p games

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8080
CMD ["uvicorn", "server.terminal_chess_server:app", "--host", "0.0.0.0", "--port", "8080"]
