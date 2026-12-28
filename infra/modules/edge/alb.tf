resource "aws_lb" "this" {
  name               = var.name
  load_balancer_type = "application"
  internal           = var.edge_mode == "vpc_origin"
  subnets            = var.edge_mode == "vpc_origin" ? var.private_subnet_ids : var.public_subnet_ids
  security_groups    = [var.alb_security_group_id]

  idle_timeout               = 300 # long SSE streams
  drop_invalid_header_fields = true

  tags = local.tags
}

resource "aws_lb_target_group" "this" {
  for_each = toset(["chat-api", "registry-api"])

  name        = "${var.name}-${each.key}"
  vpc_id      = var.vpc_id
  target_type = "ip"
  protocol    = "HTTP"
  port        = 8000

  # Streams last minutes, so request count alone would load tasks unevenly.
  load_balancing_algorithm_type = "least_outstanding_requests"
  deregistration_delay          = 60

  health_check {
    path                = "/healthz"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }

  tags = local.tags
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  protocol          = "HTTP"
  port              = 80

  # Anything the rules below do not match, including requests without the
  # secret header in public_alb mode.
  default_action {
    type = "fixed-response"

    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }

  tags = local.tags
}

# Service-to-service endpoints go through Service Connect, never through the
# ALB. This is a second barrier: registry-api must authenticate them itself.
resource "aws_lb_listener_rule" "block_internal" {
  listener_arn = aws_lb_listener.http.arn
  priority     = 10

  action {
    type = "fixed-response"

    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }

  condition {
    path_pattern {
      values = ["/api/registry/internal", "/api/registry/internal/*"]
    }
  }

  tags = local.tags
}

resource "aws_lb_listener_rule" "service" {
  for_each = {
    registry-api = { priority = 20, paths = ["/api/registry", "/api/registry/*"] }
    chat-api     = { priority = 30, paths = ["/api/*"] }
  }

  listener_arn = aws_lb_listener.http.arn
  priority     = each.value.priority

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.this[each.key].arn
  }

  condition {
    path_pattern {
      values = each.value.paths
    }
  }

  dynamic "condition" {
    for_each = var.edge_mode == "public_alb" ? [1] : []

    content {
      http_header {
        http_header_name = "X-Origin-Verify"
        values           = [var.origin_secret]
      }
    }
  }

  tags = local.tags
}
