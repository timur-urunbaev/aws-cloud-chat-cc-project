mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

variables {
  alert_email = "alerts@example.com"
}

run "bootstrap" {
  # Plan only: prevent_destroy would block the cleanup after an apply.
  command = plan

  assert {
    condition     = length(aws_ecr_repository.service) == 6
    error_message = "Each of the six services needs a repository."
  }

  assert {
    condition     = alltrue([for r in aws_ecr_repository.service : r.image_tag_mutability == "IMMUTABLE" && one(r.image_scanning_configuration).scan_on_push])
    error_message = "Repositories must have immutable tags and scan on push."
  }

  assert {
    condition     = alltrue([for p in aws_ecr_lifecycle_policy.service : jsondecode(p.policy).rules[0].selection.countNumber == 10])
    error_message = "Repositories must keep the last 10 images."
  }

  assert {
    condition     = one(aws_s3_bucket_versioning.state.versioning_configuration).status == "Enabled"
    error_message = "State must be versioned."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.state.block_public_acls && aws_s3_bucket_public_access_block.state.block_public_policy && aws_s3_bucket_public_access_block.state.ignore_public_acls && aws_s3_bucket_public_access_block.state.restrict_public_buckets
    error_message = "The state bucket must not be public."
  }
}

run "budget" {
  command = plan

  assert {
    condition     = toset([for n in aws_budgets_budget.course.notification : n.threshold if n.notification_type == "ACTUAL" && n.threshold_type == "PERCENTAGE"]) == toset([50, 80, 100])
    error_message = "Alerts must fire at 50, 80 and 100 % of the budget."
  }

  assert {
    condition     = alltrue([for n in aws_budgets_budget.course.notification : n.subscriber_email_addresses == toset(["alerts@example.com"])])
    error_message = "Every alert needs a recipient."
  }

  assert {
    condition     = aws_budgets_budget.course.limit_amount == "100" && aws_budgets_budget.course.time_unit == "ANNUALLY" && !one(aws_budgets_budget.course.cost_types).include_credit
    error_message = "The budget must cover the whole course and count usage paid with credits."
  }
}

run "alerts" {
  command = plan

  assert {
    condition     = aws_sns_topic.alerts.name == "xop-alerts" && aws_sns_topic_subscription.email.endpoint == "alerts@example.com"
    error_message = "envs/dev expects the topic xop-alerts, and it needs a recipient."
  }
}

run "cloudtrail" {
  command = plan

  assert {
    condition     = aws_cloudtrail.account.is_multi_region_trail && aws_cloudtrail.account.enable_log_file_validation
    error_message = "The trail must cover all regions and validate its files."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.trail.block_public_acls && aws_s3_bucket_public_access_block.trail.block_public_policy && aws_s3_bucket_public_access_block.trail.ignore_public_acls && aws_s3_bucket_public_access_block.trail.restrict_public_buckets
    error_message = "The trail bucket must not be public."
  }
}

run "rejects_bad_email" {
  command = plan

  variables {
    alert_email = "nobody"
  }

  expect_failures = [var.alert_email]
}
