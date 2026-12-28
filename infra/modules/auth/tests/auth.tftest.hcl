# Runs offline: the provider is mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "111122223333" }
  }
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_resource "aws_cognito_user_pool" {
    defaults = { id = "us-east-1_TestPool1" }
  }
}

variables {
  name     = "xop-test"
  app_urls = ["https://d111.cloudfront.net", "http://localhost:5173"]
}

run "auth" {
  assert {
    condition     = aws_cognito_user_pool.this.user_pool_tier == "ESSENTIALS" && aws_cognito_user_pool_domain.this.managed_login_version == 2
    error_message = "Managed Login needs the Essentials tier and domain version 2."
  }

  assert {
    condition     = aws_cognito_user_pool_client.web.generate_secret == false && aws_cognito_user_pool_client.web.allowed_oauth_flows == toset(["code"])
    error_message = "The SPA must be a public client that uses only the authorization code flow."
  }

  assert {
    condition     = aws_cognito_user_pool_client.web.explicit_auth_flows == toset(["ALLOW_USER_SRP_AUTH"]) && one(aws_cognito_user_pool_client.web.refresh_token_rotation).feature == "ENABLED"
    error_message = "Refresh tokens must rotate, and passwords must never be sent to the API directly."
  }

  assert {
    condition     = toset(aws_cognito_user_pool_client.web.callback_urls) == toset(["https://d111.cloudfront.net/auth/callback", "http://localhost:5173/auth/callback"])
    error_message = "Login must return only to the web client."
  }

  assert {
    condition     = aws_cognito_user_pool_client.web.prevent_user_existence_errors == "ENABLED"
    error_message = "Login errors must not reveal which emails are registered."
  }

  assert {
    condition     = one(aws_cognito_user_pool.this.password_policy).minimum_length >= 12 && contains(aws_cognito_user_pool.this.auto_verified_attributes, "email")
    error_message = "Accounts need a verified email and a password of at least 12 characters."
  }

  assert {
    condition     = aws_cognito_user_group.admins.name == "admins"
    error_message = "The admins group must exist: the APIs check it by name."
  }

  assert {
    condition     = !strcontains(output.login_url, "111122223333")
    error_message = "The public login URL must not contain the account id."
  }
}

run "rejects_plain_http" {
  command = plan

  variables {
    app_urls = ["http://example.com"]
  }

  expect_failures = [var.app_urls]
}

run "rejects_wildcard" {
  command = plan

  variables {
    app_urls = ["https://*.cloudfront.net"]
  }

  expect_failures = [var.app_urls]
}
