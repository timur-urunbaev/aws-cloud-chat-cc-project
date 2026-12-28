# --- Container images ---

# Here rather than in envs/dev so that images survive the nightly destroy:
# otherwise the morning apply would start services with nothing to pull.
resource "aws_ecr_repository" "service" {
  for_each = var.services

  name = "${var.project}/${each.key}"

  # Tags are commit SHAs. Immutable means a rollback gets the image it expects.
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "KMS" # no key: AWS managed aws/ecr, no monthly fee
  }

  tags = { component = each.key }
}

resource "aws_ecr_lifecycle_policy" "service" {
  for_each = aws_ecr_repository.service

  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 10 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}
