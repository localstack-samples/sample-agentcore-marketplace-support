locals {
  name             = var.project
  agentcore_name   = replace(var.project, "-", "_")
  repo_root        = abspath("${path.module}/..")
  registry_address = trimprefix(trimprefix(data.aws_ecr_authorization_token.registry.proxy_endpoint, "https://"), "http://")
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
