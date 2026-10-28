variable "name" {
  type = string
}

variable "m2m_client_secret" {
  type      = string
  sensitive = true
}

# The OpenRouter key is written by `make seed` from OPENROUTER_API_KEY, so it never
# reaches the Terraform state.
resource "aws_secretsmanager_secret" "openrouter" {
  name                    = "${var.name}/openrouter-api-key"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret" "gateway_client" {
  name                    = "${var.name}/gateway-client-secret"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "gateway_client" {
  secret_id     = aws_secretsmanager_secret.gateway_client.id
  secret_string = var.m2m_client_secret
}

output "openrouter_secret_arn" {
  value = aws_secretsmanager_secret.openrouter.arn
}

output "gateway_client_secret_arn" {
  value = aws_secretsmanager_secret.gateway_client.arn
}
