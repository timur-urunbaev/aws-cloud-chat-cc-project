mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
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
