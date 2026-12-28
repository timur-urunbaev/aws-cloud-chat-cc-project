variable "region" {
  description = "AWS region for the state bucket."
  type        = string
  default     = "us-east-1"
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
