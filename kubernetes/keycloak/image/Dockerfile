# Pre-optimized Keycloak for the Nabla Talos cluster.
#
# Why: `kc.sh start` (without --optimized) re-runs the Quarkus augmentation on
# EVERY container start. On the single HDD-backed control-plane node that build
# is CPU+IO heavy enough to deadlock etcd/apiserver (30/11/2026 incident). We do
# the build ONCE here, at image build time on a CPU host, so the node only runs a
# pre-built server with `start --optimized` (fast start, no runtime build).
#
# Build-time options (persisted by `kc.sh build`) must live here. Runtime options
# (db-url, credentials, hostname, TLS trust store, proxy) stay in the Deployment.
ARG KEYCLOAK_IMAGE=quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3

FROM ${KEYCLOAK_IMAGE} AS builder
ENV KC_DB=postgres \
    KC_HEALTH_ENABLED=true \
    KC_METRICS_ENABLED=true
RUN /opt/keycloak/bin/kc.sh build

FROM ${KEYCLOAK_IMAGE}
LABEL name="keycloak-nabla" \
      version="26.8.2-optimized"
COPY --from=builder /opt/keycloak/ /opt/keycloak/
# ENTRYPOINT is inherited from the base (/opt/keycloak/bin/kc.sh); the Deployment
# passes args: ["start","--optimized"].
