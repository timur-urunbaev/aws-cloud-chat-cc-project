# Runs offline: the provider is mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_lb" {
    defaults = { arn = "arn:aws:elasticloadbalancing:us-east-1:111122223333:loadbalancer/app/xop-test/1" }
  }
  mock_resource "aws_lb_listener" {
    defaults = { arn = "arn:aws:elasticloadbalancing:us-east-1:111122223333:listener/app/xop-test/1/2" }
  }
  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:us-east-1:111122223333:targetgroup/xop-test/3" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::xop-test-web" }
  }
  mock_resource "aws_wafv2_web_acl" {
    defaults = { arn = "arn:aws:wafv2:us-east-1:111122223333:global/webacl/xop-test/4" }
  }
  mock_resource "aws_cloudfront_function" {
    defaults = { arn = "arn:aws:cloudfront::111122223333:function/spa" }
  }
  mock_resource "aws_cloudfront_distribution" {
    defaults = {
      arn         = "arn:aws:cloudfront::111122223333:distribution/E1"
      domain_name = "d111.cloudfront.net"
    }
  }
}

variables {
  name                  = "xop-test"
  vpc_id                = "vpc-1"
  private_subnet_ids    = ["subnet-private-1", "subnet-private-2"]
  public_subnet_ids     = ["subnet-public-1", "subnet-public-2"]
  alb_security_group_id = "sg-alb"
}

run "private_by_default" {
  assert {
    condition     = aws_lb.this.internal && aws_lb.this.subnets == toset(["subnet-private-1", "subnet-private-2"])
    error_message = "The ALB must be internal and in private subnets."
  }

  assert {
    condition     = length(aws_cloudfront_vpc_origin.alb) == 1 && one([for o in aws_cloudfront_distribution.this.origin : length(o.vpc_origin_config) if o.origin_id == "api"]) == 1
    error_message = "CloudFront must reach the ALB through a VPC origin."
  }

  assert {
    condition     = aws_lb.this.idle_timeout == 300 && one([for o in aws_cloudfront_distribution.this.origin : one(o.vpc_origin_config).origin_read_timeout if o.origin_id == "api"]) == 60
    error_message = "Timeouts must allow long SSE streams."
  }

  assert {
    condition     = output.url == "https://d111.cloudfront.net"
    error_message = "The URL must work as a Cognito app URL: https and no trailing slash."
  }
}

run "routing" {
  assert {
    condition     = aws_lb_listener_rule.block_internal.priority < aws_lb_listener_rule.service["registry-api"].priority && aws_lb_listener_rule.service["registry-api"].priority < aws_lb_listener_rule.service["chat-api"].priority
    error_message = "Rules must be checked in this order: block internal, registry-api, chat-api."
  }

  assert {
    condition     = one(aws_lb_listener_rule.block_internal.action).type == "fixed-response" && contains(one(one(aws_lb_listener_rule.block_internal.condition).path_pattern).values, "/api/registry/internal/*")
    error_message = "Internal registry endpoints must not be reachable from the internet."
  }

  assert {
    condition     = one(aws_lb_listener.http.default_action).type == "fixed-response"
    error_message = "Unmatched requests must not reach a service."
  }

  assert {
    condition = (
      one(aws_cloudfront_distribution.this.ordered_cache_behavior).path_pattern == "/api/*" &&
      one(aws_cloudfront_distribution.this.ordered_cache_behavior).cache_policy_id == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" &&
      one(aws_cloudfront_distribution.this.ordered_cache_behavior).compress == false &&
      one(aws_cloudfront_distribution.this.ordered_cache_behavior).origin_request_policy_id == "216adef6-5c7f-47e4-b989-5492eafa07d3"
    )
    error_message = "API responses must be neither cached nor compressed, and all viewer headers must reach the API."
  }

  assert {
    condition     = length(aws_cloudfront_distribution.this.custom_error_response) == 0
    error_message = "Custom error pages would replace API errors with HTML."
  }
}

run "security" {
  assert {
    condition     = one(aws_cloudfront_distribution.this.default_cache_behavior).viewer_protocol_policy == "redirect-to-https" && one(aws_cloudfront_distribution.this.ordered_cache_behavior).viewer_protocol_policy == "https-only"
    error_message = "Viewers must use HTTPS."
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.web.block_public_policy && aws_s3_bucket_public_access_block.web.restrict_public_buckets && aws_s3_bucket_public_access_block.web.block_public_acls && aws_s3_bucket_public_access_block.web.ignore_public_acls
    error_message = "The SPA bucket must not be public."
  }

  assert {
    condition     = one(one(data.aws_iam_policy_document.web.statement).condition).values == tolist([aws_cloudfront_distribution.this.arn])
    error_message = "Only this distribution may read the SPA bucket."
  }

  assert {
    condition     = aws_cloudfront_distribution.this.web_acl_id == aws_wafv2_web_acl.this.arn && one(one(one(aws_wafv2_web_acl.this.rule).statement).rate_based_statement).limit == 2000 && length(one(one(aws_wafv2_web_acl.this.rule).action).block) == 1
    error_message = "The WAF must block IPs over the rate limit."
  }
}

run "public_alb_fallback" {
  variables {
    edge_mode     = "public_alb"
    origin_secret = "0123456789abcdef0123456789abcdef"
  }

  assert {
    condition     = !aws_lb.this.internal && aws_lb.this.subnets == toset(["subnet-public-1", "subnet-public-2"]) && length(aws_cloudfront_vpc_origin.alb) == 0
    error_message = "The fallback must use a public ALB without a VPC origin."
  }

  assert {
    condition = alltrue([
      for r in aws_lb_listener_rule.service :
      anytrue([for c in r.condition : try(one(c.http_header).http_header_name == "X-Origin-Verify", false)])
    ])
    error_message = "The public ALB must require the secret header for every service."
  }
}

run "public_alb_needs_secret" {
  command = plan

  variables {
    edge_mode = "public_alb"
  }

  expect_failures = [var.origin_secret]
}
