# --- GitHub Actions roles ---

# Here rather than in envs/dev: CI needs them while the environment is destroyed.
module "ci_oidc" {
  source = "../modules/ci-oidc"

  oidc_provider_arn   = aws_iam_openid_connect_provider.github.arn
  github_repository   = var.github_repository
  account_id          = data.aws_caller_identity.current.account_id
  region              = var.region
  project             = var.project
  name_prefix         = "${var.project}-dev"
  state_bucket_arn    = aws_s3_bucket.state.arn
  state_key           = "envs/dev/terraform.tfstate"
  ecr_repository_arns = [for r in aws_ecr_repository.service : r.arn]
}
