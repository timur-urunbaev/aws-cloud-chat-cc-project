variable "name" {
  description = "Service name, for example `chat-api`. Also the Service Connect DNS name."
  type        = string
}

variable "name_prefix" {
  description = "Environment prefix, for example `xop-dev`."
  type        = string
}

# --- Placement ---

variable "cluster_arn" {
  description = "ECS cluster ARN."
  type        = string
}

variable "cluster_name" {
  description = "ECS cluster name, used by Application Auto Scaling."
  type        = string
}

variable "namespace_arn" {
  description = "Service Connect namespace ARN."
  type        = string
}

variable "subnet_ids" {
  description = "Private subnets for the tasks."
  type        = list(string)
}

variable "security_group_ids" {
  description = "Security groups for the tasks."
  type        = list(string)
}

variable "capacity_providers" {
  description = "Capacity provider strategy. ECS does not move tasks from FARGATE_SPOT to FARGATE when Spot is short: weights only split tasks."
  type = map(object({
    weight = number
    base   = optional(number, 0)
  }))
  default = {
    FARGATE = { weight = 1 }
  }
}

# --- Container ---

variable "image" {
  description = "Initial ARM64 image URI with tag. Later deploys are done by CI."
  type        = string
}

variable "ecr_repository_arn" {
  description = "ECR repository the image is pulled from. Null for public images."
  type        = string
  default     = null
}

variable "command" {
  description = "Overrides the image command."
  type        = list(string)
  default     = null
}

variable "port" {
  description = "Container port."
  type        = number
}

variable "cpu" {
  description = "Task CPU units. Includes the Service Connect proxy."
  type        = number
  default     = 256
}

variable "memory" {
  description = "Task memory in MiB. Includes the Service Connect proxy."
  type        = number
  default     = 512
}

variable "environment" {
  description = "Plain environment variables. Never put secrets here."
  type        = map(string)
  default     = {}
}

variable "secrets" {
  description = "Environment variables read from Secrets Manager. `json_key` picks one field of a JSON secret."
  type = map(object({
    arn      = string
    json_key = optional(string)
  }))
  default = {}
}

variable "secrets_kms_key_arn" {
  description = "Customer managed KMS key the secrets are encrypted with, if any."
  type        = string
  default     = null
}

variable "health_check_command" {
  description = "Container health check. Defaults to GET /healthz with Python, since slim images have no curl."
  type        = list(string)
  default     = null
}

variable "stop_timeout" {
  description = "Seconds between SIGTERM and SIGKILL, so open streams can finish. Fargate allows up to 120."
  type        = number
  default     = 30

  validation {
    condition     = var.stop_timeout >= 0 && var.stop_timeout <= 120
    error_message = "stop_timeout must be between 0 and 120."
  }
}

# --- Permissions ---

variable "task_policies" {
  description = "Inline IAM policies (JSON) for the task role, by name. Empty means the application has no AWS permissions."
  type        = map(string)
  default     = {}
}

# --- Networking ---

variable "service_connect_server" {
  description = "Publish the service as http://<name>:<port> to other services. False means client only."
  type        = bool
  default     = true
}

variable "load_balancer" {
  description = "ALB target group to register with. Null for internal services."
  type = object({
    target_group_arn  = string
    grace_period_secs = optional(number, 60)
  })
  default = null
}

# --- Scaling ---

variable "desired_count" {
  description = "Task count at creation. Later changes are ignored: autoscaling or the CLI owns the count."
  type        = number
  default     = 1
}

variable "autoscaling" {
  description = "Task count limits. Null means a fixed count. Scaling policies are added in T024."
  type = object({
    min_capacity = number
    max_capacity = number
  })
  default = null
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention."
  type        = number
  default     = 14
}
