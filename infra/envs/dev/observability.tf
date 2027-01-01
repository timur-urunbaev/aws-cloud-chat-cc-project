module "observability" {
  source = "../../modules/observability"

  name                         = local.name
  environment                  = var.environment
  region                       = var.region
  cluster_name                 = module.ecs_cluster.cluster_name
  service_names                = keys(local.ports)
  alb_arn_suffix               = module.edge.alb_arn_suffix
  chat_target_group_arn_suffix = module.edge.target_group_arn_suffixes["chat-api"]

  # From infra/bootstrap. Built from its name, like the ECR addresses: the plan
  # in CI must not depend on the state of bootstrap.
  alert_topic_arn = "arn:aws:sns:${var.region}:${data.aws_caller_identity.current.account_id}:${var.project}-alerts"
}
