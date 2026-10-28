data "aws_region" "current" {}

data "aws_caller_identity" "current" {}

locals {
  account   = data.aws_caller_identity.current.account_id
  region    = data.aws_region.current.region
  arn_scope = "${local.region}:${local.account}"
  base_environment = {
    MODEL_ID               = var.model_id
    OPENAI_BASE_URL        = var.openai_base_url
    OPENROUTER_SECRET_ARN  = var.openrouter_secret_arn
    GATEWAY_URL            = var.gateway.url
    COGNITO_TOKEN_URL      = var.gateway.token_url
    COGNITO_M2M_CLIENT_ID  = var.gateway.client_id
    COGNITO_M2M_SECRET_ARN = var.gateway.client_secret_arn
    COGNITO_SCOPE          = var.gateway.scope
    MEMORY_ID              = aws_bedrockagentcore_memory.conversations.id
    MEMORY_LOAD_LAST_K     = "30"
    MAX_TOOL_CALLS         = "12"
    FEATURE_LTM            = tostring(var.enable_long_term_memory)
  }
}

resource "aws_bedrockagentcore_memory" "conversations" {
  name                  = "${var.agentcore_name}_memory"
  description           = "Support ticket conversations"
  event_expiry_duration = 30
}

data "aws_iam_policy_document" "runtime_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
  }
}

data "aws_iam_policy_document" "runtime" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    resources = [aws_ecr_repository.agent.arn]
  }

  statement {
    actions = [
      "logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents",
      "logs:DescribeLogGroups", "logs:DescribeLogStreams",
    ]
    resources = ["arn:aws:logs:${local.arn_scope}:log-group:/aws/bedrock-agentcore/runtimes/*"]
  }

  statement {
    actions   = ["bedrock-agentcore:CreateEvent", "bedrock-agentcore:ListEvents", "bedrock-agentcore:RetrieveMemoryRecords"]
    resources = [aws_bedrockagentcore_memory.conversations.arn]
  }

  statement {
    actions = [
      "bedrock-agentcore:GetWorkloadAccessToken",
      "bedrock-agentcore:GetWorkloadAccessTokenForJWT",
      "bedrock-agentcore:GetWorkloadAccessTokenForUserId",
    ]
    resources = [
      "arn:aws:bedrock-agentcore:${local.arn_scope}:workload-identity-directory/default",
      "arn:aws:bedrock-agentcore:${local.arn_scope}:workload-identity-directory/default/workload-identity/*",
    ]
  }

  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [var.openrouter_secret_arn, var.gateway.client_secret_arn]
  }
}

resource "aws_iam_role" "runtime" {
  name               = "${var.name}-agent-runtime"
  assume_role_policy = data.aws_iam_policy_document.runtime_assume.json
}

resource "aws_iam_role_policy" "runtime" {
  role   = aws_iam_role.runtime.id
  policy = data.aws_iam_policy_document.runtime.json
}

resource "aws_bedrockagentcore_agent_runtime" "support" {
  agent_runtime_name = "${var.agentcore_name}_agent"
  description        = "StackLift support agent"
  role_arn           = aws_iam_role.runtime.arn
  environment_variables = merge(local.base_environment, {
    AGENT_ROLE     = "triage"
    SPECIALIST_URL = local.specialist_url
  })

  agent_runtime_artifact {
    container_configuration {
      container_uri = docker_registry_image.agent.name
    }
  }

  network_configuration {
    network_mode = "PUBLIC"
  }

  protocol_configuration {
    server_protocol = "HTTP"
  }

  lifecycle_configuration = [{
    idle_runtime_session_timeout = var.idle_timeout
    max_lifetime                 = var.max_lifetime
  }]

  depends_on = [aws_iam_role_policy.runtime]

  # Some emulators cannot update a runtime in place, so a new image replaces it on every target.
  lifecycle {
    replace_triggered_by = [docker_registry_image.agent.sha256_digest]
  }
}

# Long-term memory: AgentCore extracts preferences and facts from each customer's
# conversations into namespaces the agent reads at the start of a turn.
resource "aws_bedrockagentcore_memory_strategy" "customer" {
  for_each = var.enable_long_term_memory ? { preferences = "USER_PREFERENCE", facts = "SEMANTIC" } : {}

  memory_id           = aws_bedrockagentcore_memory.conversations.id
  name                = "customer_${each.key}"
  type                = each.value
  namespace_templates = ["/customers/{actorId}/${each.key}"]
}
