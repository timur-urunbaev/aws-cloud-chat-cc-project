output "region" {
  description = "Region the environment is deployed to."
  value       = var.region
}

output "app_url" {
  description = "Public URL. Changes every time the environment is recreated."
  value       = module.edge.url
}

output "web_config" {
  description = "Values the SPA build and its deploy need."
  value = {
    bucket          = module.edge.web_bucket
    distribution_id = module.edge.distribution_id
    client_id       = module.auth.web_client_id
    issuer          = module.auth.issuer
    login_url       = module.auth.login_url
  }
}

output "dashboard_url" {
  description = "CloudWatch dashboard."
  value       = module.observability.dashboard_url
}
