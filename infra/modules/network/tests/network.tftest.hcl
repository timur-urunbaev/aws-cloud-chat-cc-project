# Runs offline: the provider is mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-1a", "us-east-1b", "us-east-1c"]
    }
  }
}

variables {
  name = "xop-test"
}

run "network" {
  assert {
    condition     = contains(data.aws_availability_zones.available.exclude_zone_ids, "use1-az3")
    error_message = "use1-az3 does not support CloudFront VPC origins and must be excluded."
  }

  assert {
    condition     = length(distinct([for s in aws_subnet.private : s.availability_zone])) == 2 && length(distinct([for s in aws_subnet.public : s.availability_zone])) == 2
    error_message = "Public and private subnets must each span 2 AZs."
  }

  assert {
    condition     = alltrue([for s in concat(values(aws_subnet.private), values(aws_subnet.public)) : s.map_public_ip_on_launch == false])
    error_message = "No subnet may assign public IPs automatically."
  }

  assert {
    condition     = aws_route.private_nat.nat_gateway_id == aws_nat_gateway.this.id && aws_route.private_nat.gateway_id == null
    error_message = "Private subnets must reach the internet only through the NAT gateway."
  }

  assert {
    condition     = alltrue([for a in aws_route_table_association.private : a.route_table_id == aws_route_table.private.id])
    error_message = "Private subnets must use the private route table."
  }

  assert {
    condition     = contains(aws_vpc_endpoint.s3.route_table_ids, aws_route_table.private.id) && aws_vpc_endpoint.s3.vpc_endpoint_type == "Gateway"
    error_message = "S3 traffic from private subnets must use the free gateway endpoint."
  }
}

run "security_group_chain" {
  assert {
    condition = alltrue([
      for r in concat(values(aws_vpc_security_group_ingress_rule.chain), [aws_vpc_security_group_ingress_rule.alb_from_cloudfront]) :
      r.cidr_ipv4 == null && r.cidr_ipv6 == null
    ])
    error_message = "No security group may accept traffic from a CIDR range."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.alb_from_cloudfront.prefix_list_id == data.aws_ec2_managed_prefix_list.cloudfront.id
    error_message = "The ALB must accept traffic only from CloudFront."
  }

  assert {
    condition     = length([for r in aws_vpc_security_group_ingress_rule.chain : r if r.security_group_id == aws_security_group.this["alb"].id]) == 0
    error_message = "The CloudFront rule must be the only way into the ALB."
  }

  assert {
    condition = alltrue([
      for target in ["mcp", "rds", "valkey"] :
      toset([for r in aws_vpc_security_group_ingress_rule.chain : r.referenced_security_group_id if r.security_group_id == aws_security_group.this[target].id])
      == toset([aws_security_group.this["chat_api"].id, aws_security_group.this["registry_api"].id])
    ])
    error_message = "MCP servers, RDS and Valkey must be reachable only from chat-api and registry-api."
  }

  assert {
    condition = alltrue([
      for r in aws_vpc_security_group_egress_rule.https : r.from_port == 443 && r.to_port == 443
    ])
    error_message = "Internet egress must be limited to HTTPS."
  }

  assert {
    condition     = toset(keys(aws_vpc_security_group_egress_rule.https)) == toset(["chat_api", "registry_api", "mcp"])
    error_message = "Only ECS tasks may have internet egress."
  }

  assert {
    condition     = length(aws_default_security_group.this.ingress) == 0 && length(aws_default_security_group.this.egress) == 0
    error_message = "The VPC default security group must have no rules."
  }
}
