variable "name" {
  description = "Prefix for resource names, for example `xop-dev`."
  type        = string
}

variable "vpc_id" {
  description = "VPC id. It must have an internet gateway, which VPC origins require."
  type        = string
}

variable "private_subnet_ids" {
  description = "Subnets for the ALB when `edge_mode` is `vpc_origin`."
  type        = list(string)
}

variable "public_subnet_ids" {
  description = "Subnets for the ALB when `edge_mode` is `public_alb`."
  type        = list(string)
}

variable "alb_security_group_id" {
  description = "ALB security group. Must accept only the CloudFront prefix list."
  type        = string
}

variable "edge_mode" {
  description = "`vpc_origin`: private ALB. `public_alb`: fallback if VPC origins are unavailable or buffer SSE; public ALB that accepts only CloudFront with a secret header."
  type        = string
  default     = "vpc_origin"

  validation {
    condition     = contains(["vpc_origin", "public_alb"], var.edge_mode)
    error_message = "edge_mode must be vpc_origin or public_alb."
  }
}

variable "origin_secret" {
  description = "Value of the X-Origin-Verify header. Only for `public_alb`, and it ends up in Terraform state."
  type        = string
  default     = null
  sensitive   = true

  validation {
    condition     = var.edge_mode != "public_alb" || try(length(var.origin_secret) >= 32, false)
    error_message = "public_alb needs an origin_secret of at least 32 characters."
  }
}

variable "waf_rate_limit" {
  description = "Requests allowed per IP in 5 minutes. Load tests from one address need a higher value."
  type        = number
  default     = 2000
}
