# Dockhand — inventory only

TrueNAS Custom App `dockhand`, LAN-only UI, disabled until operator acceptance.
The existing Docker Socket Proxy is reused without altering its permissions.
The app-local HAProxy filter uses the same pinned proxy image but has no socket
or persistent data; it has no published port and connects only to its private observer network
and the shared proxy network.
Dockhand cannot join the shared `docker-proxy` or `intranet` networks directly.

## Security contract

- Configure a **Direct** environment in Dockhand (Settings > Environments),
  hostname `dockhand-api`, port `2375`, no TLS on this app-private hop. Remove
  the obsolete local socket environment and review any existing remote/Hawser
  environments and automation before enabling the UI. Do not rely on
  `DOCKER_HOST` to change the application's persisted environment.
- The filter allows only GET/HEAD to `_ping`, `version`, `info`,
  `containers/json`, `images/json`, `networks` (also versioned paths). No
  container inspect, logs, stats, events, archives, export or mutation. Some
  Dockhand pages, statistics, updates and stack actions will be unavailable:
  do not broaden the ACL to make the application fully functional.
- API lists can contain sensitive labels and metadata; keep authentication
  mandatory, UI LAN-only, never publish through Traefik/AutoXpose/Cloudflare.
  The filter is not a DLP or a host isolation boundary. The canonical proxy
  remains a privileged component and its other consumers retain their own
  existing permissions. `:ro` on a Unix socket does not enforce HTTP read-only.
- The filter has no published port, no raw Docker mount, no added capabilities,
  read-only filesystem, bounded resources. Both services have restart disabled.
  The Compose manifest and catalog remain stopped/disabled until reviewed.
- References: [Dockhand source](https://github.com/Finsys/dockhand/blob/main/docker-entrypoint-node.sh),
  [Docker Socket Proxy](https://github.com/Tecnativa/docker-socket-proxy/tree/v0.3.0).

## Connected acceptance (NOT_RUN)

1. Verify the installed App kind, image and retained data, snapshot `/mnt/cpool/dockhand`,
   and review the current environments without printing credentials. Validate
   `docker compose -f apps/dockhand/compose.yml config --quiet --no-interpolate --no-env-resolution`
   and the HAProxy configuration with the pinned image **in an isolated fixture**
   (`haproxy -c -f /etc/dockhand-api.cfg`). With an equivalent HAProxy binary
   available in PATH, `python -m unittest discover -s tests -p test_dockhand_readonly_contract.py`
   runs the loopback dummy HTTP backend test. Use an isolated namespace with
   loopback only; the real daemon is not a negative-test target.
2. If the legacy catalog App remains, follow the historical data-preserving
   migration below. Otherwise use the versioned custom-app reconciliation and
   redeploy path, with runtime approval and profile guard, in a maintenance window.
   No Docker socket may remain in the deployed Dockhand container.
3. Check actual mounts, network peers, published ports and restart policies;
   from Dockhand, accept only the facade, not the broad shared proxy or host
   Docker API. Exercise inventory/list views and verify auth on the LAN. Do not
   send write requests to the real daemon to test the ACL. Verify the complete
   allow/deny fixture (including unknown paths, methods, encoded paths and
   body/upgrade requests) against the exact filter binary/configuration.
4. Check that the existing proxy clients still work and resource use is bounded.
   Leave stopped if any check fails. Rollback by stopping Dockhand and keeping
   the retained data; **never restore the direct Docker mount** as a workaround.

## Historical migration from the TrueNAS catalog App (decided 2026-11-06)

Until this migration, Dockhand ran as the TrueNAS **catalog** App `dockhand` on
port `30328`, while monitoring probed the Custom App port `3050`. The Custom App
keeps the same App name, so the catalog App must be removed (keeping its
volumes) before the Custom App is created. Run from the TrueNAS shell, in the
canonical checkout `/mnt/cpool/compose/nabla-compose`, with this branch merged.

1. **Inspect (read-only).** Record version, state and storage of the catalog
   App; do not print environment values.

   ```bash
   sudo midclt call app.query '[["name","=","dockhand"]]' \
     | jq '.[] | {name, state, version, custom_app, human_version}'
   sudo midclt call app.config dockhand | jq '.storage // .persistence // keys'
   ```

   The catalog version must not be newer than the pinned image; otherwise bump
   the pin first to avoid a database downgrade.

2. **Prepare data.** Create `/mnt/cpool/dockhand` as a TrueNAS dataset with the
   **Apps** preset if it does not exist, then snapshot the catalog App storage.

3. **Stop and copy.** Stop the catalog App, then copy its data directory into
   `/mnt/cpool/dockhand` with ownership preserved (`rsync -aHAX`).

   ```bash
   sudo midclt call -j app.stop dockhand
   ```

4. **Remove the catalog App, keep its volumes** (rollback source):

   ```bash
   sudo midclt call -j app.delete dockhand \
     '{"remove_images": false, "remove_ix_volumes": false}'
   ```

5. **Create the Custom App** from the include wrapper (do not paste a copy of
   `compose.yml`):

   ```bash
   DOCKHAND_WRAPPER="$(
     cat <<'EOF'
   include:
     - /mnt/cpool/compose/nabla-compose/apps/dockhand/compose.yml
   EOF
   )"
   sudo midclt call -j app.create "$(
     jq -cn --arg compose "${DOCKHAND_WRAPPER}" \
       '{app_name: "dockhand", custom_app: true, custom_compose_config_string: $compose}'
   )"
   ```

6. **Accept.** `ss -ltn | grep '172.17.0.24:3050'` lists the listener, the
   Gatus probe `operations/Dockhand` turns green, the login page requires
   authentication and only the restricted inventory environment is enabled.

**Rollback:** stop the Custom App and retain its data/snapshot. Do not reinstall the legacy socket-enabled App. Historical instructions are retained solely for storage preservation; use the approved versioned reconciliation path for TrueNAS changes.
