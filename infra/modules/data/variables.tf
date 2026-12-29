variable "name" {
  description = "Prefix for resource names, for example `xop-dev`."
  type        = string
}

variable "subnet_ids" {
  description = "Private subnets in at least two AZs."
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) >= 2
    error_message = "RDS and Valkey need subnets in at least two AZs."
  }
}

variable "rds_security_group_id" {
  description = "Security group for PostgreSQL."
  type        = string
}

variable "valkey_security_group_id" {
  description = "Security group for Valkey."
  type        = string
}

variable "multi_az" {
  description = "Run a standby in a second AZ. Doubles the instance cost; turned on for experiment E2."
  type        = bool
  default     = false
}

variable "db_name" {
  description = "Name of the initial database."
  type        = string
  default     = "xop"
}

variable "valkey_max_storage_gb" {
  description = "Storage cap, which limits cost. At the cap Valkey evicts keys with a TTL."
  type        = number
  default     = 1
}

variable "valkey_max_ecpu_per_second" {
  description = "Throughput cap, which limits cost. Requests above it are throttled."
  type        = number
  default     = 5000

  validation {
    condition     = var.valkey_max_ecpu_per_second >= 1000
    error_message = "ElastiCache Serverless does not accept a limit below 1000."
  }
}

variable "password_version" {
  description = "Increase to generate a new database password. Services must then be redeployed."
  type        = number
  default     = 1
}
