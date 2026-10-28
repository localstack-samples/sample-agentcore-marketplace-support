FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
COPY shared/pyproject.toml shared/pyproject.toml
COPY agent/pyproject.toml agent/pyproject.toml
RUN uv sync --frozen --no-dev --package support-agent --no-install-workspace

COPY agent/src agent/src
RUN uv sync --frozen --no-dev --package support-agent --no-editable

RUN useradd --uid 1000 --no-create-home agent
USER agent

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8080
CMD ["python", "-m", "support_agent.app"]
