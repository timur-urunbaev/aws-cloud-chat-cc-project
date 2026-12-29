output "role_arns" {
  description = "Role ARN by name: `gha-plan`, `gha-deploy`."
  value       = { for k, r in aws_iam_role.this : k => r.arn }
}
