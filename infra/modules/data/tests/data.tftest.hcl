# Runs offline: the provider is mocked, nothing is created in AWS.
mock_provider "aws" {
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-east-1:111122223333:secret:xop-test/db-1" }
  }
  mock_resource "aws_elasticache_serverless_cache" {
    defaults = {
      endpoint = [{ address = "xop.serverless.use1.cache.amazonaws.com", port = 6379 }]
    }
  }
}

mock_provider "random" {}

variables {
  name                     = "xop-test"
  subnet_ids               = ["subnet-1", "subnet-2"]
  rds_security_group_id    = "sg-rds"
  valkey_security_group_id = "sg-valkey"
}

run "postgres" {
  assert {
    condition     = aws_db_instance.this.publicly_accessible == false && aws_db_instance.this.vpc_security_group_ids == toset(["sg-rds"])
    error_message = "PostgreSQL must be private and use only its own security group."
  }

  assert {
    condition     = aws_db_instance.this.storage_encrypted
    error_message = "PostgreSQL storage must be encrypted."
  }

  assert {
    condition     = aws_db_instance.this.password == null && aws_db_instance.this.password_wo_version == aws_secretsmanager_secret_version.db.secret_string_wo_version && try(length(aws_secretsmanager_secret_version.db.secret_string), 0) == 0
    error_message = "The password must not be in state, and the database and the secret must change together."
  }

  assert {
    condition     = one([for p in aws_db_parameter_group.this.parameter : p.value if p.name == "rds.force_ssl"]) == "1"
    error_message = "PostgreSQL must refuse connections without TLS."
  }

  assert {
    condition     = aws_db_instance.this.skip_final_snapshot && aws_db_instance.this.delete_automated_backups && !aws_db_instance.this.deletion_protection
    error_message = "Destroy must succeed and leave no billable snapshots or backups."
  }

  assert {
    condition     = aws_db_instance.this.multi_az == false && aws_db_instance.this.instance_class == "db.t4g.micro" && aws_db_instance.this.allocated_storage == 20
    error_message = "The default database must be the cheapest one from the spec."
  }

  assert {
    condition     = output.db_secret_arn == "arn:aws:secretsmanager:us-east-1:111122223333:secret:xop-test/db-1" && aws_secretsmanager_secret.db.recovery_window_in_days == 0
    error_message = "The module must export the secret, and destroy must free its name at once."
  }
}

run "valkey" {
  assert {
    condition     = aws_elasticache_serverless_cache.this.engine == "valkey" && aws_elasticache_serverless_cache.this.security_group_ids == toset(["sg-valkey"])
    error_message = "The cache must be Valkey and use only its own security group."
  }

  assert {
    condition = (
      one(one(aws_elasticache_serverless_cache.this.cache_usage_limits).data_storage).maximum == 1 &&
      one(one(aws_elasticache_serverless_cache.this.cache_usage_limits).ecpu_per_second).maximum == 5000
    )
    error_message = "Valkey must have storage and throughput caps."
  }

  assert {
    condition = (
      try(coalesce(one(one(aws_elasticache_serverless_cache.this.cache_usage_limits).data_storage).minimum, 0), 0) == 0 &&
      try(coalesce(one(one(aws_elasticache_serverless_cache.this.cache_usage_limits).ecpu_per_second).minimum, 0), 0) == 0
    )
    error_message = "Valkey must have no minimums: they are billed even when idle."
  }
}

run "multi_az_switch" {
  variables {
    multi_az = true
  }

  assert {
    condition     = aws_db_instance.this.multi_az && aws_db_instance.this.apply_immediately
    error_message = "E2 must be able to turn Multi-AZ on without waiting for a maintenance window."
  }
}

run "rejects_single_subnet" {
  command = plan

  variables {
    subnet_ids = ["subnet-1"]
  }

  expect_failures = [var.subnet_ids]
}
