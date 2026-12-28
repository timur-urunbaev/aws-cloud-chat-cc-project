output "vpc_id" {
  description = "VPC id."
  value       = aws_vpc.this.id
}

output "private_subnet_ids" {
  description = "Private subnets for the ALB, ECS tasks, RDS and Valkey."
  value       = [for az in local.azs : aws_subnet.private[az].id]
}

output "public_subnet_ids" {
  description = "Public subnets. Used only by NAT, and by the ALB if `edge_mode = \"public_alb\"`."
  value       = [for az in local.azs : aws_subnet.public[az].id]
}

output "security_group_ids" {
  description = "Security group ids by role: alb, chat_api, registry_api, mcp, rds, valkey."
  value       = { for k, sg in aws_security_group.this : k => sg.id }
}
