# Shared PostgreSQL candidate, matching apps/postgresbackup/compose.yml.
# Build the server target for TrueNAS; default target is the disposable fixture.
FROM postgres:18.6-trixie@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6 AS server
LABEL name="pg-gvm" version="18.6.0"

ARG EXPECTED_SERVER_PACKAGE_SET_SHA256=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -eu; \
    export LC_ALL=C; \
    test "$(dpkg --print-architecture)" = amd64; \
    test "$(dpkg-query -W -f="\${Version}" postgresql-18)" = '18.6-1.pgdg13+2'; \
    test "$(/usr/lib/postgresql/18/bin/pg_config --pkglibdir)" = /usr/lib/postgresql/18/lib; \
    test "$(/usr/lib/postgresql/18/bin/pg_config --sharedir)" = /usr/share/postgresql/18; \
    dpkg-query -W -f="\${binary:Package}\t\${Version}\n" | sort > /tmp/pg-gvm-before; \
    apt-get update; \
    apt-get install -y --no-install-recommends --no-upgrade --no-remove \
        postgresql-18-pg-gvm=22.6.18-1.pgdg13+2; \
    install -d /usr/local/share/pg-gvm; \
    dpkg-query -W -f="\${binary:Package}\t\${Version}\n" | sort > /usr/local/share/pg-gvm/packages.tsv; \
    comm -23 /tmp/pg-gvm-before /usr/local/share/pg-gvm/packages.tsv > /tmp/pg-gvm-changed; \
    test ! -s /tmp/pg-gvm-changed; \
    test "$(dpkg-query -W -f="\${Version}" postgresql-18)" = '18.6-1.pgdg13+2'; \
    test -f /usr/share/postgresql/18/extension/pg-gvm.control; \
    ldd /usr/lib/postgresql/18/lib/libpg-gvm.so > /tmp/pg-gvm-ldd; \
    if grep -F 'not found' /tmp/pg-gvm-ldd; then exit 1; fi; \
    if [ -n "$EXPECTED_SERVER_PACKAGE_SET_SHA256" ]; then \
        printf '%s\n' "$EXPECTED_SERVER_PACKAGE_SET_SHA256" | grep -Eq '^[0-9a-f]{64}$'; \
        printf '%s  %s\n' "$EXPECTED_SERVER_PACKAGE_SET_SHA256" /usr/local/share/pg-gvm/packages.tsv | sha256sum --check --status; \
    fi; \
    rm -f /tmp/pg-gvm-before /tmp/pg-gvm-changed /tmp/pg-gvm-ldd; \
    rm -rf /var/lib/apt/lists/*
# The server retains the official PostgreSQL ENTRYPOINT, CMD and PGDATA.
# Only the disposable qualification target installs pgTAP or changes startup.
FROM server AS qualification
LABEL name="pg-gvm-qualification" version="18.6.0"
ARG EXPECTED_PACKAGE_SET_SHA256=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -eu; \
    export LC_ALL=C; \
    apt-get update; \
    apt-get install -y --no-install-recommends --no-upgrade --no-remove \
        postgresql-18-pgtap=1.3.4-2.pgdg13+1 \
        libtap-parser-sourcehandler-pgtap-perl=3.37-1; \
    install -d /qualification; \
    dpkg-query -W -f="\${binary:Package}\t\${Version}\n" | sort > /qualification/packages.tsv; \
    comm -23 /usr/local/share/pg-gvm/packages.tsv /qualification/packages.tsv > /tmp/pg-gvm-changed; \
    test ! -s /tmp/pg-gvm-changed; \
    test -f /usr/share/postgresql/18/extension/pgtap.control; \
    if [ -n "$EXPECTED_PACKAGE_SET_SHA256" ]; then \
        printf '%s\n' "$EXPECTED_PACKAGE_SET_SHA256" | grep -Eq '^[0-9a-f]{64}$'; \
        printf '%s  %s\n' "$EXPECTED_PACKAGE_SET_SHA256" /qualification/packages.tsv | sha256sum --check --status; \
    fi; \
    rm -f /tmp/pg-gvm-changed; \
    rm -rf /var/lib/apt/lists/*

COPY pg-gvm-preflight.sql pg-gvm-runtime-gate.sql /qualification/
COPY pg-gvm/bootstrap.sql pg-gvm/setup.sql pg-gvm/smoke.sql pg-gvm/run.sh /qualification/
USER 999:999
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin", "LC_ALL=C", "HOME=/work", "TMPDIR=/work", "/usr/bin/timeout", "--kill-after=15s", "180s", "/bin/bash", "/qualification/run.sh"]
