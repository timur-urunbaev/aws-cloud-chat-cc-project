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
  description = "Secret that holds the database password."
  value       = aws_secretsmanager_secret.db.arn

  # Tasks fail to start while the secret has no value.
  depends_on = [aws_secretsmanager_secret_version.db]
}

output "valkey_host" {
  description = "Valkey host name. TLS only, cluster mode protocol."
  value       = aws_elasticache_serverless_cache.this.endpoint[0].address
}

output "valkey_port" {
  description = "Valkey port."
  value       = aws_elasticache_serverless_cache.this.endpoint[0].port
}

output "db_username" {
  description = "Database user."
  value       = aws_db_instance.this.username
}
