variable "tenant_id" {
  description = "Personal Entra Nabla tenant. No workplace tenant is permitted."
  type        = string
  default     = "441414ec-960f-4d6a-a00c-d0d14955a7f1"
  validation {
    condition     = var.tenant_id == "441414ec-960f-4d6a-a00c-d0d14955a7f1"
    error_message = "Refusing a non-Nabla Entra tenant."
  }
}

variable "subscription_id" {
  description = "Personal Azure free-trial subscription (spending limit on)."
  type        = string
  default     = "6391d770-8956-47ab-8696-18ad1d52ecc5"
  validation {
    condition     = var.subscription_id == "6391d770-8956-47ab-8696-18ad1d52ecc5"
    error_message = "Refusing an Azure subscription outside the personal Nabla pilot."
  }
}

variable "location" {
  description = "Azure region of the workspace (EU data residency)."
  type        = string
  default     = "francecentral"
}

variable "daily_quota_gb" {
  description = "Ingestion cap per day. The Sentinel trial covers 10 GB/day for 31 days; 1 GB keeps any later cost bounded."
  type        = number
  default     = 1
  validation {
    condition     = var.daily_quota_gb > 0 && var.daily_quota_gb <= 5
    error_message = "Daily cap must stay between 0 and 5 GB: never unlimited (-1)."
  }
}

variable "budget_eur" {
  description = "Monthly subscription budget that triggers the alerts."
  type        = number
  default     = 30
}

variable "budget_contact_email" {
  description = "Budget alert recipient. Supplied at plan time (TF_VAR_budget_contact_email), never committed."
  type        = string
  sensitive   = true
  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+$", var.budget_contact_email))
    error_message = "Expected one e-mail address."
  }
}

variable "budget_start_date" {
  description = "First day of the budget month (RFC 3339, first of a month)."
  type        = string
  default     = "2026-12-01T00:00:00Z"
}

variable "entra_log_export" {
  description = "Stream Entra logs to the workspace. Sign-in and risk logs need an Entra ID P1/P2 license (P2 trial active since 06/12): set false if it lapses."
  type        = bool
  default     = true
}

variable "keycloak_broker_app_id" {
  description = "Client ID of the Entra app nabla-iam-keycloak-broker (terraform/entra)."
  type        = string
  default     = "61aa33b4-811d-45b4-854f-ff34e80f68a3"
}

variable "keycloak_allowed_user_object_ids" {
  description = "Entra object IDs allowed to sign in through the Keycloak broker: the owner's invited account and the native admin."
  type        = list(string)
  default     = ["8a4ce920-3933-4cc5-b2a2-fda286c03f9f", "7624d7d3-b5f4-4106-8dfd-5778542c0815"]
}

variable "keycloak_allowed_countries" {
  description = "Countries (ISO 3166-1 alpha-2) where a successful broker sign-in is expected."
  type        = list(string)
  default     = ["FR"]
}
