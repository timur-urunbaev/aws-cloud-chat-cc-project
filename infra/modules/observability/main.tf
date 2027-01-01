locals {
  tags = { component = "observability" }

  # Written by the application, see specs/005-aws-platform/contracts/env.md.
  app_namespace = "Xop"
}

# --- Alarms ---

# No `ok_actions`: every new alarm goes from "no data" to OK, and the environment
# is created each morning, so that would send emails every day.

resource "aws_cloudwatch_metric_alarm" "error_rate" {
  alarm_name        = "${var.name}-api-5xx"
  alarm_description = "More than ${var.error_rate_percent}% of API requests failed in 5 minutes. Look at the logs of chat-api and registry-api."

  comparison_operator = "GreaterThanThreshold"
  threshold           = var.error_rate_percent
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alert_topic_arn]

  # At least 20 errors: a start of the environment gives about 10 (503 until the
  # first task is healthy) and must not send an email every morning.
  metric_query {
    id          = "rate"
    label       = "5xx rate, %"
    return_data = true
    expression  = "IF(FILL(target, 0) + FILL(alb, 0) >= 20, 100 * (FILL(target, 0) + FILL(alb, 0)) / (FILL(requests, 0) + FILL(alb, 0)), 0)"
  }

  # `alb` counts errors of the load balancer itself. Without a healthy task there
  # are only those, and RequestCount leaves them out.
  dynamic "metric_query" {
    for_each = {
      requests = "RequestCount"
      target   = "HTTPCode_Target_5XX_Count"
      alb      = "HTTPCode_ELB_5XX_Count"
    }

    content {
      id = metric_query.key

      metric {
        namespace   = "AWS/ApplicationELB"
        metric_name = metric_query.value
        dimensions  = { LoadBalancer = var.alb_arn_suffix }
        stat        = "Sum"
        period      = 300
      }
    }
  }

  tags = local.tags
}

# Time to the response headers. A stream sends them at once, so its length does
# not count.
resource "aws_cloudwatch_metric_alarm" "latency" {
  alarm_name        = "${var.name}-api-p95"
  alarm_description = "chat-api p95 is above ${var.latency_p95_seconds} s in 3 of the last 5 minutes."

  namespace   = "AWS/ApplicationELB"
  metric_name = "TargetResponseTime"
  dimensions = {
    LoadBalancer = var.alb_arn_suffix
    TargetGroup  = var.chat_target_group_arn_suffix
  }
  extended_statistic = "p95"
  period             = 60

  comparison_operator = "GreaterThanThreshold"
  threshold           = var.latency_p95_seconds
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alert_topic_arn]

  tags = local.tags
}

resource "aws_cloudwatch_metric_alarm" "llm_cost" {
  alarm_name        = "${var.name}-llm-cost"
  alarm_description = "LLM calls cost more than $${var.llm_cost_usd_per_hour} in an hour."

  namespace   = local.app_namespace
  metric_name = "CostUSD"
  dimensions  = { environment = var.environment }
  statistic   = "Sum"
  period      = 3600

  comparison_operator = "GreaterThanThreshold"
  threshold           = var.llm_cost_usd_per_hour
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alert_topic_arn]

  tags = local.tags
}
