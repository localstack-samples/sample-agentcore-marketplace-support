output "region" {
  value = var.region
}

output "table_prefix" {
  value = module.data.table_prefix
}

output "rules_path" {
  value = module.data.rules_path
}

output "user_pool_id" {
  value = module.auth.user_pool_id
}

output "web_client_id" {
  value = module.auth.web_client_id
}

output "gateway_url" {
  value = module.tools.gateway_url
}

output "openrouter_secret_arn" {
  value = module.secrets.openrouter_secret_arn
}

output "cognito_token_url" {
  value = module.auth.token_url
}

output "gateway_client_id" {
  value = module.auth.m2m_client_id
}

output "gateway_client_secret_arn" {
  value = module.secrets.gateway_client_secret_arn
}

output "tools_scope" {
  value = module.auth.tools_scope
}

output "runtime_arn" {
  value = module.agent.runtime_arn
}

output "memory_id" {
  value = module.agent.memory_id
}
