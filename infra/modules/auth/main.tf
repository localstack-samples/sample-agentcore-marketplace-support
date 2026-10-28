variable "name" {
  type = string
}

variable "region" {
  type = string
}

locals {
  tools_scope = "${aws_cognito_resource_server.tools.identifier}/invoke"
}

resource "aws_cognito_user_pool" "this" {
  name                = var.name
  deletion_protection = "INACTIVE"

  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  password_policy {
    minimum_length    = 12
    require_lowercase = true
    require_uppercase = true
    require_numbers   = true
    require_symbols   = false
  }

  schema {
    name                = "customer_id"
    attribute_data_type = "String"
    mutable             = true

    string_attribute_constraints {
      min_length = 1
      max_length = 64
    }
  }
}

resource "aws_cognito_user_group" "customers" {
  name         = "customers"
  user_pool_id = aws_cognito_user_pool.this.id
}

resource "aws_cognito_user_group" "staff" {
  name         = "staff"
  user_pool_id = aws_cognito_user_pool.this.id
}

resource "aws_cognito_user_pool_client" "web" {
  name                = "${var.name}-web"
  user_pool_id        = aws_cognito_user_pool.this.id
  generate_secret     = false
  explicit_auth_flows = ["ALLOW_USER_PASSWORD_AUTH", "ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
}

resource "aws_cognito_resource_server" "tools" {
  identifier   = "support-tools"
  name         = "Support tools"
  user_pool_id = aws_cognito_user_pool.this.id

  scope {
    scope_name        = "invoke"
    scope_description = "Call the support tools through AgentCore Gateway"
  }
}

resource "aws_cognito_user_pool_client" "gateway" {
  name                                 = "${var.name}-gateway"
  user_pool_id                         = aws_cognito_user_pool.this.id
  generate_secret                      = true
  allowed_oauth_flows                  = ["client_credentials"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_scopes                 = [local.tools_scope]
  supported_identity_providers         = ["COGNITO"]
}

resource "random_id" "domain" {
  byte_length = 4
}

resource "aws_cognito_user_pool_domain" "this" {
  domain       = "${var.name}-${random_id.domain.hex}"
  user_pool_id = aws_cognito_user_pool.this.id
}

output "user_pool_id" {
  value = aws_cognito_user_pool.this.id
}

output "user_pool_arn" {
  value = aws_cognito_user_pool.this.arn
}

output "web_client_id" {
  value = aws_cognito_user_pool_client.web.id
}

output "issuer" {
  value = "https://${aws_cognito_user_pool.this.endpoint}"
}

output "discovery_url" {
  value = "https://${aws_cognito_user_pool.this.endpoint}/.well-known/openid-configuration"
}

output "token_url" {
  value = "https://${aws_cognito_user_pool_domain.this.domain}.auth.${var.region}.amazoncognito.com/oauth2/token"
}

output "m2m_client_id" {
  value = aws_cognito_user_pool_client.gateway.id
}

output "m2m_client_secret" {
  value     = aws_cognito_user_pool_client.gateway.client_secret
  sensitive = true
}

output "tools_scope" {
  value = local.tools_scope
}
