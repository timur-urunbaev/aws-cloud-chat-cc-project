variable "name" {
  description = "Prefix for resource names, for example `xop-dev`."
  type        = string
}

variable "vpc_cidr" {
  description = "VPC address range. Must be a /16: subnets are carved out of it."
  type        = string
  default     = "10.0.0.0/16"

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0)) && endswith(var.vpc_cidr, "/16")
    error_message = "vpc_cidr must be a valid /16 range."
  }
}

variable "excluded_az_ids" {
  description = "AZ ids to avoid. CloudFront VPC origins do not support use1-az3; ids of other regions are ignored."
  type        = list(string)
  default     = ["use1-az3"]
}
