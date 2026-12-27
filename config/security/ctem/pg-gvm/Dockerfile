# Shared PostgreSQL candidate, matching apps/postgresbackup/compose.yml.
# Build the server target for TrueNAS; default target is the disposable fixture.
FROM postgres:18.6-trixie@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6 AS server
LABEL name="pg-gvm" version="18.6.0"
ARG EXPECTED_SERVER_PACKAGE_SET_SHA256=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
COPY pg-gvm/install-packages.sh /tmp/pg-gvm-install.sh
RUN /bin/bash /tmp/pg-gvm-install.sh server "$EXPECTED_SERVER_PACKAGE_SET_SHA256" \
    && rm -f /tmp/pg-gvm-install.sh
# The server retains the official PostgreSQL ENTRYPOINT, CMD and PGDATA.
# Only the disposable qualification target installs pgTAP or changes startup.
FROM server AS qualification
LABEL name="pg-gvm-qualification" version="18.6.0"
ARG EXPECTED_PACKAGE_SET_SHA256=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
COPY pg-gvm/install-packages.sh /tmp/pg-gvm-install.sh
RUN /bin/bash /tmp/pg-gvm-install.sh qualification "$EXPECTED_PACKAGE_SET_SHA256" \
    && rm -f /tmp/pg-gvm-install.sh

COPY pg-gvm-preflight.sql pg-gvm-runtime-gate.sql /qualification/
COPY pg-gvm/bootstrap.sql pg-gvm/setup.sql pg-gvm/smoke.sql pg-gvm/run.sh /qualification/
USER 999:999
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin", "LC_ALL=C", "HOME=/work", "TMPDIR=/work", "/usr/bin/timeout", "--kill-after=15s", "180s", "/bin/bash", "/qualification/run.sh"]
