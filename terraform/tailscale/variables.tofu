variable "operator" {
  description = "Who may use the tailnet. The owner group avoids an e-mail address in Git."
  type        = string
  default     = "autogroup:owner"
}
