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

variable "runtime_arn" {
  type = string
}

variable "topic_arn" {
  type = string
}

variable "max_concurrency" {
  type = number
}

variable "enable_stop_session" {
  type = bool
}

data "aws_region" "current" {}

data "aws_caller_identity" "current" {}

locals {
  max_receives    = 3
  invoker_timeout = 180
  runtime_arns    = [var.runtime_arn, "${var.runtime_arn}/runtime-endpoint/*"]
  table_access    = flatten([for arn in var.table_arns : [arn, "${arn}/index/*"]])
  rules_arn       = "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.rules_path}"
}

resource "aws_sqs_queue" "dead_letters" {
  name                      = "${var.name}-ticket-work-dlq.fifo"
  fifo_queue                = true
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "work" {
  name                       = "${var.name}-ticket-work.fifo"
  fifo_queue                 = true
  visibility_timeout_seconds = local.invoker_timeout * 6

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letters.arn
    maxReceiveCount     = local.max_receives
  })
}

data "aws_iam_policy_document" "invoker" {
  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:BatchWriteItem"]
    resources = local.table_access
  }

  statement {
    actions   = concat(["bedrock-agentcore:InvokeAgentRuntime"], var.enable_stop_session ? ["bedrock-agentcore:StopRuntimeSession"] : [])
    resources = local.runtime_arns
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [var.topic_arn]
  }

  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
    resources = [aws_sqs_queue.work.arn]
  }
}

module "invoker" {
  source = "../function"

  name               = "${var.name}-invoker"
  source_dir         = "${var.repo_root}/lambdas/invoker"
  layer_arn          = var.layer_arn
  timeout            = local.invoker_timeout
  memory_size        = 512
  policy_json        = data.aws_iam_policy_document.invoker.json
  log_retention_days = var.log_retention_days
  environment = {
    TABLE_PREFIX            = var.table_prefix
    AGENT_RUNTIME_ARN       = var.runtime_arn
    NOTIFICATIONS_TOPIC_ARN = var.topic_arn
    WORK_QUEUE_URL          = aws_sqs_queue.work.url
    MAX_RECEIVES            = tostring(local.max_receives)
    FEATURE_STOP_SESSION    = tostring(var.enable_stop_session)
  }
}

resource "aws_lambda_event_source_mapping" "work" {
  event_source_arn = aws_sqs_queue.work.arn
  function_name    = module.invoker.arn
  batch_size       = 1

  scaling_config {
    maximum_concurrency = var.max_concurrency
  }
}

data "aws_iam_policy_document" "closer" {
  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:BatchWriteItem"]
    resources = local.table_access
  }

  statement {
    actions   = ["ssm:GetParametersByPath"]
    resources = [local.rules_arn, "${local.rules_arn}/*"]
  }

  statement {
    actions   = ["bedrock-agentcore:StopRuntimeSession"]
    resources = local.runtime_arns
  }
}

module "closer" {
  source = "../function"

  name               = "${var.name}-ticket-closer"
  source_dir         = "${var.repo_root}/lambdas/ticket_closer"
  layer_arn          = var.layer_arn
  timeout            = 120
  policy_json        = data.aws_iam_policy_document.closer.json
  log_retention_days = var.log_retention_days
  environment = {
    TABLE_PREFIX         = var.table_prefix
    RULES_PATH           = var.rules_path
    AGENT_RUNTIME_ARN    = var.runtime_arn
    FEATURE_STOP_SESSION = tostring(var.enable_stop_session)
  }
}

data "aws_iam_policy_document" "scheduler_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "${var.name}-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_assume.json
}

resource "aws_iam_role_policy" "scheduler" {
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = module.closer.arn }]
  })
}

resource "aws_scheduler_schedule" "closer" {
  name                = "${var.name}-ticket-closer"
  schedule_expression = "rate(15 minutes)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = module.closer.arn
    role_arn = aws_iam_role.scheduler.arn
  }
}

output "work_queue_url" {
  value = aws_sqs_queue.work.url
}

output "work_queue_arn" {
  value = aws_sqs_queue.work.arn
}

output "invoker_name" {
  value = module.invoker.name
}
