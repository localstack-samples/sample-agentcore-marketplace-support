variable "name" {
  type = string
}

variable "policies_dir" {
  type = string
}

locals {
  table_prefix = "${var.name}-"
  rules_path   = "/${replace(var.name, "-", "/")}"

  tables = {
    customers     = { keys = { customer_id = "S" }, indexes = {} }
    sellers       = { keys = { seller_id = "S" }, indexes = {} }
    orders        = { keys = { order_id = "S" }, indexes = { by_customer = { customer_id = "S", placed_at = "S" } } }
    seller_cases  = { keys = { case_id = "S" }, indexes = { by_order = { order_id = "S" } } }
    ticket_events = { keys = { ticket_id = "S", seq = "N" }, indexes = {} }
    approvals     = { keys = { approval_id = "S" }, indexes = { by_status = { status = "S", created_at = "S" } } }
    metrics       = { keys = { day = "S", metric = "S" }, indexes = {} }
    transactions = {
      keys    = { txn_id = "S" }
      indexes = { by_ticket = { ticket_id = "S" }, by_order = { order_id = "S" } }
    }
    tickets = {
      keys = { ticket_id = "S" }
      indexes = {
        by_customer = { customer_id = "S", updated_at = "S" }
        by_status   = { status = "S", updated_at = "S" }
        by_order    = { order_id = "S", created_at = "S" }
      }
    }
  }

  # Key order matters: the first key is the partition key. HCL maps sort keys
  # alphabetically, so the sort key names below are listed explicitly.
  sort_keys = ["seq", "metric", "placed_at", "created_at", "updated_at"]

  rules = {
    auto_refund_limit_usd            = "150"
    return_window_days_default       = "30"
    non_returnable_categories        = jsonencode(["gift_cards", "perishables", "digital"])
    guarantee_auto_approve_limit_usd = "100"
    guarantee_seller_sla_hours       = "48"
    guarantee_claim_window_days      = "90"
    repeat_contact_threshold         = "3"
    repeat_contact_window_days       = "14"
    reopen_window_days               = "7"
    auto_close_after_hours           = "24"
  }
}

resource "aws_dynamodb_table" "this" {
  for_each = local.tables

  name         = "${local.table_prefix}${each.key}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = [for key in keys(each.value.keys) : key if !contains(local.sort_keys, key)][0]
  range_key    = one([for key in keys(each.value.keys) : key if contains(local.sort_keys, key)])

  dynamic "attribute" {
    for_each = merge(each.value.keys, values(each.value.indexes)...)
    content {
      name = attribute.key
      type = attribute.value
    }
  }

  dynamic "global_secondary_index" {
    for_each = each.value.indexes
    content {
      name            = global_secondary_index.key
      projection_type = "ALL"

      dynamic "key_schema" {
        for_each = [for key in keys(global_secondary_index.value) : key if !contains(local.sort_keys, key)]
        content {
          attribute_name = key_schema.value
          key_type       = "HASH"
        }
      }

      dynamic "key_schema" {
        for_each = [for key in keys(global_secondary_index.value) : key if contains(local.sort_keys, key)]
        content {
          attribute_name = key_schema.value
          key_type       = "RANGE"
        }
      }
    }
  }
}

resource "random_id" "bucket" {
  byte_length = 4
}

resource "aws_s3_bucket" "content" {
  bucket        = "${var.name}-content-${random_id.bucket.hex}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "content" {
  bucket                  = aws_s3_bucket.content.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "policy" {
  for_each = fileset(var.policies_dir, "*.md")

  bucket       = aws_s3_bucket.content.id
  key          = "policies/${each.value}"
  source       = "${var.policies_dir}/${each.value}"
  etag         = filemd5("${var.policies_dir}/${each.value}")
  content_type = "text/markdown"
}

resource "aws_ssm_parameter" "rule" {
  for_each = local.rules

  name  = "${local.rules_path}/${each.key}"
  type  = "String"
  value = each.value

  # Rules are tuned live during demos; Terraform only sets the starting values.
  lifecycle {
    ignore_changes = [value]
  }
}

output "table_prefix" {
  value = local.table_prefix
}

output "table_arns" {
  value = { for name, table in aws_dynamodb_table.this : name => table.arn }
}

output "rules_path" {
  value = local.rules_path
}

output "content_bucket" {
  value = aws_s3_bucket.content.id
}

output "content_bucket_arn" {
  value = aws_s3_bucket.content.arn
}
