# Recettes — reprise quand SSH et TrueNAS reviennent

## Avant toute recette

```sh
ssh -O check truenas                                  # sinon le propriétaire lance `ssht`
ssh -o BatchMode=yes truenas 'git -C /mnt/cpool/compose/nabla-compose log --oneline -1'
```

Le SHA affiché doit contenir le changement à recevoir (le cron horaire suit
`master`). Les commandes « TrueNAS » se lancent depuis
`/mnt/cpool/compose/nabla-compose`. Règles d'accès : skill `truenas-ops`.

## Captures privées communes

Deux recettes lisent une capture. Depuis la workstation, dans un répertoire privé :

```sh
umask 077; proof=$(mktemp -d -p ~/w/nabla-ops/tmp)
ssh -o BatchMode=yes truenas "midclt call app.query '[]' '{\"select\":[\"id\",\"state\"]}'" >"$proof/apps.json"
ssh -o BatchMode=yes truenas 'sudo -n midclt call cronjob.query' >"$proof/crons.json"
export APPS_SNAPSHOT=$proof/apps.json CRON_SNAPSHOT=$proof/crons.json
```

Ne pas publier `crons.json`. Supprimer le répertoire après le reçu.

## Ordre de reprise

| Ordre | Recette | Effet | Tâche OpenSpec |
| --- | --- | --- | --- |
| 1 | [H05, exporteur `opensearch-security`](h05-opensearch-security-exporter.md) | redéploie 2 Apps | `receive-observability-h05-h14` 1.1 |
| 2 | [H05, fraîcheur de l'audit](h05-audit-freshness.md) | lecture seule | `receive-observability-h05-h14` 1.1 |
| 3 | [H17, sonde du catalogue](h17-catalog-probe.md) | lecture seule | `receive-catalog-v2-h17` 1.1 et 1.2 |
| 4 | [H10, profils](h10-profile-preview.md) | lecture seule (`APPS_SNAPSHOT`) | `receive-operational-profiles-h10` 1.1 |
| 5 | [H04, inventaire DECEPTION](h04-deception-inventory.md) | lecture seule (`CRON_SNAPSHOT`) | `complete-deception-profile` 1.1 |
| Sans SSH | [H13, CLI de scans](h13-scan-contract.md), [H16, parcours SSO](h16-eso-keycloak.md), [LiteLLM `codex`](litellm-codex-chatgpt.md), [H12, pilote Docling sur Talos](h12-docling-talos.md) (étapes 1 et 2), [H12, DSOMM sur Talos](h12-dsomm-talos.md) (étapes 1 à 3) | voir la fiche | — |
| Reporté le 28/12 | [AdGuard, DNS chiffré](../../apps/adguardhome/README.md), puis bascule de Pi-hole ; [Tailscale](../../apps/tailscale/README.md) | sur demande du propriétaire | `review-platform-resources-h08` 2.1 à 2.4 |

Après chaque recette : compléter son « Reçu » (date UTC, SHA, résultat), dater
la ligne de la roadmap et cocher la tâche OpenSpec seulement si elle est
entièrement prouvée.
