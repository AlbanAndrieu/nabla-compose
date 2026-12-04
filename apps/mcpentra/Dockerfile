# Lokka (Microsoft Graph MCP, stdio only) behind mcp-proxy (streamable HTTP, inbound bearer).
FROM python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

# Single-maintainer community package: version AND tarball digest pinned; bump only after
# reviewing the upstream diff (README.md). 2.1.2 (19/06/2026): 2.2.0 was two days old on 04/12.
# A failed digest check must stop the build, not be hidden by the pipe.
SHELL ["/bin/ash", "-eo", "pipefail", "-c"]

ARG LOKKA_VERSION=2.1.2
ARG LOKKA_SHA256=6d90dd0233434aa4b25f60b8193c7eec62ad03071abc553bb885c114d058a5dc

# Alpine's nodejs follows the pinned base image; the npm tarball and PyPI package are pinned.
# hadolint ignore=DL3018
RUN apk add --no-cache nodejs npm \
    && wget -qO /tmp/lokka.tgz "https://registry.npmjs.org/@merill/lokka/-/lokka-${LOKKA_VERSION}.tgz" \
    && echo "${LOKKA_SHA256}  /tmp/lokka.tgz" | sha256sum -c - \
    && npm install --global --omit=dev /tmp/lokka.tgz \
    && rm -f /tmp/lokka.tgz \
    && npm cache clean --force \
    && pip install --no-cache-dir mcp-proxy==0.15.0 \
    # Lokka appends its log next to its own code; the root filesystem is read-only.
    && ln -sf /dev/stderr /usr/local/lib/node_modules/@merill/lokka/build/mcp-server.log

COPY --chmod=755 entrypoint.sh /usr/local/bin/mcpentra-entrypoint

LABEL name="mcpentra" version="2.1.2"
USER 65532:65532
# The bearer guards /mcp, so the probe only checks that mcp-proxy accepts connections (--port=8000).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python3", "-c", "import socket; socket.create_connection(('127.0.0.1', 8000), 3).close()"]
ENTRYPOINT ["mcpentra-entrypoint"]
