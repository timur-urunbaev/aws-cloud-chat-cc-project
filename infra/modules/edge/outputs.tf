output "url" {
  description = "Public URL of the app, without a trailing slash."
  value       = "https://${aws_cloudfront_distribution.this.domain_name}"
}

output "distribution_id" {
  description = "Distribution id, for cache invalidation in CI."
  value       = aws_cloudfront_distribution.this.id
}

output "web_bucket" {
  description = "Bucket CI uploads the SPA to."
  value       = aws_s3_bucket.web.bucket
}

output "alb_arn_suffix" {
  description = "ALB dimension for CloudWatch metrics and autoscaling."
  value       = aws_lb.this.arn_suffix
}

output "target_group_arns" {
  description = "Target group ARN by service: chat-api, registry-api."
  value       = { for k, tg in aws_lb_target_group.this : k => tg.arn }

  # ECS rejects a target group that no listener uses yet.
  depends_on = [aws_lb_listener_rule.service]
}

output "target_group_arn_suffixes" {
  description = "Target group dimensions for CloudWatch metrics and autoscaling."
  value       = { for k, tg in aws_lb_target_group.this : k => tg.arn_suffix }
}
