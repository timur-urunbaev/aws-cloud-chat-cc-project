locals {
  tags = { component = "auth" }

  # Login domains are unique per region across all AWS accounts, and public, so
  # the suffix is a hash rather than the account id itself.
  domain = "${var.name}-${substr(sha256(data.aws_caller_identity.current.account_id), 0, 8)}"
}

data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

resource "aws_cognito_user_pool" "this" {
  name = var.name

  # Managed Login needs Essentials: Lite only has the classic hosted UI. Both
  # are free up to 10,000 monthly active users.
  user_pool_tier = "ESSENTIALS"

  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  username_configuration {
    case_sensitive = false
  }

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = false
    temporary_password_validity_days = 7
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  # The environment is destroyed nightly.
  deletion_protection = "INACTIVE"

  tags = local.tags
}

resource "aws_cognito_user_pool_domain" "this" {
  domain                = local.domain
  user_pool_id          = aws_cognito_user_pool.this.id
  managed_login_version = 2
}

# The web client is a public SPA: no secret, authorization code only. Cognito
# checks PKCE whenever the client sends a code_challenge but cannot require it,
# so the SPA must always send one (004 T005).
resource "aws_cognito_user_pool_client" "web" {
  name         = "web"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  supported_identity_providers         = ["COGNITO"]

  callback_urls = [for u in var.app_urls : "${u}/auth/callback"]
  logout_urls   = [for u in var.app_urls : "${u}/"]

  # Listed so that the defaults do not apply: they include
  # ALLOW_REFRESH_TOKEN_AUTH, which cannot be combined with rotation.
  explicit_auth_flows = ["ALLOW_USER_SRP_AUTH"]

  # Each refresh token works once, so a stolen one is soon useless.
  refresh_token_rotation {
    feature                    = "ENABLED"
    retry_grace_period_seconds = 10
  }

  access_token_validity  = 60
  id_token_validity      = 60
  refresh_token_validity = 1

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }

  enable_token_revocation       = true
  prevent_user_existence_errors = "ENABLED"
}

# Managed Login shows no pages until the client has a style.
resource "aws_cognito_managed_login_branding" "web" {
  user_pool_id                = aws_cognito_user_pool.this.id
  client_id                   = aws_cognito_user_pool_client.web.id
  use_cognito_provided_values = true
}

# Appears in tokens as the `cognito:groups` claim. Members are added by hand.
resource "aws_cognito_user_group" "admins" {
  name         = "admins"
  description  = "Can register MCP servers, edit tool policies and see usage"
  user_pool_id = aws_cognito_user_pool.this.id
}
