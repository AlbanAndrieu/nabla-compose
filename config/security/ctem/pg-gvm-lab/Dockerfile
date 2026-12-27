# Disposable qualification image, never a production TrueNAS App.
# Matches apps/postgresbackup/compose.yml; check the actual server before reuse.
FROM postgres:18.6-trixie@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6

# Optional reproducibility pin for a repeat build after review of the first
# package inventory. The empty initial value is a qualification, not a release.
ARG EXPECTED_PACKAGE_SET_SHA256=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -eu; \
    export LC_ALL=C; \
    test "$(dpkg --print-architecture)" = amd64; \
    test "$(dpkg-query -W -f='${Version}' postgresql-18)" = '18.6-1.pgdg13+2'; \
    test "$(/usr/lib/postgresql/18/bin/pg_config --pkglibdir)" = /usr/lib/postgresql/18/lib; \
    test "$(/usr/lib/postgresql/18/bin/pg_config --sharedir)" = /usr/share/postgresql/18; \
    dpkg-query -W -f='${binary:Package}\t${Version}\n' | sort > /tmp/pg-gvm-before; \
    apt-get update; \
    apt-get install -y --no-install-recommends --no-upgrade --no-remove \
        postgresql-18-pg-gvm=22.6.18-1.pgdg13+2 \
        postgresql-18-pgtap=1.3.4-2.pgdg13+1 \
        libtap-parser-sourcehandler-pgtap-perl=3.37-1; \
    install -d /qualification; \
    dpkg-query -W -f='${binary:Package}\t${Version}\n' | sort > /qualification/packages.tsv; \
    comm -23 /tmp/pg-gvm-before /qualification/packages.tsv > /tmp/pg-gvm-changed; \
    test ! -s /tmp/pg-gvm-changed; \
    test "$(dpkg-query -W -f='${Version}' postgresql-18)" = '18.6-1.pgdg13+2'; \
    test -f /usr/share/postgresql/18/extension/pg-gvm.control; \
    test -f /usr/share/postgresql/18/extension/pgtap.control; \
    ldd /usr/lib/postgresql/18/lib/libpg-gvm.so > /tmp/pg-gvm-ldd; \
    if grep -F 'not found' /tmp/pg-gvm-ldd; then exit 1; fi; \
    if [ -n "$EXPECTED_PACKAGE_SET_SHA256" ]; then \
        printf '%s\n' "$EXPECTED_PACKAGE_SET_SHA256" | grep -Eq '^[0-9a-f]{64}$'; \
        printf '%s  %s\n' "$EXPECTED_PACKAGE_SET_SHA256" /qualification/packages.tsv | sha256sum --check --status; \
    fi; \
    rm -f /tmp/pg-gvm-before /tmp/pg-gvm-changed /tmp/pg-gvm-ldd; \
    rm -rf /var/lib/apt/lists/*

COPY pg-gvm-preflight.sql pg-gvm-runtime-gate.sql /qualification/
COPY pg-gvm-lab/setup.sql pg-gvm-lab/smoke.sql pg-gvm-lab/run.sh /qualification/
USER 999:999
# Ignore inherited PostgreSQL connection settings, in particular PGHOSTADDR,
# PGSERVICE and PGPASSWORD. This is a local-socket-only test, not a DB server.
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/lib/postgresql/18/bin:/usr/bin:/bin", "LC_ALL=C", "HOME=/work", "TMPDIR=/work", "/usr/bin/timeout", "--kill-after=15s", "180s", "/bin/bash", "/qualification/run.sh"]
