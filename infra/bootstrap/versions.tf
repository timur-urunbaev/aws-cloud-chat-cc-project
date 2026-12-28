terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # Local state on purpose: this stack creates the bucket every other stack uses.
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project    = var.project
      component  = "bootstrap"
      managed_by = "terraform"
    }
  }
}
