locals {
  image_sources = concat(
    [for file in fileset("${var.repo_root}/agent/src", "**/*.py") : "${var.repo_root}/agent/src/${file}"],
    ["${var.repo_root}/agent/Dockerfile", "${var.repo_root}/agent/pyproject.toml", "${var.repo_root}/uv.lock"],
  )
  image_hash = substr(sha1(join("", [for file in local.image_sources : filesha1(file)])), 0, 12)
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

resource "docker_image" "agent" {
  name     = "${aws_ecr_repository.agent.repository_url}:${local.image_hash}"
  platform = "linux/arm64"

  build {
    context    = var.repo_root
    dockerfile = "agent/Dockerfile"
    platform   = "linux/arm64"
    provenance = false
  }

  triggers = {
    sources = local.image_hash
  }
}

resource "docker_registry_image" "agent" {
  name          = docker_image.agent.name
  keep_remotely = true

  triggers = {
    sources = local.image_hash
  }
}
