# Encryption at rest uses AWS managed KMS keys (aws/rds, aws/elasticache,
# aws/secretsmanager): no monthly fee, and no keys left behind by the nightly
# destroy.

locals {
  db_username = "xop"
}

# --- PostgreSQL ---

resource "aws_db_subnet_group" "this" {
  name       = var.name
  subnet_ids = var.subnet_ids

  tags = { component = "rds" }
}

resource "aws_db_parameter_group" "this" {
  name_prefix = "${var.name}-pg16-"
  family      = "postgres16"

  # Already the default since PostgreSQL 15; set here so it cannot drift.
  parameter {
    name  = "rds.force_ssl"
    value = "1"
    # What AWS reports for this default. "immediate" shows a change in every plan.
    apply_method = "pending-reboot"
  }

  tags = { component = "rds" }

  lifecycle {
    create_before_destroy = true
  }
}

# Exists only during apply and is different in every run, so it goes only into
# the secret. The database reads the secret back: if an apply stops halfway, the
# next one still gives the database the password that was stored.
ephemeral "random_password" "db" {
  length  = 40
  special = false
}

resource "aws_secretsmanager_secret" "db" {
  name                    = "${var.name}/db"
  description             = "PostgreSQL password"
  recovery_window_in_days = 0 # otherwise the name stays taken after the nightly destroy

  tags = { component = "rds" }
}

resource "aws_secretsmanager_secret_version" "db" {
  secret_id                = aws_secretsmanager_secret.db.id
  secret_string_wo         = ephemeral.random_password.db.result
  secret_string_wo_version = var.password_version
}

ephemeral "aws_secretsmanager_secret_version" "db" {
  secret_id  = aws_secretsmanager_secret.db.id
  version_id = aws_secretsmanager_secret_version.db.version_id
}

resource "aws_db_instance" "this" {
  identifier = var.name

  engine                     = "postgres"
  engine_version             = "16"
  auto_minor_version_upgrade = true
  instance_class             = "db.t4g.micro"
  parameter_group_name       = aws_db_parameter_group.this.name

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = var.db_name
  username = local.db_username
  # Write-only: never saved to state. `manage_master_user_password` would be
  # simpler, but in this account CreateDBInstance then fails with InternalFailure.
  password_wo         = ephemeral.aws_secretsmanager_secret_version.db.secret_string
  password_wo_version = var.password_version

  multi_az               = var.multi_az
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [var.rds_security_group_id]
  publicly_accessible    = false

  backup_retention_period = 1
  apply_immediately       = true # otherwise the Multi-AZ switch waits for the maintenance window

  # The environment is destroyed nightly: data is disposable, and a leftover
  # snapshot or backup would be billed.
  deletion_protection      = false
  skip_final_snapshot      = true
  delete_automated_backups = true

  tags = { component = "rds" }
}

# --- Valkey ---

# Always encrypted in transit: clients must use TLS (rediss://). There is no
# password; access is limited by the security group.
resource "aws_elasticache_serverless_cache" "this" {
  name                 = var.name
  description          = "Sessions, rate limits, pending confirmations, tool cache"
  engine               = "valkey"
  major_engine_version = "8"

  subnet_ids         = var.subnet_ids
  security_group_ids = [var.valkey_security_group_id]

  # Caps only. Setting `minimum` would be billed even when the cache is idle.
  cache_usage_limits {
    data_storage {
      maximum = var.valkey_max_storage_gb
      unit    = "GB"
    }

    ecpu_per_second {
      maximum = var.valkey_max_ecpu_per_second
    }
  }

  # Everything in it is ephemeral (constitution, principle VII).
  snapshot_retention_limit = 0

  tags = { component = "valkey" }
}
