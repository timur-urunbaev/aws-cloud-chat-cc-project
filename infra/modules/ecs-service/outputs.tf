output "service_name" {
  description = "ECS service name."
  value       = aws_ecs_service.this.name
}

output "task_definition_family" {
  description = "Task definition family. CI registers new revisions in it."
  value       = aws_ecs_task_definition.this.family
}

output "task_role_arn" {
  description = "Role the application code runs as."
  value       = aws_iam_role.task.arn
}

output "execution_role_arn" {
  description = "Role ECS uses to start the task."
  value       = aws_iam_role.execution.arn
}

output "autoscaling_resource_id" {
  description = "Scalable target id for scaling policies (T024). Null for fixed-count services."
  value       = one(aws_appautoscaling_target.this[*].resource_id)
}
