# Not mocked: the policies are rendered for real, which works offline. Plan only.
provider "aws" {
  region                      = "ap-south-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
}

variables {
  oidc_provider_arn   = "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
  github_repository   = { owner = "octo-org", owner_id = 123456, name = "octo-repo", id = 456789 }
  account_id          = "111122223333"
  region              = "ap-south-1"
  project             = "xop"
  name_prefix         = "xop-dev"
  state_bucket_arn    = "arn:aws:s3:::xop-tfstate"
  state_key           = "envs/dev/terraform.tfstate"
  ecr_repository_arns = ["arn:aws:ecr:ap-south-1:111122223333:repository/xop/chat-api"]
}

run "trust" {
  command = plan

  assert {
    condition     = jsondecode(aws_iam_role.this["gha-plan"].assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:octo-org@123456/octo-repo@456789:pull_request"
    error_message = "gha-plan must trust only pull requests of this repository."
  }

  assert {
    condition     = jsondecode(aws_iam_role.this["gha-deploy"].assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:octo-org@123456/octo-repo@456789:ref:refs/heads/main"
    error_message = "gha-deploy must trust only the main branch of this repository."
  }

  assert {
    condition = alltrue([for r in aws_iam_role.this :
      jsondecode(r.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com"
    ])
    error_message = "Both roles must check the token audience."
  }
}

run "plan_role" {
  command = plan

  assert {
    condition = alltrue([for s in jsondecode(aws_iam_role_policy.plan.policy).Statement :
      s.Effect == "Deny" || (s.Action == "secretsmanager:GetSecretValue" && s.Resource == "arn:aws:secretsmanager:ap-south-1:111122223333:secret:xop-dev/db-*")
    ])
    error_message = "Beyond ReadOnlyAccess, gha-plan may only read the database secret."
  }

  assert {
    condition = anytrue([for s in jsondecode(aws_iam_role_policy.plan.policy).Statement :
      s.Effect == "Deny" && try(s.NotResource, "") == "arn:aws:s3:::xop-tfstate/envs/dev/terraform.tfstate"
    ])
    error_message = "gha-plan must not read objects other than the state."
  }
}

run "deploy_role" {
  command = plan

  assert {
    condition = toset([for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement : s.Sid if try(s.Resource, "") == "*"]) == toset([
      "EcrLogin", "ReadTaskDefinitions",
    ])
    error_message = "Only actions without resource-level permissions may use `*`."
  }

  assert {
    condition     = !strcontains(aws_iam_role_policy.deploy.policy, "secretsmanager:") && !can(regex("\"[a-z0-9-]+:\\*\"", aws_iam_role_policy.deploy.policy))
    error_message = "gha-deploy must not read secrets or have whole-service permissions."
  }

  assert {
    condition = one([for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement : s if s.Sid == "PassServiceRoles"]) == {
      Sid    = "PassServiceRoles"
      Effect = "Allow"
      Action = "iam:PassRole"
      Resource = [
        "arn:aws:iam::111122223333:role/xop-dev-*-task",
        "arn:aws:iam::111122223333:role/xop-dev-*-execution",
      ]
      Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } }
    }
    error_message = "gha-deploy may pass only the service roles, and only to ECS tasks."
  }
}
