# One token per MCP server. chat-api and registry-api read them at run time by
# name, so a server registered live needs no redeploy: its token only has to be
# stored under the same prefix.
locals {
  mcp_token_prefix = "${local.name}/mcp/"
}

# Ephemeral: the values exist only during apply and are never saved to state.
# They are written once, and again when `token_version` changes.
ephemeral "random_password" "token" {
  for_each = toset(concat(local.mcp_servers, ["internal"]))

  length  = 48
  special = false
}

resource "aws_secretsmanager_secret" "mcp_token" {
  for_each = toset(local.mcp_servers)

  name                    = "${local.mcp_token_prefix}${each.key}"
  description             = "Bearer token ${each.key} expects from its callers"
  recovery_window_in_days = 0 # otherwise the name stays taken after the nightly destroy

  tags = { component = each.key }
}

resource "aws_secretsmanager_secret_version" "mcp_token" {
  for_each = aws_secretsmanager_secret.mcp_token

  secret_id                = each.value.id
  secret_string_wo         = ephemeral.random_password.token[each.key].result
  secret_string_wo_version = var.token_version
}

# chat-api sends it to registry-api on /internal/* endpoints.
resource "aws_secretsmanager_secret" "internal_token" {
  name                    = "${local.name}/internal-token"
  description             = "Token chat-api uses for registry-api internal endpoints"
  recovery_window_in_days = 0

  tags = { component = "registry-api" }
}

resource "aws_secretsmanager_secret_version" "internal_token" {
  secret_id                = aws_secretsmanager_secret.internal_token.id
  secret_string_wo         = ephemeral.random_password.token["internal"].result
  secret_string_wo_version = var.token_version
}

data "aws_iam_policy_document" "read_mcp_tokens" {
  statement {
    sid       = "ReadMcpTokens"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:aws:secretsmanager:${var.region}:${data.aws_caller_identity.current.account_id}:secret:${local.mcp_token_prefix}*"]
  }
}

# Created by infra/bootstrap. Not read in mock mode, so the environment works
# before any key is set.
data "aws_secretsmanager_secret" "llm" {
  for_each = var.llm_provider == "mock" ? toset([]) : toset(["anthropic"]) # and openai with the fallback, 001 T030

  name = "${var.project}/llm/${each.key}"
}
