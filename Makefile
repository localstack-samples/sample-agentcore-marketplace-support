TARGET ?= localstack
SUITE ?= smoke

export AWS_REGION ?= us-east-1
export AWS_DEFAULT_REGION ?= $(AWS_REGION)

ifneq (,$(wildcard .env))
include .env
export OPENROUTER_API_KEY
endif

CDK_DIR := infra
# The CDK CLI comes from infra/node_modules, so both targets run the same version.
export PATH := $(CURDIR)/$(CDK_DIR)/node_modules/.bin:$(PATH)
# lstk uses the repository config (.lstk/config.toml) from any folder.
LSTK := lstk --non-interactive --config $(CURDIR)/.lstk/config.toml
CDK := $(if $(filter aws,$(TARGET)),cdk,$(LSTK) cdk)
# Settings the CDK app reads (see infra/lib/config.ts); the others come from the environment.
CDK_ENV = TARGET=$(TARGET) LOCALSTACK_ENDPOINT=$(LOCALSTACK_ENDPOINT) $(if $(MODEL_ID),MODEL_ID=$(MODEL_ID))
CDK_FLAGS := --no-notices --no-version-reporting --progress events
# AgentCore and Lambda want a plain image manifest, without build attestations.
export BUILDX_NO_DEFAULT_ATTESTATIONS := 1

# LocalStack runs on 4566 by default; set LOCALSTACK_ENDPOINT when it listens elsewhere.
LOCALSTACK_ENDPOINT ?= http://localhost.localstack.cloud:4566
ifeq ($(TARGET),localstack)
export AWS_ENDPOINT_URL := $(LOCALSTACK_ENDPOINT)
export LSTK_ENDPOINT_URL := $(LOCALSTACK_ENDPOINT)
export AWS_ACCESS_KEY_ID := test
export AWS_SECRET_ACCESS_KEY := test
unexport AWS_PROFILE
endif
LAYER_DIR := build/layer/python

.PHONY: usage check install unit lint agent-requirements build deploy seed test burst demo-reset web web-dev destroy outputs cdk-install

usage:  ## Show the available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

check:  ## Check that the required tools are installed
	@for tool in uv lstk docker node npm aws; do \
		command -v $$tool >/dev/null || { echo "missing: $$tool"; exit 1; }; \
	done; echo "all tools found"

install:  ## Install Python, CDK and frontend dependencies
	uv sync
	cd $(CDK_DIR) && npm ci --no-audit --no-fund
	cd frontend && npm ci

unit:  ## Run the unit tests
	uv run pytest

lint:  ## Lint the Python code
	uv run ruff check .
	uv run ruff format --check .

agent-requirements:  ## Export the agent image dependencies from uv.lock
	uv export --frozen --package support-agent --no-dev --no-hashes --no-emit-workspace \
		--no-header --quiet -o agent/requirements.txt

build:  ## Build the shared Lambda layer
	rm -rf build/layer && mkdir -p $(LAYER_DIR)
	uv export --frozen --package stacklift --no-dev --no-hashes --no-emit-project --quiet -o build/layer-requirements.txt
	uv pip install --quiet --target $(LAYER_DIR) --python-version 3.13 \
		--python-platform aarch64-manylinux_2_28 -r build/layer-requirements.txt ./shared

deploy: build cdk-install  ## Deploy the stack with AWS CDK (TARGET=aws or TARGET=localstack)
	@aws cloudformation describe-stacks --stack-name CDKToolkit >/dev/null 2>&1 || \
		(cd $(CDK_DIR) && $(CDK_ENV) $(CDK) bootstrap $(CDK_FLAGS))
	cd $(CDK_DIR) && $(CDK_ENV) $(CDK) deploy $(CDK_FLAGS) --require-approval never --method direct
	uv run python scripts/post_deploy.py --target $(TARGET)

seed:  ## Load demo data, persona logins and the OpenRouter key
	uv run python scripts/seed.py --target $(TARGET)

test: seed  ## Run golden tickets (SUITE=smoke|full, or TICKET=GT-01,GT-08)
	TARGET=$(TARGET) SUITE=$(SUITE) TICKET=$(TICKET) uv run pytest tests/golden -p no:cacheprovider -o addopts="" -v -rf

burst:  ## Open N demo tickets at once (N=30 at most)
	uv run python scripts/burst.py --target $(TARGET) -n $(or $(N),30)

demo-reset: seed  ## Clear tickets and put demo data back to the start

web:  ## Build the web app and publish it to the site bucket
	cd frontend && (test -d node_modules || npm ci --no-audit --no-fund) && npm run build
	uv run python scripts/publish_web.py --target $(TARGET)

web-dev:  ## Run the web app locally against the deployed API, with demo personas
	uv run python scripts/web_dev_config.py --target $(TARGET)
	cd frontend && (test -d node_modules || npm ci --no-audit --no-fund) && npm run dev

destroy: cdk-install  ## Remove the stack and the agent log groups
	uv run python scripts/post_deploy.py --target $(TARGET) --empty-buckets
	cd $(CDK_DIR) && $(CDK_ENV) $(CDK) destroy $(CDK_FLAGS) --force
	uv run python scripts/delete_runtime_logs.py --region $(AWS_REGION)

outputs:  ## Print the stack outputs as JSON
	@uv run python scripts/stack.py --target $(TARGET)

cdk-install:
	@cd $(CDK_DIR) && (test -d node_modules || npm ci --no-audit --no-fund)
