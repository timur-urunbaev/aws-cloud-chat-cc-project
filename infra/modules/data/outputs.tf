output "db_host" {
  description = "PostgreSQL host name."
  value       = aws_db_instance.this.address
}

output "db_port" {
  description = "PostgreSQL port."
  value       = aws_db_instance.this.port
}

output "db_name" {
  description = "Database name."
  value       = aws_db_instance.this.db_name
}

output "db_secret_arn" {
  description = "Secret with JSON keys `username` and `password`. Pass to ecs-service with `json_key`."
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}

output "valkey_host" {
  description = "Valkey host name. TLS only, cluster mode protocol."
  value       = aws_elasticache_serverless_cache.this.endpoint[0].address
}

output "valkey_port" {
  description = "Valkey port."
  value       = aws_elasticache_serverless_cache.this.endpoint[0].port
}
