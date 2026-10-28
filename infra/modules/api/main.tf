variable "name" {
  type = string
}

variable "repo_root" {
  type = string
}

variable "layer_arn" {
  type = string
}

variable "log_retention_days" {
  type = number
}

variable "table_prefix" {
  type = string
}

variable "table_arns" {
  type = list(string)
}

variable "rules_path" {
  type = string
}

variable "work_queue_url" {
  type = string
}

variable "work_queue_arn" {
  type = string
}

variable "memory_arn" {
  type = string
}

variable "memory_id" {
  type = string
}

variable "topic_arn" {
  type = string
}

variable "issuer" {
  type = string
}

variable "web_client_id" {
  type = string
}

data "aws_region" "current" {}

data "aws_caller_identity" "current" {}

locals {
  rules_arn    = "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.rules_path}"
  table_access = flatten([for arn in var.table_arns : [arn, "${arn}/index/*"]])
  routes = {
    "GET /me"                          = "customer"
    "GET /me/orders"                   = "customer"
    "POST /tickets"                    = "customer"
    "GET /tickets"                     = "customer"
    "GET /tickets/{id}"                = "customer"
    "GET /tickets/{id}/events"         = "customer"
    "POST /tickets/{id}/messages"      = "customer"
    "POST /tickets/{id}/human"         = "customer"
    "POST /tickets/{id}/csat"          = "customer"
    "GET /console/queue"               = "console"
    "GET /console/tickets/{id}"        = "console"
    "GET /console/tickets/{id}/events" = "console"
    "POST /console/tickets/{id}/claim" = "console"
    "POST /console/tickets/{id}/reply" = "console"
    "POST /console/approvals/{id}"     = "console"
    "GET /console/metrics"             = "console"
  }
  common_statements = [
    {
      actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:BatchWriteItem"]
      resources = local.table_access
    },
    { actions = ["sqs:SendMessage"], resources = [var.work_queue_arn] },
    { actions = ["bedrock-agentcore:CreateEvent"], resources = [var.memory_arn] },
  ]
  extra_statements = {
    customer = [{
      actions   = ["ssm:GetParametersByPath"]
      resources = [local.rules_arn, "${local.rules_arn}/*"]
    }]
    console = [{ actions = ["sns:Publish"], resources = [var.topic_arn] }]
  }
}

data "aws_iam_policy_document" "handler" {
  for_each = local.extra_statements

  dynamic "statement" {
    for_each = concat(local.common_statements, each.value)
    content {
      actions   = statement.value.actions
      resources = statement.value.resources
    }
  }
}

module "handler" {
  source   = "../function"
  for_each = local.extra_statements

  name               = "${var.name}-${each.key}-api"
  source_dir         = "${var.repo_root}/lambdas/${each.key}_api"
  layer_arn          = var.layer_arn
  policy_json        = data.aws_iam_policy_document.handler[each.key].json
  log_retention_days = var.log_retention_days
  environment = {
    TABLE_PREFIX            = var.table_prefix
    RULES_PATH              = var.rules_path
    WORK_QUEUE_URL          = var.work_queue_url
    MEMORY_ID               = var.memory_id
    NOTIFICATIONS_TOPIC_ARN = var.topic_arn
  }
}

resource "aws_apigatewayv2_api" "this" {
  name          = var.name
  protocol_type = "HTTP"

  # Requests carry a bearer token, not cookies, so any origin may call the API.
  cors_configuration {
    allow_origins = ["*"]
    allow_methods = ["GET", "POST", "OPTIONS"]
    allow_headers = ["authorization", "content-type"]
    max_age       = 3600
  }
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.this.id
  name             = "cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = var.issuer
    audience = [var.web_client_id]
  }
}

resource "aws_apigatewayv2_integration" "handler" {
  for_each = module.handler

  api_id                 = aws_apigatewayv2_api.this.id
  integration_type       = "AWS_PROXY"
  integration_uri        = each.value.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "this" {
  for_each = local.routes

  api_id             = aws_apigatewayv2_api.this.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.handler[each.value].id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 50
    throttling_rate_limit  = 20
  }
}

resource "aws_lambda_permission" "api" {
  for_each = module.handler

  action        = "lambda:InvokeFunction"
  function_name = each.value.name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}

# The API reports its own endpoint; the stage invoke_url is built from the AWS domain.
output "url" {
  value = aws_apigatewayv2_api.this.api_endpoint
}
