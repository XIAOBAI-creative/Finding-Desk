variable "region" {
  type    = string
  default = "us-west-2"
  validation {
    condition     = can(regex("^us-(west|east)-[12]$", var.region))
    error_message = "Choose a reviewed commercial US region."
  }
}
variable "account_id" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Use the reviewed 12 digit sandbox account ID."
  }
}
variable "suffix" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9]{8}$", var.suffix))
    error_message = "Use a unique eight-character lowercase alphanumeric suffix."
  }
}
variable "expires_at" {
  type = string
  validation {
    condition     = can(timecmp(var.expires_at, var.expires_at))
    error_message = "Provide the agreed RFC 3339 cleanup time."
  }
}
variable "enable_notifications" {
  type    = bool
  default = false
}
provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
  default_tags {
    tags = {
      Project     = "finding-desk"
      Environment = "dev"
      ExpiresAt   = var.expires_at
    }
  }
}
locals {
  prefix = "finding-desk-dev-${var.suffix}"
  functions = {
    api    = 10
    import = 30
  }
  routes = {
    upload    = "POST /api/v1/imports"
    receipt   = "GET /api/v1/imports/{id}"
    dashboard = "GET /api/v1/dashboard"
    events    = "GET /api/v1/findings/{fid}/events"
    change    = "PATCH /api/v1/findings/{fid}"
  }
}
