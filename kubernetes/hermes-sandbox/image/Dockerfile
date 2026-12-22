# hermes-homelab-sandbox: image for the hermes-homelab-offline SandboxTemplate.
# Offline homelab checks only: git, just, pre-commit, docker-compose config.
# No kubectl, no Docker daemon/CLI, no credentials. Tool versions and
# checksums mirror mise.lock; update both together.
FROM python:3.14.9-slim-bookworm@sha256:945c2676dc2b18e0c1f16879244122c57c0ffede60006bf3df159c507a31bcae
LABEL name="hermes-homelab-sandbox" \
      version="0.1.0"

ARG TARGETARCH
ARG COMPOSE_VERSION=5.8.1
ARG COMPOSE_SHA256_AMD64=cf2713394ca63900da5d00e0be12045634cea93a504e1ab2f2ae24eed7f2d359
ARG COMPOSE_SHA256_ARM64=e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce
ARG JUST_VERSION=1.60.0
ARG JUST_SHA256_AMD64=c8f0c3c43a4ad4061857a491dce23427f2828f24cff2ebb6dd8d8024ba79a131
ARG JUST_SHA256_ARM64=0f87f3faa0b6de4316e75e599543d9011476299702015191ad085870466125ca
ARG PRE_COMMIT_VERSION=4.7.0
ARG PRE_COMMIT_SHA256=393488513aed286d7a5a978a1fe79b2f5a8802927242a2d241ff10c1a8e8c885

# Debian package versions move with the pinned base image.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/*

SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -eux; \
    case "${TARGETARCH:-amd64}" in \
      amd64) compose_arch=x86_64; just_arch=x86_64; compose_sha="${COMPOSE_SHA256_AMD64}"; just_sha="${JUST_SHA256_AMD64}" ;; \
      arm64) compose_arch=aarch64; just_arch=aarch64; compose_sha="${COMPOSE_SHA256_ARM64}"; just_sha="${JUST_SHA256_ARM64}" ;; \
      *) echo "unsupported arch: ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    curl -fsSLo /usr/local/bin/docker-compose \
      "https://github.com/docker/compose/releases/download/v${COMPOSE_VERSION}/docker-compose-linux-${compose_arch}"; \
    echo "${compose_sha}  /usr/local/bin/docker-compose" | sha256sum -c -; \
    curl -fsSLo /tmp/just.tar.gz \
      "https://github.com/casey/just/releases/download/${JUST_VERSION}/just-${JUST_VERSION}-${just_arch}-unknown-linux-musl.tar.gz"; \
    echo "${just_sha}  /tmp/just.tar.gz" | sha256sum -c -; \
    tar -xzf /tmp/just.tar.gz -C /usr/local/bin just; \
    curl -fsSLo /usr/local/lib/pre-commit.pyz \
      "https://github.com/pre-commit/pre-commit/releases/download/v${PRE_COMMIT_VERSION}/pre-commit-${PRE_COMMIT_VERSION}.pyz"; \
    echo "${PRE_COMMIT_SHA256}  /usr/local/lib/pre-commit.pyz" | sha256sum -c -; \
    printf '#!/bin/sh\nexec python3 /usr/local/lib/pre-commit.pyz "$@"\n' > /usr/local/bin/pre-commit; \
    chmod 0755 /usr/local/bin/docker-compose /usr/local/bin/just /usr/local/bin/pre-commit; \
    rm -f /tmp/just.tar.gz; \
    apt-get purge -y --auto-remove curl; \
    docker-compose version; just --version; pre-commit --version; git --version; \
    if command -v kubectl || command -v docker; then exit 1; fi

RUN groupadd --gid 1000 sandbox \
    && useradd --uid 1000 --gid 1000 --home-dir /workspace --no-create-home --shell /bin/bash sandbox

ENV HOME=/workspace \
    PRE_COMMIT_HOME=/tmp/pre-commit \
    PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
WORKDIR /workspace
CMD ["sleep", "infinity"]
