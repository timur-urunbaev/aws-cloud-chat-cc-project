mock_provider "aws" {
  mock_resource "aws_cloudwatch_metric_alarm" {
    defaults = { arn = "arn:aws:cloudwatch:ap-south-1:111122223333:alarm:mock" }
  }
}

variables {
  name                         = "xop-dev"
  environment                  = "dev"
  region                       = "ap-south-1"
  cluster_name                 = "xop-dev"
  service_names                = ["chat-api", "mcp-taxi"]
  alb_arn_suffix               = "app/xop-dev/1"
  chat_target_group_arn_suffix = "targetgroup/xop-dev-chat-api/2"
  alert_topic_arn              = "arn:aws:sns:ap-south-1:111122223333:xop-alerts"
}

run "alarms" {
  assert {
    condition = alltrue([
      for a in [aws_cloudwatch_metric_alarm.error_rate, aws_cloudwatch_metric_alarm.latency, aws_cloudwatch_metric_alarm.llm_cost] :
      a.alarm_actions == toset([var.alert_topic_arn]) && a.treat_missing_data == "notBreaching" && a.ok_actions == null
    ])
    error_message = "Alarms must notify the topic and stay quiet without traffic."
  }

  assert {
    condition     = aws_cloudwatch_metric_alarm.latency.extended_statistic == "p95" && aws_cloudwatch_metric_alarm.latency.threshold == 3
    error_message = "Latency must alarm on p95 above 3 s."
  }

  assert {
    condition     = aws_cloudwatch_metric_alarm.llm_cost.period == 3600 && aws_cloudwatch_metric_alarm.llm_cost.namespace == "Xop" && aws_cloudwatch_metric_alarm.llm_cost.dimensions == tomap({ environment = "dev" })
    error_message = "LLM cost must be summed over an hour and all providers."
  }

  assert {
    condition     = length([for q in aws_cloudwatch_metric_alarm.error_rate.metric_query : q if coalesce(q.return_data, false)]) == 1
    error_message = "A metric math alarm needs exactly one result."
  }
}

run "dashboard" {
  assert {
    condition     = length(jsondecode(aws_cloudwatch_dashboard.this.dashboard_body).widgets) == 13
    error_message = "Expected the alarm list and 12 charts."
  }

  assert {
    condition = alltrue([
      for m in ["RequestCount", "TargetResponseTime", "HTTPCode_Target_5XX_Count", "ActiveStreams", "RunningTaskCount", "TokensIn", "TokensOut", "CostUSD", "ToolLatency", "ToolErrors"] :
      strcontains(aws_cloudwatch_dashboard.this.dashboard_body, m)
    ])
    error_message = "The dashboard must show everything user story 3 lists."
  }
}
