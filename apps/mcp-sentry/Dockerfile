# Sentry MCP (stdio only) behind mcp-proxy (streamable HTTP, inbound bearer).
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b

# Alpine's nodejs follows the pinned base image; the npm and PyPI packages are pinned.
# hadolint ignore=DL3018
RUN apk add --no-cache nodejs npm \
    && npm install --global --omit=dev @sentry/mcp-server@0.39.0 \
    && npm cache clean --force \
    && pip install --no-cache-dir mcp-proxy==0.15.0

LABEL name="mcp-sentry" version="0.39.0"
USER 65532:65532
# The bearer guards /mcp, so the probe only checks that mcp-proxy accepts connections (--port=8000).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python3", "-c", "import socket; socket.create_connection(('127.0.0.1', 8000), 3).close()"]
ENTRYPOINT ["mcp-proxy"]
