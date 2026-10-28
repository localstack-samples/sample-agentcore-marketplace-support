locals {
  image_sources = concat(
    [for file in fileset("${var.repo_root}/agent/src", "**/*.py") : "${var.repo_root}/agent/src/${file}"],
    ["${var.repo_root}/agent/Dockerfile", "${var.repo_root}/agent/requirements.txt"],
  )
  image_hash     = substr(sha1(join("", [for file in local.image_sources : filesha1(file)])), 0, 12)
  image_uri      = "${aws_ecr_repository.agent.repository_url}:${local.image_hash}"
  registry       = split("/", aws_ecr_repository.agent.repository_url)[0]
  registry_login = data.aws_ecr_authorization_token.registry
}

# Read the token after the repository exists: some ECR emulators only know a registry once
# it holds a repository, and the provider fails on an empty token list.
data "aws_ecr_authorization_token" "registry" {
  depends_on = [aws_ecr_repository.agent]
}

resource "aws_ecr_repository" "agent" {
  name                 = "${var.name}-agent"
  force_delete         = true
  image_tag_mutability = "MUTABLE"
}

resource "aws_ecr_lifecycle_policy" "agent" {
  repository = aws_ecr_repository.agent.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 3 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 3 }
      action       = { type = "expire" }
    }]
  })
}

# BuildKit pushes each layer with retries, which survives slow uploads better than a
# daemon push. The tag is a hash of the agent sources, so any change builds a new image.
resource "terraform_data" "agent_image" {
  triggers_replace = [local.image_uri]
  input            = local.image_uri

  provisioner "local-exec" {
    working_dir = var.repo_root
    environment = {
      REGISTRY          = local.registry
      REGISTRY_USER     = local.registry_login.user_name
      REGISTRY_PASSWORD = local.registry_login.password
      IMAGE             = local.image_uri
    }
    command = <<-EOT
      echo "$REGISTRY_PASSWORD" | docker login --username "$REGISTRY_USER" --password-stdin "$REGISTRY"
      docker buildx build --platform linux/arm64 --provenance=false --push \
        --tag "$IMAGE" --file agent/Dockerfile .
    EOT
  }
}
