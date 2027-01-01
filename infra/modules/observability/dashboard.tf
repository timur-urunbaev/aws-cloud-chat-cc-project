locals {
  alb  = ["LoadBalancer", var.alb_arn_suffix]
  chat = ["TargetGroup", var.chat_target_group_arn_suffix, "LoadBalancer", var.alb_arn_suffix]
  env  = ["environment", var.environment]

  # One line per provider or tool, including those added later.
  search = {
    for id, q in {
      tokens_in     = { by = "provider", metric = "TokensIn", stat = "Sum" }
      tokens_out    = { by = "provider", metric = "TokensOut", stat = "Sum" }
      tokens_cached = { by = "provider", metric = "TokensCached", stat = "Sum" }
      cost          = { by = "provider", metric = "CostUSD", stat = "Sum" }
      ttft_p50      = { by = "provider", metric = "TTFT", stat = "p50" }
      ttft_p95      = { by = "provider", metric = "TTFT", stat = "p95" }
      tool_latency  = { by = "service", metric = "ToolLatency", stat = "p95" }
      tool_errors   = { by = "service", metric = "ToolErrors", stat = "Sum" }
    } : id => "SEARCH('{${local.app_namespace},environment,${q.by}} MetricName=\"${q.metric}\" environment=\"${var.environment}\"', '${q.stat}')"
  }

  # Three widgets in a row, 8 of 24 columns each.
  widgets = [
    {
      title = "Requests per minute"
      stat  = "Sum"
      metrics = [
        concat(["AWS/ApplicationELB", "RequestCount"], local.alb, [{ label = "requests" }]),
      ]
    },
    {
      title = "Errors 5xx per minute"
      stat  = "Sum"
      metrics = [
        concat(["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count"], local.alb, [{ label = "from the services" }]),
        concat(["AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count"], local.alb, [{ label = "from the ALB" }]),
      ]
    },
    {
      title = "chat-api latency, s"
      metrics = [
        concat(["AWS/ApplicationELB", "TargetResponseTime"], local.chat, [{ label = "p50", stat = "p50" }]),
        concat(["AWS/ApplicationELB", "TargetResponseTime"], local.chat, [{ label = "p95", stat = "p95" }]),
      ]
      annotations = { horizontal = [{ label = "alarm", value = var.latency_p95_seconds }] }
    },
    {
      title   = "Running tasks"
      stat    = "Average"
      metrics = [for s in var.service_names : ["ECS/ContainerInsights", "RunningTaskCount", "ClusterName", var.cluster_name, "ServiceName", s, { label = s }]]
    },
    {
      title   = "CPU, %"
      stat    = "Average"
      metrics = [for s in var.service_names : ["AWS/ECS", "CPUUtilization", "ClusterName", var.cluster_name, "ServiceName", s, { label = s }]]
    },
    {
      title = "Active streams"
      stat  = "Sum" # every task reports its own count once a minute
      metrics = [
        concat([local.app_namespace, "ActiveStreams"], local.env, [{ label = "streams" }]),
      ]
    },
    {
      title = "LLM tokens"
      metrics = [
        [{ id = "i", expression = local.search.tokens_in, label = "in" }],
        [{ id = "o", expression = local.search.tokens_out, label = "out" }],
        [{ id = "c", expression = local.search.tokens_cached, label = "cached" }],
      ]
    },
    {
      title = "LLM cost, $"
      metrics = [
        [{ id = "c", expression = local.search.cost, label = "" }],
      ]
    },
    {
      title = "Time to first token, ms, and fallbacks"
      metrics = [
        [{ id = "a", expression = local.search.ttft_p50, label = "p50" }],
        [{ id = "b", expression = local.search.ttft_p95, label = "p95" }],
        concat([local.app_namespace, "LLMFallback"], local.env, [{ label = "fallbacks", stat = "Sum", yAxis = "right" }]),
      ]
    },
    {
      title = "Tool latency p95, ms"
      metrics = [
        [{ id = "l", expression = local.search.tool_latency, label = "" }],
      ]
    },
    {
      title = "Tool errors"
      metrics = [
        [{ id = "e", expression = local.search.tool_errors, label = "" }],
      ]
    },
    {
      title = "Confirmations and blocked payments"
      stat  = "Sum"
      metrics = [
        for m in ["ConfirmationsRequested", "ConfirmationsAccepted", "PaymentsBlocked"] :
        concat([local.app_namespace, m], local.env, [{ label = m }])
      ]
    },
  ]
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = var.name

  dashboard_body = jsonencode({
    start = "-PT3H"
    widgets = concat(
      [{
        type   = "alarm"
        x      = 0
        y      = 0
        width  = 24
        height = 2
        properties = {
          title = "Alarms"
          alarms = [
            aws_cloudwatch_metric_alarm.error_rate.arn,
            aws_cloudwatch_metric_alarm.latency.arn,
            aws_cloudwatch_metric_alarm.llm_cost.arn,
          ]
        }
      }],
      [for i, w in local.widgets : {
        type   = "metric"
        x      = i % 3 * 8
        y      = 2 + floor(i / 3) * 6
        width  = 8
        height = 6
        properties = merge(
          {
            title   = w.title
            region  = var.region
            view    = "timeSeries"
            period  = 60
            metrics = w.metrics
            yAxis   = { left = { min = 0 } }
          },
          { for k in ["stat", "annotations"] : k => w[k] if can(w[k]) },
        )
      }],
    )
  })
}
