variable "region" {
  description = "AWS region for all resources."
  type        = string
}

variable "project" {
  description = "Project name, used as a prefix and as the `project` tag."
  type        = string
}

variable "environment" {
  description = "Environment name."
  type        = string
}

variable "multi_az" {
  description = "Run RDS in two AZs. Turn on only for experiment E2."
  type        = bool
  default     = false
}

variable "edge_mode" {
  description = "`vpc_origin` (private ALB) or `public_alb` (fallback)."
  type        = string
  default     = "vpc_origin"
}

variable "origin_secret" {
  description = "Only for `edge_mode = \"public_alb\"`. Pass as TF_VAR_origin_secret, never in tfvars."
  type        = string
  default     = null
  sensitive   = true
}

variable "waf_rate_limit" {
  description = "Requests allowed per IP in 5 minutes. Raise for load tests."
  type        = number
  default     = 2000
}

variable "image_tags" {
  description = "Image tag (commit SHA) by service. Services left out run a stub."
  type        = map(string)
  default     = {}

  validation {
    condition     = length(setsubtract(keys(var.image_tags), ["chat-api", "registry-api", "mcp-taxi", "mcp-food", "mcp-billing", "mcp-commerce"])) == 0
    error_message = "image_tags contains an unknown service."
  }
}

variable "llm_provider" {
  description = "`mock` needs no keys and costs nothing. `anthropic` needs the secret xop/llm/anthropic to have a value."
  type        = string
  default     = "mock"

  validation {
    condition     = contains(["mock", "anthropic"], var.llm_provider)
    error_message = "llm_provider must be mock or anthropic."
  }
}

variable "mcp_capacity" {
  description = "`spot` is cheaper, but MCP servers stay down while Spot is short. Use `on_demand` for the defense."
  type        = string
  default     = "spot"

  validation {
    condition     = contains(["spot", "on_demand"], var.mcp_capacity)
    error_message = "mcp_capacity must be spot or on_demand."
  }
}

variable "token_version" {
  description = "Increase to generate new MCP and internal tokens. Services must then be redeployed."
  type        = number
  default     = 1
}
