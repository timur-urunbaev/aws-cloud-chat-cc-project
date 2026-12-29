variable "oidc_provider_arn" {
  description = "ARN of the GitHub OIDC provider in this account."
  type        = string
}

variable "github_repository" {
  description = "Repository allowed to assume the roles. The ids never change or get reused, unlike names: `curl https://api.github.com/repos/<owner>/<name>` shows both."
  type = object({
    owner    = string
    owner_id = number
    name     = string
    id       = number
  })
}

variable "account_id" {
  description = "AWS account id."
  type        = string
}

variable "region" {
  description = "Region of the environment."
  type        = string
}

variable "project" {
  description = "Value of the `project` tag."
  type        = string
}

variable "name_prefix" {
  description = "Prefix of the environment's resources, e.g. `xop-dev`."
  type        = string
}

variable "state_bucket_arn" {
  description = "Terraform state bucket."
  type        = string
}

variable "state_key" {
  description = "State object of the environment."
  type        = string
}

variable "ecr_repository_arns" {
  description = "Repositories the deploy role may push to."
  type        = list(string)
}
