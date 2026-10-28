FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PYTHONUNBUFFERED=1

# Dependencies and agent code are separate layers, so a code change uploads only the
# small code layer. requirements.txt is exported from uv.lock by `make agent-requirements`.
COPY agent/requirements.txt ./
RUN uv venv /app/.venv && uv pip install --python /app/.venv -r requirements.txt

COPY agent/src /app/src

RUN useradd --uid 1000 --no-create-home agent
USER agent

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src
EXPOSE 8080
CMD ["python", "-m", "support_agent.app"]
