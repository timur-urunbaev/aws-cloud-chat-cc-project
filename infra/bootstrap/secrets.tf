# --- LLM API keys ---

# Here so that the keys survive the nightly destroy. Terraform creates only the
# empty containers: values are set by hand (infra/README.md) and never pass
# through Terraform, so an apply cannot overwrite them.
resource "aws_secretsmanager_secret" "llm" {
  for_each = toset(["anthropic", "openai"])

  name        = "${var.project}/llm/${each.key}"
  description = "API key for ${each.key}. Value is set out-of-band."

  tags = { component = "llm-keys" }
}
