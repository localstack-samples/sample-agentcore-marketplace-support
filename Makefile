TARGET ?= localstack
SUITE ?= smoke

export AWS_REGION ?= us-east-1
export AWS_DEFAULT_REGION ?= $(AWS_REGION)

.PHONY: usage check install unit lint

usage:  ## Show the available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

check:  ## Check that the required tools are installed
	@for tool in uv terraform docker node npm aws; do \
		command -v $$tool >/dev/null || { echo "missing: $$tool"; exit 1; }; \
	done; echo "all tools found"

install:  ## Install Python and frontend dependencies
	uv sync
	cd frontend && npm ci

unit:  ## Run the unit tests
	uv run pytest

lint:  ## Lint the Python code
	uv run ruff check .
	uv run ruff format --check .
