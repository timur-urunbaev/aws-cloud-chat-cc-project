# --- Budget ---

# The $100 limit is for the whole course, so the period is a year: a monthly
# budget would start from zero every month.
resource "aws_budgets_budget" "course" {
  name         = "${var.project}-course"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_usd)
  limit_unit   = "USD"
  time_unit    = "ANNUALLY"

  # Count what is used, even while credits pay for it. Otherwise the budget
  # shows zero until the credits run out.
  cost_types {
    include_credit = false
    include_refund = false
  }

  dynamic "notification" {
    for_each = [50, 80, 100]

    content {
      notification_type          = "ACTUAL"
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
