resource "sonatyperepo_role" "global_readonly" {
  count = var.manage_rbac ? 1 : 0

  id          = "global-readonly"
  name        = "Global Read-Only"
  description = "Read and browse access to all repositories"
  privileges = [
    "nx-repository-view-*-*-browse",
    "nx-repository-view-*-*-read",
  ]
}

resource "sonatyperepo_role" "global_readwrite" {
  count = var.manage_rbac ? 1 : 0

  id          = "global-readwrite"
  name        = "Global Read-Write"
  description = "Full read and write access to all repositories"
  privileges = [
    "nx-repository-view-*-*-browse",
    "nx-repository-view-*-*-read",
    "nx-repository-view-*-*-add",
    "nx-repository-view-*-*-edit",
    "nx-repository-view-*-*-delete",
  ]
}

resource "sonatyperepo_role" "docker_readonly" {
  count = var.manage_rbac ? 1 : 0

  id          = "docker-readonly"
  name        = "Docker Read-Only"
  description = "Read and browse access to all Docker repositories"
  privileges = [
    "nx-repository-view-docker-*-browse",
    "nx-repository-view-docker-*-read",
  ]
}

resource "sonatyperepo_role" "docker_readwrite" {
  count = var.manage_rbac ? 1 : 0

  id          = "docker-readwrite"
  name        = "Docker Read-Write"
  description = "Full read and write access to all Docker repositories"
  privileges = [
    "nx-repository-view-docker-*-browse",
    "nx-repository-view-docker-*-read",
    "nx-repository-view-docker-*-add",
    "nx-repository-view-docker-*-edit",
    "nx-repository-view-docker-*-delete",
  ]
}

# Read-only account of the daily drift check (scripts/infra/opentofu-drift-check.py,
# user nabla-opentofu-drift). Created by hand on 28/11, imported 10/12: refreshing the
# roles, users and realms managed here needs their *-read privileges, else 403.
import {
  for_each = var.manage_rbac ? toset(["nabla-opentofu-read"]) : toset([])
  to       = sonatyperepo_role.opentofu_drift_read[0]
  id       = each.value
}

resource "sonatyperepo_role" "opentofu_drift_read" {
  count = var.manage_rbac ? 1 : 0

  id          = "nabla-opentofu-read"
  name        = "nabla-opentofu-read"
  description = "OpenTofu drift check: read repository and security configuration only"
  privileges = [
    "nx-repository-admin-*-*-read",
    "nx-blobstores-read",
    "nx-roles-read",
    "nx-users-read",
    "nx-settings-read",
  ]
}
