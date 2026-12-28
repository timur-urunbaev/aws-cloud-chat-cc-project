output "state_bucket" {
  description = "Pass to `terraform init -backend-config=\"bucket=...\"` in envs/dev."
  value       = aws_s3_bucket.state.bucket
}

output "github_oidc_provider_arn" {
  description = "Used by modules/ci-oidc in the role trust policies."
  value       = aws_iam_openid_connect_provider.github.arn
}

output "ecr_repository_urls" {
  description = "ECR repository URL by service."
  value       = { for k, r in aws_ecr_repository.service : k => r.repository_url }
}
