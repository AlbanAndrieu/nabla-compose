# Keycloak and Suricata detection — H16

**CODED, runtime NOT_RUN.** Reuse Wazuh's native JSON log collector and existing Loki
Keycloak correlation. Do not start a new SIEM, open a UDP syslog port, or enable active
response. The opt-in Compose overlay only mounts the existing Suricata logs read-only;
it is not part of the default TrueNAS deployment.

- Merge the `suricata-localfile.xml` element once into the existing manager
  `ossec.conf` (backup first, validate against the pinned Wazuh version). Do not
  add it when an existing enrolled agent already reads that exact EVE file.
  Install the custom decoder and rules in the existing manager's local ruleset;
  keep default rules, configuration and persistent volumes intact.
- Keycloak is on Talos. The existing Alloy → Loki path remains authoritative for
  bursts and success-after-failure. A trusted collector with an enrolled,
  authenticated Wazuh agent may forward the native Keycloak event lines using
  native log collection; no unauthenticated syslog, no guest agent, no new
  network route from the deception lab. Verify this collector exists and receives
  the correct logs before enabling the Keycloak Wazuh rules. There is no live
  Keycloak→Wazuh transport in this change.
- Suricata SID 9901310 produces a tentative signal for a direct NodePort SYN from
  outside the TrueNAS trusted proxy. This is not a successful login or evidence
  of compromise. A switched LAN is not necessarily observable on TrueNAS br0.
  Do not mirror arbitrary production traffic into the lab. Wazuh must decode EVE
  with native JSON and retain the original signature ID; do not alert twice.
- Validate `suricata -T` (with the additional rules), Wazuh configuration and
  `wazuh-logtest` for the fixtures. Verify both positive and benign events,
  trusted TrueNAS readiness/metrics, rejected non-allowlisted NodePort and
  correctly overwritten proxy headers, audit retention and log rotation. Record
  fingerprints, no raw IPs, names, credentials or event representations in Git.
  Use only the existing trusted alert routing; no automatic ban.
- Rollback: remove the overlay and just these localfile/rules/decoder entries;
  restore the last accepted manifests. No application or data deletion.

Reference: https://documentation.wazuh.com/current/proof-of-concept-guide/network-ids-integration.html
