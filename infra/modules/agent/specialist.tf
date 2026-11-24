# Optional returns specialist: a second runtime from the same image. The triage agent
# reaches it through a plain HTTP gateway (runtime targets cannot join an MCP gateway).

locals {
  specialist_count  = var.enable_specialist_agent ? 1 : 0
  specialist_target = "returns-specialist"
  # Runtime targets answer on <gateway URL>/<target>/invocations. Use the URL the gateway
  # reports (an MCP gateway's URL ends in /mcp), so the domain is right on AWS and LocalStack.
  specialist_url = var.enable_specialist_agent ? join("/", [
    trimsuffix(trimsuffix(aws_bedrockagentcore_gateway.specialists[0].gateway_url, "/"), "/mcp"),
    local.specialist_target,
    "invocations",
  ]) : ""
}

resource "aws_bedrockagentcore_agent_runtime" "specialist" {
  count = local.specialist_count

  agent_runtime_name    = "${var.agentcore_name}_returns_specialist"
  description           = "StackLift returns specialist"
  role_arn              = aws_iam_role.runtime.arn
  environment_variables = merge(local.base_environment, { AGENT_ROLE = "returns_specialist" })

  agent_runtime_artifact {
    container_configuration {
      container_uri = terraform_data.agent_image.output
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

  lifecycle {
    replace_triggered_by = [terraform_data.agent_image]
  }
}

resource "aws_iam_role" "specialist_gateway" {
  count = local.specialist_count

  name               = "${var.name}-specialist-gateway"
  assume_role_policy = data.aws_iam_policy_document.runtime_assume.json
}

resource "aws_iam_role_policy" "specialist_gateway" {
  count = local.specialist_count

  role = aws_iam_role.specialist_gateway[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "bedrock-agentcore:InvokeAgentRuntime"
      Resource = [
        aws_bedrockagentcore_agent_runtime.specialist[0].agent_runtime_arn,
        "${aws_bedrockagentcore_agent_runtime.specialist[0].agent_runtime_arn}/runtime-endpoint/*",
      ]
    }]
  })
}

resource "aws_bedrockagentcore_gateway" "specialists" {
  count = local.specialist_count

  name            = "${var.name}-specialists"
  role_arn        = aws_iam_role.specialist_gateway[0].arn
  authorizer_type = "CUSTOM_JWT"

  authorizer_configuration {
    custom_jwt_authorizer {
      discovery_url   = var.gateway.discovery_url
      allowed_clients = [var.gateway.client_id]
    }
  }

  depends_on = [aws_iam_role_policy.specialist_gateway]
}

resource "aws_bedrockagentcore_gateway_target" "returns_specialist" {
  count = local.specialist_count

  name               = local.specialist_target
  gateway_identifier = aws_bedrockagentcore_gateway.specialists[0].gateway_id
  # AWS copies the runtime description onto the target; set it here so the plan matches.
  description = aws_bedrockagentcore_agent_runtime.specialist[0].description

  credential_provider_configuration {
    gateway_iam_role {}
  }

  target_configuration {
    http {
      agentcore_runtime {
        arn = aws_bedrockagentcore_agent_runtime.specialist[0].agent_runtime_arn
      }
    }
  }
}
