variable "adguard_host" {
  description = "AdGuard Home web address on the LAN, host:port."
  type        = string
  default     = "172.17.0.24:30004"
}

variable "upstream_dns" {
  description = "Encrypted upstream resolvers. Not Quad9: it stopped serving France on 2026-11-24."
  type        = list(string)
  default     = ["https://cloudflare-dns.com/dns-query", "https://1.1.1.1/dns-query"]

  validation {
    condition     = length(var.upstream_dns) >= 2 && alltrue([for url in var.upstream_dns : can(regex("^(https|tls|quic|h3)://", url))])
    error_message = "At least two upstreams, all encrypted (https, tls, quic or h3)."
  }
}
