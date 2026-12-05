# shellcheck shell=bash
# Shared Talos/Kubernetes client configuration resolution.
#
# Prefer the current operator's private config directory when populated, while
# preserving the repository-local generated config fallback used by existing
# workstation workflows.

nabla_resolve_talos_client_config() {
  local root="$1"
  local operator_dir="${NABLA_TALOS_CONFIG_DIR:-${HOME}/.config/nabla/talos}"
  local repo_dir="${root}/.talos/generated"

  if [[ -z "${TALOSCONFIG:-}" ]]; then
    if [[ -s "${operator_dir}/talosconfig" ]]; then
      TALOSCONFIG="${operator_dir}/talosconfig"
    else
      TALOSCONFIG="${repo_dir}/talosconfig"
    fi
  fi

  # The ambient KUBECONFIG is the operator's general one (EKS, microk8s, often
  # no current-context: kubectl then falls back to localhost:8080, seen 05/12).
  # Talos scripts must never act on it: the Talos operator kubeconfig wins, and
  # NABLA_TALOS_KUBECONFIG is the explicit override.
  if [[ -n "${NABLA_TALOS_KUBECONFIG:-}" ]]; then
    KUBECONFIG="${NABLA_TALOS_KUBECONFIG}"
  elif [[ -s "${operator_dir}/kubeconfig" ]]; then
    KUBECONFIG="${operator_dir}/kubeconfig"
  elif [[ -z "${KUBECONFIG:-}" ]]; then
    KUBECONFIG="${repo_dir}/kubeconfig"
  fi

  export TALOSCONFIG KUBECONFIG
}
