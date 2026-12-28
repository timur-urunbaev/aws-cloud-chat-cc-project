locals {
  security_groups = {
    alb          = "Internal ALB"
    chat_api     = "chat-api tasks"
    registry_api = "registry-api tasks"
    mcp          = "MCP server tasks"
    rds          = "RDS PostgreSQL"
    valkey       = "ElastiCache Serverless Valkey"
  }

  # The whole chain. Each entry becomes an egress rule on `from` and an
  # ingress rule on `to`. Anything not listed is blocked.
  chain = {
    alb_to_chat_api          = { from = "alb", to = "chat_api", ports = [8000, 8000] }
    alb_to_registry_api      = { from = "alb", to = "registry_api", ports = [8000, 8000] }
    chat_api_to_registry_api = { from = "chat_api", to = "registry_api", ports = [8000, 8000] }
    chat_api_to_mcp          = { from = "chat_api", to = "mcp", ports = [8080, 8080] }
    registry_api_to_mcp      = { from = "registry_api", to = "mcp", ports = [8080, 8080] }
    chat_api_to_rds          = { from = "chat_api", to = "rds", ports = [5432, 5432] }
    registry_api_to_rds      = { from = "registry_api", to = "rds", ports = [5432, 5432] }
    # ElastiCache Serverless uses 6379 and, for reads from replicas, 6380.
    chat_api_to_valkey     = { from = "chat_api", to = "valkey", ports = [6379, 6380] }
    registry_api_to_valkey = { from = "registry_api", to = "valkey", ports = [6379, 6380] }
  }
}

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

# Adopts the VPC default security group and removes all its rules.
resource "aws_default_security_group" "this" {
  vpc_id = aws_vpc.this.id

  tags = merge(local.tags, { Name = "${var.name}-default-unused" })
}

resource "aws_security_group" "this" {
  for_each = local.security_groups

  name        = "${var.name}-${replace(each.key, "_", "-")}"
  description = each.value
  vpc_id      = aws_vpc.this.id

  tags = merge(local.tags, { Name = "${var.name}-${replace(each.key, "_", "-")}" })
}

# HTTP only: without a custom domain there is no certificate for the ALB. The
# prefix list counts as 55 of the 60 rules a group allows, so a second port
# would not fit without a quota increase.
resource "aws_vpc_security_group_ingress_rule" "alb_from_cloudfront" {
  security_group_id = aws_security_group.this["alb"].id
  description       = "HTTP from CloudFront"
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80

  tags = local.tags
}

resource "aws_vpc_security_group_ingress_rule" "chain" {
  for_each = local.chain

  security_group_id            = aws_security_group.this[each.value.to].id
  description                  = "From ${replace(each.value.from, "_", "-")}"
  referenced_security_group_id = aws_security_group.this[each.value.from].id
  ip_protocol                  = "tcp"
  from_port                    = each.value.ports[0]
  to_port                      = each.value.ports[1]

  tags = local.tags
}

resource "aws_vpc_security_group_egress_rule" "chain" {
  for_each = local.chain

  security_group_id            = aws_security_group.this[each.value.from].id
  description                  = "To ${replace(each.value.to, "_", "-")}"
  referenced_security_group_id = aws_security_group.this[each.value.to].id
  ip_protocol                  = "tcp"
  from_port                    = each.value.ports[0]
  to_port                      = each.value.ports[1]

  tags = local.tags
}

# LLM APIs, ECR, Secrets Manager and CloudWatch, through the NAT gateway. MCP
# servers need it too: Fargate pulls images and ships logs over the task's own
# network interface, and there are no interface endpoints (research.md).
resource "aws_vpc_security_group_egress_rule" "https" {
  for_each = toset(["chat_api", "registry_api", "mcp"])

  security_group_id = aws_security_group.this[each.key].id
  description       = "HTTPS to the internet and AWS APIs"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443

  tags = local.tags
}
