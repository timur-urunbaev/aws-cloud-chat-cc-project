variable "name" {
  description = "Prefix and dashboard name, for example `xop-dev`."
  type        = string
}

variable "environment" {
  description = "Value of the `environment` dimension in the application metrics."
  type        = string
}

variable "region" {
  description = "Region the dashboard reads metrics from."
  type        = string
}

variable "cluster_name" {
  description = "ECS cluster name."
  type        = string
}

variable "service_names" {
  description = "ECS services on the dashboard."
  type        = list(string)
}

variable "alb_arn_suffix" {
  description = "ALB dimension."
  type        = string
}

variable "chat_target_group_arn_suffix" {
  description = "Target group dimension of chat-api."
  type        = string
}

variable "alert_topic_arn" {
  description = "SNS topic the alarms publish to."
  type        = string
}

variable "error_rate_percent" {
  description = "Alarm when more than this share of requests ends with 5xx."
  type        = number
  default     = 5
}

variable "latency_p95_seconds" {
  description = "Alarm when chat-api p95 is above this. 3 s is SC-001 of 001-chat-core."
  type        = number
  default     = 3
}

variable "llm_cost_usd_per_hour" {
  description = "Alarm when the LLM providers cost more than this in an hour."
  type        = number
  default     = 1
}
