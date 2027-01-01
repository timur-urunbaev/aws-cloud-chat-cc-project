data "aws_caller_identity" "current" {}

locals {
  mcp_servers = ["mcp-taxi", "mcp-food", "mcp-billing", "mcp-commerce"]
  ports       = merge({ chat-api = 8000, registry-api = 8000 }, { for s in local.mcp_servers : s => 8080 })

  # A service without a tag in `image_tags` runs a stub that answers 200 to
  # every GET, so the platform can be tested before the real images exist.
  images = {
    for s, port in local.ports : s => {
      uri = (
        contains(keys(var.image_tags), s)
        ? "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.amazonaws.com/${var.project}/${s}:${var.image_tags[s]}"
        : "public.ecr.aws/docker/library/python:3.12-slim"
      )
      # Also for a stub: CI replaces it with an image from this repository.
      ecr_arn = "arn:aws:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${var.project}/${s}"
      command = contains(keys(var.image_tags), s) ? null : ["python", "-c", templatefile("${path.module}/stub.py", { port = port })]
    }
  }

  # The contract with the application: specs/005-aws-platform/contracts/env.md
  common_env = { for s, port in local.ports : s => { ENVIRONMENT = var.environment, PORT = tostring(port) } }

  api_env = {
    AUTH_MODE         = "cognito"
    COGNITO_ISSUER    = module.auth.issuer
    COGNITO_CLIENT_ID = module.auth.web_client_id
    DB_HOST           = module.data.db_host
    DB_PORT           = tostring(module.data.db_port)
    DB_NAME           = module.data.db_name
    DB_USERNAME       = module.data.db_username
    VALKEY_HOST       = module.data.valkey_host
    VALKEY_PORT       = tostring(module.data.valkey_port)
    VALKEY_CLUSTER    = "true"
    VALKEY_TLS        = "true"

    # By default aws-embedded-metrics sends metrics to a CloudWatch agent when it
    # runs on ECS. There is none, so they would be lost. `local` prints them to
    # the log, and CloudWatch turns them into metrics.
    AWS_EMF_ENVIRONMENT = "local"
    AWS_EMF_NAMESPACE   = "Xop"
  }

  api_secrets = {
    DB_PASSWORD        = { arn = module.data.db_secret_arn }
    INTERNAL_API_TOKEN = { arn = aws_secretsmanager_secret.internal_token.arn }
  }

  llm_secrets = { for k, s in data.aws_secretsmanager_secret.llm : "${upper(k)}_API_KEY" => { arn = s.arn } }

  mcp_secrets = { for s in local.mcp_servers : s => { MCP_AUTH_TOKEN = { arn = aws_secretsmanager_secret.mcp_token[s].arn } } }

  mcp_capacity_providers = {
    (var.mcp_capacity == "spot" ? "FARGATE_SPOT" : "FARGATE") = { weight = 1 }
  }
}

# Creation order matters. Service Connect gives a service only the endpoints
# that existed when it was deployed, so callers come after what they call:
# MCP servers, then registry-api, then chat-api.

module "mcp" {
  source   = "../../modules/ecs-service"
  for_each = toset(local.mcp_servers)

  name               = each.key
  name_prefix        = local.name
  cluster_arn        = module.ecs_cluster.cluster_arn
  cluster_name       = module.ecs_cluster.cluster_name
  namespace_arn      = module.ecs_cluster.namespace_arn
  subnet_ids         = module.network.private_subnet_ids
  security_group_ids = [module.network.security_group_ids["mcp"]]
  capacity_providers = local.mcp_capacity_providers

  image              = local.images[each.key].uri
  ecr_repository_arn = local.images[each.key].ecr_arn
  command            = local.images[each.key].command
  port               = local.ports[each.key]
  environment        = local.common_env[each.key]
  secrets            = local.mcp_secrets[each.key]

  # Tasks fail to start while a secret has no value.
  depends_on = [aws_secretsmanager_secret_version.mcp_token]
}

module "registry_api" {
  source = "../../modules/ecs-service"

  name               = "registry-api"
  name_prefix        = local.name
  cluster_arn        = module.ecs_cluster.cluster_arn
  cluster_name       = module.ecs_cluster.cluster_name
  namespace_arn      = module.ecs_cluster.namespace_arn
  subnet_ids         = module.network.private_subnet_ids
  security_group_ids = [module.network.security_group_ids["registry_api"]]
  load_balancer      = { target_group_arn = module.edge.target_group_arns["registry-api"] }

  image              = local.images["registry-api"].uri
  ecr_repository_arn = local.images["registry-api"].ecr_arn
  command            = local.images["registry-api"].command
  port               = local.ports["registry-api"]
  environment = merge(local.common_env["registry-api"], local.api_env, {
    MCP_INTERNAL_HOSTS = join(",", local.mcp_servers)
    MCP_TOKEN_PREFIX   = local.mcp_token_prefix
  })
  secrets       = local.api_secrets
  task_policies = { read-mcp-tokens = data.aws_iam_policy_document.read_mcp_tokens.json }

  depends_on = [module.mcp, aws_secretsmanager_secret_version.internal_token]
}

module "chat_api" {
  source = "../../modules/ecs-service"

  name                   = "chat-api"
  name_prefix            = local.name
  cluster_arn            = module.ecs_cluster.cluster_arn
  cluster_name           = module.ecs_cluster.cluster_name
  namespace_arn          = module.ecs_cluster.namespace_arn
  subnet_ids             = module.network.private_subnet_ids
  security_group_ids     = [module.network.security_group_ids["chat_api"]]
  load_balancer          = { target_group_arn = module.edge.target_group_arns["chat-api"] }
  service_connect_server = false # nothing calls it inside the cluster

  cpu           = 512
  memory        = 1024
  desired_count = 2
  autoscaling   = { min_capacity = 2, max_capacity = 10 }
  stop_timeout  = 120 # let open streams finish

  image              = local.images["chat-api"].uri
  ecr_repository_arn = local.images["chat-api"].ecr_arn
  command            = local.images["chat-api"].command
  port               = local.ports["chat-api"]
  environment = merge(local.common_env["chat-api"], local.api_env, {
    LLM_PROVIDER     = var.llm_provider
    MCP_TOKEN_PREFIX = local.mcp_token_prefix
    REGISTRY_URL     = "http://registry-api:${local.ports["registry-api"]}/api/registry"
  })
  secrets       = merge(local.api_secrets, local.llm_secrets)
  task_policies = { read-mcp-tokens = data.aws_iam_policy_document.read_mcp_tokens.json }

  depends_on = [module.mcp, module.registry_api, aws_secretsmanager_secret_version.internal_token]
}
