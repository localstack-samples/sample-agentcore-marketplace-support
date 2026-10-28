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

variable "data" {
  description = "Outputs of the data module."
  type = object({
    table_prefix       = string
    table_arns         = map(string)
    rules_path         = string
    content_bucket     = string
    content_bucket_arn = string
  })
}

variable "discovery_url" {
  type = string
}

variable "m2m_client_id" {
  type = string
}

data "aws_region" "current" {}

data "aws_caller_identity" "current" {}

locals {
  rules_arn  = "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.data.rules_path}"
  table_arns = flatten([for arn in values(var.data.table_arns) : [arn, "${arn}/index/*"]])
  environment = {
    TABLE_PREFIX    = var.data.table_prefix
    RULES_PATH      = var.data.rules_path
    LABELS_BUCKET   = var.data.content_bucket
    POLICIES_BUCKET = var.data.content_bucket
  }
  functions = {
    orders    = { targets = ["orders", "support"], writes_labels = false }
    returns   = { targets = ["returns"], writes_labels = true }
    claims    = { targets = ["claims"], writes_labels = false }
    knowledge = { targets = ["knowledge"], writes_labels = false }
  }
  targets = merge([
    for function, settings in local.functions : {
      for target in settings.targets : target => {
        lambda_arn = module.function[function].arn
        tools      = jsondecode(file("${path.module}/schemas/${target}.json"))
      }
    }
  ]...)
}

data "aws_iam_policy_document" "tool" {
  for_each = local.functions

  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"]
    resources = local.table_arns
  }

  statement {
    actions   = ["ssm:GetParametersByPath"]
    resources = ["${local.rules_arn}", "${local.rules_arn}/*"]
  }

  statement {
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [var.data.content_bucket_arn, "${var.data.content_bucket_arn}/policies/*"]
  }

  dynamic "statement" {
    for_each = each.value.writes_labels ? [1] : []
    content {
      actions   = ["s3:PutObject", "s3:GetObject"]
      resources = ["${var.data.content_bucket_arn}/labels/*"]
    }
  }
}

module "function" {
  source   = "../function"
  for_each = local.functions

  name               = "${var.name}-tools-${each.key}"
  source_dir         = "${var.repo_root}/lambdas/tools_${each.key}"
  layer_arn          = var.layer_arn
  environment        = local.environment
  policy_json        = data.aws_iam_policy_document.tool[each.key].json
  log_retention_days = var.log_retention_days
}

data "aws_iam_policy_document" "gateway_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "gateway" {
  name               = "${var.name}-gateway"
  assume_role_policy = data.aws_iam_policy_document.gateway_assume.json
}

resource "aws_iam_role_policy" "gateway" {
  role = aws_iam_role.gateway.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = [for function in module.function : function.arn]
    }]
  })
}

resource "aws_bedrockagentcore_gateway" "this" {
  name            = var.name
  role_arn        = aws_iam_role.gateway.arn
  protocol_type   = "MCP"
  authorizer_type = "CUSTOM_JWT"

  authorizer_configuration {
    custom_jwt_authorizer {
      discovery_url   = var.discovery_url
      allowed_clients = [var.m2m_client_id]
    }
  }

  depends_on = [aws_iam_role_policy.gateway]
}

resource "aws_bedrockagentcore_gateway_target" "this" {
  for_each = local.targets

  name               = each.key
  gateway_identifier = aws_bedrockagentcore_gateway.this.gateway_id

  credential_provider_configuration {
    gateway_iam_role {}
  }

  target_configuration {
    mcp {
      lambda {
        lambda_arn = each.value.lambda_arn

        tool_schema {
          dynamic "inline_payload" {
            for_each = each.value.tools
            iterator = tool
            content {
              name        = tool.value.name
              description = tool.value.description

              input_schema {
                type = "object"

                dynamic "property" {
                  for_each = tool.value.inputSchema.properties
                  iterator = field
                  content {
                    name        = field.key
                    type        = field.value.type
                    description = field.value.description
                    required    = contains(tool.value.inputSchema.required, field.key)

                    dynamic "property" {
                      for_each = try(field.value.properties, {})
                      iterator = subfield
                      content {
                        name        = subfield.key
                        type        = subfield.value.type
                        description = subfield.value.description
                        required    = contains(try(field.value.required, []), subfield.key)
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}

output "gateway_url" {
  value = aws_bedrockagentcore_gateway.this.gateway_url
}

output "gateway_arn" {
  value = aws_bedrockagentcore_gateway.this.gateway_arn
}

output "function_names" {
  value = { for key, function in module.function : key => function.name }
}
