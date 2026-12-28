locals {
  name = "${var.project}-${var.environment}"
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project     = var.project
      environment = var.environment
      managed_by  = "terraform"
      # Fallback so nothing is untagged; each module sets its own `component`.
      component = "shared"
    }
  }
}

module "network" {
  source = "../../modules/network"

  name = local.name
}

module "ecs_cluster" {
  source = "../../modules/ecs-cluster"

  name = local.name
}

module "data" {
  source = "../../modules/data"

  name                     = local.name
  subnet_ids               = module.network.private_subnet_ids
  rds_security_group_id    = module.network.security_group_ids["rds"]
  valkey_security_group_id = module.network.security_group_ids["valkey"]
  multi_az                 = var.multi_az
}

module "auth" {
  source = "../../modules/auth"

  name = local.name
  # CloudFront and the local Vite dev server.
  app_urls = [module.edge.url, "http://localhost:5173"]
}

module "edge" {
  source = "../../modules/edge"

  name                  = local.name
  vpc_id                = module.network.vpc_id
  private_subnet_ids    = module.network.private_subnet_ids
  public_subnet_ids     = module.network.public_subnet_ids
  alb_security_group_id = module.network.security_group_ids["alb"]
  edge_mode             = var.edge_mode
  origin_secret         = var.origin_secret
  waf_rate_limit        = var.waf_rate_limit
}
