variable "region" {
  description = "AWS region for the state bucket."
  type        = string
  default     = "ap-south-1"
}

variable "project" {
  description = "Project name, used as a prefix and as the `project` tag."
  type        = string
  default     = "xop"
}

variable "services" {
  description = "Services that get an ECR repository."
  type        = set(string)
  default     = ["chat-api", "registry-api", "mcp-taxi", "mcp-food", "mcp-billing", "mcp-commerce"]
}

variable "github_repository" {
  description = "Repository whose workflows may assume the CI roles."
  type = object({
    owner    = string
    owner_id = number
    name     = string
    id       = number
  })
  default = {
    owner    = "timur-urunbaev"
    owner_id = 102403458
    name     = "aws-cloud-chat-cc-project"
    id       = 1515540219
  }
}

variable "alert_email" {
  description = "Address for budget alerts and alarms. Set it in local.auto.tfvars, which is not committed: the repository is public."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "Must be an email address."
  }
}

variable "budget_usd" {
  description = "Spending limit for the whole course."
  type        = number
  default     = 100
}
