output "user_pool_id" {
  description = "User pool id."
  value       = aws_cognito_user_pool.this.id
}

output "web_client_id" {
  description = "App client id for the SPA. The APIs must check it in the token."
  value       = aws_cognito_user_pool_client.web.id
}

output "issuer" {
  description = "Token issuer. Signing keys are at <issuer>/.well-known/jwks.json."
  value       = "https://cognito-idp.${data.aws_region.current.region}.amazonaws.com/${aws_cognito_user_pool.this.id}"
}

output "login_url" {
  description = "Base URL of Managed Login and the OAuth endpoints."
  value       = "https://${aws_cognito_user_pool_domain.this.domain}.auth.${data.aws_region.current.region}.amazoncognito.com"
}
