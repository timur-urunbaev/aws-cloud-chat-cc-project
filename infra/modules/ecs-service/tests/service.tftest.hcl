# Runs offline: the provider is mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111122223333:role/mock" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:111122223333:log-group:mock" }
  }
  mock_resource "aws_ecs_task_definition" {
    defaults = { arn = "arn:aws:ecs:us-east-1:111122223333:task-definition/mock:1" }
  }
}

variables {
  name               = "mcp-taxi"
  name_prefix        = "xop-test"
  cluster_arn        = "arn:aws:ecs:us-east-1:111122223333:cluster/xop-test"
  cluster_name       = "xop-test"
  namespace_arn      = "arn:aws:servicediscovery:us-east-1:111122223333:namespace/ns-test"
  subnet_ids         = ["subnet-1", "subnet-2"]
  security_group_ids = ["sg-1"]
  image              = "example/mcp-taxi:abc"
  port               = 8080
}

run "defaults" {
  assert {
    condition     = one(aws_ecs_task_definition.this.runtime_platform).cpu_architecture == "ARM64"
    error_message = "Tasks must run on Graviton."
  }

  assert {
    condition     = one(aws_ecs_service.this.network_configuration).assign_public_ip == false
    error_message = "Tasks must not get public IPs."
  }

  assert {
    condition     = one(aws_ecs_service.this.deployment_circuit_breaker).enable && one(aws_ecs_service.this.deployment_circuit_breaker).rollback
    error_message = "Failed deploys must roll back automatically."
  }

  assert {
    condition     = one(one(one(aws_ecs_service.this.service_connect_configuration).service).client_alias).dns_name == "mcp-taxi" && one(one(one(aws_ecs_service.this.service_connect_configuration).service).client_alias).port == 8080
    error_message = "The service must be reachable as http://mcp-taxi:8080."
  }

  assert {
    condition     = length(aws_iam_role_policy.task) == 0
    error_message = "The application must have no AWS permissions unless they are passed in."
  }

  assert {
    condition     = toset([for s in data.aws_iam_policy_document.execution.statement : s.sid]) == toset(["WriteOwnLogs"])
    error_message = "Without secrets and ECR the execution role must only write logs."
  }

  assert {
    condition     = length(aws_appautoscaling_target.this) == 0 && length(aws_ecs_service.this.load_balancer) == 0
    error_message = "Autoscaling and the load balancer must be opt-in."
  }

  assert {
    condition     = aws_ecs_service.this.tags["component"] == "mcp-taxi"
    error_message = "Costs must be tagged per service."
  }
}

run "full" {
  variables {
    name                = "chat-api"
    port                = 8000
    ecr_repository_arn  = "arn:aws:ecr:us-east-1:111122223333:repository/xop/chat-api"
    secrets_kms_key_arn = "arn:aws:kms:us-east-1:111122223333:key/k"
    secrets = {
      ANTHROPIC_API_KEY = { arn = "arn:aws:secretsmanager:us-east-1:111122223333:secret:llm-a" }
      DB_PASSWORD       = { arn = "arn:aws:secretsmanager:us-east-1:111122223333:secret:db-b", json_key = "password" }
    }
    service_connect_server = false
    load_balancer          = { target_group_arn = "arn:aws:elasticloadbalancing:us-east-1:111122223333:targetgroup/t/1" }
    autoscaling            = { min_capacity = 2, max_capacity = 10 }
    task_policies          = { metrics = "{}" }
  }

  assert {
    condition = { for s in jsondecode(aws_ecs_task_definition.this.container_definitions)[0].secrets : s.name => s.valueFrom } == {
      ANTHROPIC_API_KEY = "arn:aws:secretsmanager:us-east-1:111122223333:secret:llm-a"
      DB_PASSWORD       = "arn:aws:secretsmanager:us-east-1:111122223333:secret:db-b:password::"
    }
    error_message = "Secrets must be injected through valueFrom."
  }

  assert {
    condition = toset(one([for s in data.aws_iam_policy_document.execution.statement : s.resources if s.sid == "ReadOwnSecrets"])) == toset([
      "arn:aws:secretsmanager:us-east-1:111122223333:secret:llm-a",
      "arn:aws:secretsmanager:us-east-1:111122223333:secret:db-b",
    ])
    error_message = "The execution role must read only the secrets of this service."
  }

  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.execution.statement : !contains(s.resources, "*") if s.sid != "EcrLogin"])
    error_message = "Only the ECR login may use a wildcard resource."
  }

  assert {
    condition     = length(one(aws_ecs_service.this.service_connect_configuration).service) == 0
    error_message = "A client-only service must not be published."
  }

  assert {
    condition     = one(aws_ecs_service.this.load_balancer).container_port == 8000
    error_message = "The ALB must target the container port."
  }

  assert {
    condition     = aws_appautoscaling_target.this[0].min_capacity == 2 && aws_appautoscaling_target.this[0].max_capacity == 10 && aws_appautoscaling_target.this[0].resource_id == "service/xop-test/chat-api"
    error_message = "Autoscaling limits must apply to this service."
  }

  assert {
    condition     = keys(aws_iam_role_policy.task) == ["metrics"]
    error_message = "Passed task policies must be attached to the task role."
  }
}
