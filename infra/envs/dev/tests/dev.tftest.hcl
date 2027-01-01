# Runs offline: providers are mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "111122223333" }
  }
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b", "ap-south-1c"] }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:ap-south-1:111122223333:secret:xop/llm/mock-abcdef" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:ap-south-1:111122223333:secret:mock-abcdef" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111122223333:role/mock" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:ap-south-1:111122223333:log-group:mock" }
  }
  mock_resource "aws_service_discovery_http_namespace" {
    defaults = { arn = "arn:aws:servicediscovery:ap-south-1:111122223333:namespace/ns-test" }
  }
  mock_resource "aws_ecs_task_definition" {
    defaults = { arn = "arn:aws:ecs:ap-south-1:111122223333:task-definition/mock:1" }
  }
  mock_resource "aws_cloudwatch_metric_alarm" {
    defaults = { arn = "arn:aws:cloudwatch:ap-south-1:111122223333:alarm:mock" }
  }
  mock_resource "aws_lb" {
    defaults = { arn = "arn:aws:elasticloadbalancing:ap-south-1:111122223333:loadbalancer/app/mock/1" }
  }
  mock_resource "aws_lb_listener" {
    defaults = { arn = "arn:aws:elasticloadbalancing:ap-south-1:111122223333:listener/app/mock/1/2" }
  }
  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:ap-south-1:111122223333:targetgroup/mock/3" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock" }
  }
  mock_resource "aws_wafv2_web_acl" {
    defaults = { arn = "arn:aws:wafv2:us-east-1:111122223333:global/webacl/mock/4" }
  }
  mock_resource "aws_cloudfront_function" {
    defaults = { arn = "arn:aws:cloudfront::111122223333:function/mock" }
  }
  mock_resource "aws_cloudfront_distribution" {
    defaults = {
      arn         = "arn:aws:cloudfront::111122223333:distribution/E1"
      domain_name = "d111.cloudfront.net"
    }
  }
  mock_resource "aws_cognito_user_pool" {
    defaults = { id = "ap-south-1_TestPool1" }
  }
  mock_resource "aws_db_instance" {
    defaults = {
      address = "db.test"
      port    = 5432
    }
  }
  mock_resource "aws_elasticache_serverless_cache" {
    defaults = { endpoint = [{ address = "valkey.test", port = 6379 }] }
  }
}

mock_provider "random" {}

run "defaults" {
  assert {
    condition     = toset(keys(module.mcp)) == toset(["mcp-taxi", "mcp-food", "mcp-billing", "mcp-commerce"]) && module.registry_api.service_name == "registry-api" && module.chat_api.service_name == "chat-api"
    error_message = "All six services must be deployed."
  }

  assert {
    condition     = keys(local.mcp_capacity_providers) == ["FARGATE_SPOT"]
    error_message = "MCP servers must run on Spot by default."
  }

  assert {
    condition     = length(local.llm_secrets) == 0 && length(data.aws_secretsmanager_secret.llm) == 0
    error_message = "Mock mode must not need LLM keys."
  }

  assert {
    condition     = alltrue([for i in local.images : i.command != null])
    error_message = "Without image tags every service must run the stub."
  }

  assert {
    condition     = alltrue([for s, i in local.images : endswith(i.ecr_arn, ":repository/xop/${s}")])
    error_message = "Every service must be able to pull its own image: CI replaces the stub."
  }

  assert {
    condition     = one(data.aws_iam_policy_document.read_mcp_tokens.statement).resources == toset(["arn:aws:secretsmanager:ap-south-1:111122223333:secret:xop-dev/mcp/*"])
    error_message = "The APIs must read only MCP tokens at run time."
  }

  assert {
    condition     = alltrue([for s, v in aws_secretsmanager_secret_version.mcp_token : v.secret_string == null || v.secret_string == ""]) && alltrue([for s in local.mcp_secrets : keys(s) == ["MCP_AUTH_TOKEN"]])
    error_message = "Tokens must not be in state, and an MCP server must see only its own token."
  }

  assert {
    condition     = alltrue([for s in aws_secretsmanager_secret.mcp_token : s.recovery_window_in_days == 0]) && aws_secretsmanager_secret.internal_token.recovery_window_in_days == 0
    error_message = "Secrets must be deleted at once, or the morning apply fails on a taken name."
  }
}

run "real_images_and_llm" {
  variables {
    image_tags   = { chat-api = "abc123" }
    llm_provider = "anthropic"
    mcp_capacity = "on_demand"
  }

  assert {
    condition     = local.images["chat-api"].uri == "111122223333.dkr.ecr.ap-south-1.amazonaws.com/xop/chat-api:abc123" && local.images["chat-api"].command == null && local.images["mcp-taxi"].command != null
    error_message = "Only services with a tag must switch to their real image."
  }

  assert {
    condition     = toset(keys(local.llm_secrets)) == toset(["ANTHROPIC_API_KEY", "OPENAI_API_KEY"])
    error_message = "chat-api needs both the primary and the fallback key."
  }

  assert {
    condition     = keys(local.mcp_capacity_providers) == ["FARGATE"]
    error_message = "on_demand must move MCP servers off Spot."
  }
}

run "rejects_unknown_service" {
  command = plan

  variables {
    image_tags = { chat = "abc123" }
  }

  expect_failures = [var.image_tags]
}
