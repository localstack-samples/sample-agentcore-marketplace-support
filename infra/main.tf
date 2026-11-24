locals {
  name           = var.project
  agentcore_name = replace(var.project, "-", "_")
  repo_root      = abspath("${path.module}/..")
  localstack     = regex("^(?P<scheme>https?)://[^:/]+(?::(?P<port>[0-9]+))?", var.localstack_endpoint)
  # LocalStack serves the OAuth endpoints by path, not on the user pool domain.
  token_url = var.target == "aws" ? module.auth.token_url : "${trimsuffix(var.localstack_endpoint, "/")}/_aws/cognito-idp/oauth2/token"
  site_url = var.target == "aws" ? module.web.url : format(
    "%s://%s:%s", local.localstack.scheme, module.web.domain_name, coalesce(local.localstack.port, "4566")
  )
  # Demo mode publishes the persona password with the site, so it stays off on AWS unless asked for.
  demo_mode = var.demo_mode != null ? var.demo_mode : var.target == "localstack"
}

data "archive_file" "shared_layer" {
  type        = "zip"
  source_dir  = "${local.repo_root}/build/layer"
  output_path = "${local.repo_root}/build/layer.zip"
}

resource "aws_lambda_layer_version" "shared" {
  layer_name               = "${local.name}-shared"
  filename                 = data.archive_file.shared_layer.output_path
  source_code_hash         = data.archive_file.shared_layer.output_base64sha256
  compatible_runtimes      = ["python3.13"]
  compatible_architectures = ["arm64"]
}

module "data" {
  source       = "./modules/data"
  name         = local.name
  policies_dir = "${local.repo_root}/data/policies"
}

module "auth" {
  source = "./modules/auth"
  name   = local.name
  region = var.region
}

module "secrets" {
  source            = "./modules/secrets"
  name              = local.name
  m2m_client_secret = module.auth.m2m_client_secret
}

module "tools" {
  source             = "./modules/tools"
  name               = local.name
  repo_root          = local.repo_root
  layer_arn          = aws_lambda_layer_version.shared.arn
  log_retention_days = var.log_retention_days
  data               = module.data
  discovery_url      = module.auth.discovery_url
  m2m_client_id      = module.auth.m2m_client_id
}

module "agent" {
  source                  = "./modules/agent"
  name                    = local.name
  agentcore_name          = local.agentcore_name
  repo_root               = local.repo_root
  model_id                = var.model_id
  openai_base_url         = var.openai_base_url
  idle_timeout            = var.runtime_idle_timeout
  max_lifetime            = var.runtime_max_lifetime
  openrouter_secret_arn   = module.secrets.openrouter_secret_arn
  enable_long_term_memory = var.enable_long_term_memory
  enable_specialist_agent = var.enable_specialist_agent

  gateway = {
    url               = module.tools.gateway_url
    discovery_url     = module.auth.discovery_url
    token_url         = local.token_url
    client_id         = module.auth.m2m_client_id
    client_secret_arn = module.secrets.gateway_client_secret_arn
    scope             = module.auth.tools_scope
  }
}

module "notify" {
  source             = "./modules/notify"
  name               = local.name
  notification_email = var.notification_email
}

module "pipeline" {
  source              = "./modules/pipeline"
  name                = local.name
  repo_root           = local.repo_root
  layer_arn           = aws_lambda_layer_version.shared.arn
  log_retention_days  = var.log_retention_days
  table_prefix        = module.data.table_prefix
  table_arns          = values(module.data.table_arns)
  rules_path          = module.data.rules_path
  runtime_arn         = module.agent.runtime_arn
  topic_arn           = module.notify.topic_arn
  max_concurrency     = var.invoker_max_concurrency
  enable_stop_session = var.enable_stop_session
}

module "api" {
  source             = "./modules/api"
  name               = local.name
  repo_root          = local.repo_root
  layer_arn          = aws_lambda_layer_version.shared.arn
  log_retention_days = var.log_retention_days
  table_prefix       = module.data.table_prefix
  table_arns         = values(module.data.table_arns)
  rules_path         = module.data.rules_path
  work_queue_url     = module.pipeline.work_queue_url
  work_queue_arn     = module.pipeline.work_queue_arn
  memory_arn         = module.agent.memory_arn
  memory_id          = module.agent.memory_id
  topic_arn          = module.notify.topic_arn
  issuer             = module.auth.issuer
  web_client_id      = module.auth.web_client_id
}

module "web" {
  source          = "./modules/web"
  name            = local.name
  distribution_id = var.target == "localstack" ? var.localstack_site_name : null

  app_config = {
    apiUrl          = module.api.url
    region          = var.region
    userPoolId      = module.auth.user_pool_id
    webClientId     = module.auth.web_client_id
    cognitoEndpoint = var.target == "aws" ? "https://cognito-idp.${var.region}.amazonaws.com/" : "${trimsuffix(var.localstack_endpoint, "/")}/"
    demoMode        = local.demo_mode
  }
}
