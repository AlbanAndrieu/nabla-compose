terraform {
  required_version = ">= 1.8.0"
  # HCP workspace sentinel-nabla-state (org nabla, local execution), separate
  # from entra-nabla-state: applied from the workstation only, never by CI.
  backend "remote" {}
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "= 4.66.0"
    }
  }
}

provider "azurerm" {
  features {}
  tenant_id       = var.tenant_id
  subscription_id = var.subscription_id
  use_cli         = true
  use_oidc        = false
  # Register only what this unit uses, not the provider's broad "core" set.
  resource_provider_registrations = "none"
  # microsoft.aadiam backs the Entra diagnostic setting: unregistered, Azure
  # answers 409 InvalidAuthenticationToken with an empty message (06/12).
  resource_providers_to_register = [
    "microsoft.aadiam",
    "Microsoft.Consumption",
    "Microsoft.Insights",
    "Microsoft.OperationalInsights",
    "Microsoft.OperationsManagement",
    "Microsoft.SecurityInsights",
  ]
}
