TARGET ?= localstack
SUITE ?= smoke

export AWS_REGION ?= us-east-1
export AWS_DEFAULT_REGION ?= $(AWS_REGION)

ifneq (,$(wildcard .env))
include .env
export OPENROUTER_API_KEY
endif

TF_DIR := infra
TF := $(if $(filter aws,$(TARGET)),terraform,lstk --non-interactive terraform)
TF_VARS := -var target=$(TARGET) -var region=$(AWS_REGION) $(if $(MODEL_ID),-var model_id=$(MODEL_ID))

# LocalStack runs on 4566 by default; set LOCALSTACK_ENDPOINT when it listens elsewhere.
LOCALSTACK_ENDPOINT ?= http://localhost.localstack.cloud:4566
ifeq ($(TARGET),localstack)
export AWS_ENDPOINT_URL := $(LOCALSTACK_ENDPOINT)
export LSTK_ENDPOINT_URL := $(LOCALSTACK_ENDPOINT)
export AWS_ACCESS_KEY_ID := test
export AWS_SECRET_ACCESS_KEY := test
unexport AWS_PROFILE
TF_VARS += -var localstack_endpoint=$(LOCALSTACK_ENDPOINT)
endif
LAYER_DIR := build/layer/python

.PHONY: usage check install unit lint agent-requirements build deploy seed test burst demo-reset web web-dev destroy clean-localstack outputs

usage:  ## Show the available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

check:  ## Check that the required tools are installed
	@for tool in uv terraform lstk docker node npm aws; do \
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

agent-requirements:  ## Export the agent image dependencies from uv.lock
	uv export --frozen --package support-agent --no-dev --no-hashes --no-emit-workspace \
		--no-header --quiet -o agent/requirements.txt

build:  ## Build the shared Lambda layer
	rm -rf build/layer && mkdir -p $(LAYER_DIR)
	uv export --frozen --package stacklift --no-dev --no-hashes --no-emit-project --quiet -o build/layer-requirements.txt
	uv pip install --quiet --target $(LAYER_DIR) --python-version 3.13 \
		--python-platform aarch64-manylinux_2_28 -r build/layer-requirements.txt ./shared

deploy: build tf-init  ## Deploy the stack (TARGET=aws or TARGET=localstack)
	cd $(TF_DIR) && $(TF) apply -input=false -auto-approve $(TF_VARS)

seed: tf-init  ## Load demo data, persona logins and the OpenRouter key
	uv run python scripts/seed.py --target $(TARGET)

test: seed  ## Run golden tickets (SUITE=smoke|full, or TICKET=GT-01,GT-08)
	TARGET=$(TARGET) SUITE=$(SUITE) TICKET=$(TICKET) uv run pytest tests/golden -p no:cacheprovider -o addopts="" -v -rf

burst: tf-init  ## Open N demo tickets at once (N=30 at most)
	uv run python scripts/burst.py --target $(TARGET) -n $(or $(N),30)

demo-reset: seed  ## Clear tickets and put demo data back to the start

web: tf-init  ## Build the web app and publish it to the site bucket
	cd frontend && (test -d node_modules || npm ci --no-audit --no-fund) && npm run build
	uv run python scripts/publish_web.py --target $(TARGET)

web-dev: tf-init  ## Run the web app locally against the deployed API, with demo personas
	uv run python scripts/web_dev_config.py --target $(TARGET)
	cd frontend && (test -d node_modules || npm ci --no-audit --no-fund) && npm run dev

destroy: tf-init  ## Remove the stack and the agent log groups
	cd $(TF_DIR) && $(TF) destroy -input=false -auto-approve $(TF_VARS)
	uv run python scripts/delete_runtime_logs.py --region $(AWS_REGION)

# Only the LocalStack workspace: deleting AWS state would leave real resources behind.
clean-localstack:  ## Forget the LocalStack Terraform state after LocalStack starts empty
	rm -f $(TF_DIR)/terraform.tfstate.d/localstack/terraform.tfstate*

outputs: tf-init  ## Print the stack outputs as JSON
	@cd $(TF_DIR) && $(TF) output -json

tf-init:
	@cd $(TF_DIR) && $(TF) init -input=false >/dev/null && $(TF) workspace select -or-create $(TARGET) >/dev/null
