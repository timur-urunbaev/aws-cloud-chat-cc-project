locals {
  # Repositories created after 2026-07-15 get this subject format, with ids. The
  # older `repo:<owner>/<name>:...` never matches their tokens.
  # https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims
  subject = format("repo:%s@%d/%s@%d",
    var.github_repository.owner, var.github_repository.owner_id,
    var.github_repository.name, var.github_repository.id,
  )

  # GitHub gives no OIDC token to pull requests from forks, so `pull_request`
  # means someone with write access to the repository.
  roles = {
    gha-plan   = { subject = "${local.subject}:pull_request", description = "terraform plan on pull requests, read-only" }
    gha-deploy = { subject = "${local.subject}:ref:refs/heads/main", description = "Deploys from main" }
  }

  state_object_arn = "${var.state_bucket_arn}/${var.state_key}"
  ecs_arn          = "arn:aws:ecs:${var.region}:${var.account_id}"
}

data "aws_iam_policy_document" "assume" {
  for_each = local.roles

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Exact match, no wildcards.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [each.value.subject]
    }
  }
}

resource "aws_iam_role" "this" {
  for_each = local.roles

  name               = each.key
  description        = each.value.description
  assume_role_policy = data.aws_iam_policy_document.assume[each.key].json

  tags = { component = "ci" }
}

# --- gha-plan ---

# A plan refreshes every resource, so a hand-written list would break with each
# new module. The deny below takes back what ReadOnlyAccess gives on data.
# Run the plan with `-lock=false`: this role cannot write the lock file.
resource "aws_iam_role_policy_attachment" "plan_read_only" {
  role       = aws_iam_role.this["gha-plan"].name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan" {
  # modules/data opens this secret as an ephemeral resource, also during plan.
  # The database accepts connections only from inside the VPC.
  statement {
    sid       = "ReadDatabaseSecret"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:aws:secretsmanager:${var.region}:${var.account_id}:secret:${var.name_prefix}/db-*"]
  }

  statement {
    sid           = "DenyObjectsExceptState"
    effect        = "Deny"
    actions       = ["s3:GetObject", "s3:GetObjectVersion"]
    not_resources = [local.state_object_arn]
  }

  statement {
    sid    = "DenyUserData"
    effect = "Deny"
    actions = [
      "cognito-idp:AdminGetUser",
      "cognito-idp:ListUsers",
      "cognito-idp:ListUsersInGroup",
      "logs:FilterLogEvents",
      "logs:GetLogEvents",
      "logs:GetLogRecord",
      "logs:GetQueryResults",
      "logs:StartLiveTail",
      "logs:StartQuery",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "plan" {
  name   = "plan"
  role   = aws_iam_role.this["gha-plan"].id
  policy = data.aws_iam_policy_document.plan.json
}

# --- gha-deploy ---

data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"] # no resource-level permissions
  }

  statement {
    sid = "PushImages"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = var.ecr_repository_arns
  }

  # Bucket name, distribution id, subnets: `terraform output`.
  statement {
    sid       = "ReadOutputs"
    actions   = ["s3:GetObject"]
    resources = [local.state_object_arn]
  }

  statement {
    sid       = "ListStateBucket"
    actions   = ["s3:ListBucket"]
    resources = [var.state_bucket_arn]
  }

  statement {
    sid       = "ReadTaskDefinitions"
    actions   = ["ecs:DescribeTaskDefinition", "ecs:ListTaskDefinitions"]
    resources = ["*"] # no resource-level permissions
  }

  statement {
    sid       = "RegisterTaskDefinitions"
    actions   = ["ecs:RegisterTaskDefinition"]
    resources = ["${local.ecs_arn}:task-definition/${var.name_prefix}-*:*"]
  }

  statement {
    sid       = "UpdateServices"
    actions   = ["ecs:DescribeServices", "ecs:UpdateService"]
    resources = ["${local.ecs_arn}:service/${var.name_prefix}/*"]
  }

  statement {
    sid       = "RunMigration"
    actions   = ["ecs:RunTask"]
    resources = ["${local.ecs_arn}:task-definition/${var.name_prefix}-*:*"]

    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = ["${local.ecs_arn}:cluster/${var.name_prefix}"]
    }
  }

  statement {
    sid       = "WatchMigration"
    actions   = ["ecs:DescribeTasks"]
    resources = ["${local.ecs_arn}:task/${var.name_prefix}/*"]
  }

  # Tags only while creating, so existing resources cannot be re-tagged.
  statement {
    sid     = "TagOnCreate"
    actions = ["ecs:TagResource"]
    resources = [
      "${local.ecs_arn}:task-definition/${var.name_prefix}-*:*",
      "${local.ecs_arn}:task/${var.name_prefix}/*",
    ]

    condition {
      test     = "StringEquals"
      variable = "ecs:CreateAction"
      values   = ["RegisterTaskDefinition", "RunTask"]
    }
  }

  # Role names come from modules/ecs-service. Does not match the gha-* roles.
  statement {
    sid     = "PassServiceRoles"
    actions = ["iam:PassRole"]
    resources = [
      "arn:aws:iam::${var.account_id}:role/${var.name_prefix}-*-execution",
      "arn:aws:iam::${var.account_id}:role/${var.name_prefix}-*-task",
    ]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }

  # The environment is recreated often: the bucket gets a random suffix and the
  # distribution a random id, hence a prefix and a tag.
  statement {
    sid       = "ListWebBucket"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.name_prefix}-web-*"]
  }

  statement {
    sid       = "SyncWeb"
    actions   = ["s3:DeleteObject", "s3:GetObject", "s3:PutObject"]
    resources = ["arn:aws:s3:::${var.name_prefix}-web-*/*"]
  }

  statement {
    sid       = "InvalidateCache"
    actions   = ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"]
    resources = ["arn:aws:cloudfront::${var.account_id}:distribution/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/project"
      values   = [var.project]
    }
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy"
  role   = aws_iam_role.this["gha-deploy"].id
  policy = data.aws_iam_policy_document.deploy.json
}
