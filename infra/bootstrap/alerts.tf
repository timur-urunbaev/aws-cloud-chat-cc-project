# --- Alerts ---

# Here rather than in envs/dev: a subscription has to be confirmed by email, and
# the environment is created again every day.
#
# Not encrypted: CloudWatch alarms cannot publish to a topic that uses the AWS
# managed key, and the messages hold only alarm names and numbers.
resource "aws_sns_topic" "alerts" {
  name = "${var.project}-alerts"

  tags = { component = "observability" }
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
