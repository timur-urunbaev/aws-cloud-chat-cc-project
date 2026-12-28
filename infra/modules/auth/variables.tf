variable "name" {
  description = "Prefix for resource names, for example `xop-dev`."
  type        = string
}

variable "app_urls" {
  description = "Origins the web client runs on, without a trailing slash. Login returns to <url>/auth/callback, logout to <url>/."
  type        = list(string)

  validation {
    condition = length(var.app_urls) > 0 && alltrue([
      for u in var.app_urls : can(regex("^(https://[^/*]+|http://localhost(:[0-9]+)?)$", u))
    ])
    error_message = "app_urls must be exact https:// origins or http://localhost, with no path, wildcard or trailing slash."
  }
}
