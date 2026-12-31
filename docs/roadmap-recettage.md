# Index des recettes Workstation

Cet index ne vaut ni autorisation d'appliquer ni preuve de réception.

| Item | Fiche | État | Responsable / déclencheur |
| --- | --- | --- | --- |
| H05 / 2 — instantané d'audit | [Fraîcheur et preuves absentes](recettes/h05-audit-freshness.md) | NOT_RUN runtime ; tests hors ligne | Propriétaire / agent Workstation, après fusion revue et déploiement autorisé |
| H05 / 2 — I/O cpool | [Fusions ClickHouse](recettes/h05-clickhouse-merges.md) | CODED/TESTED ; redémarrage NOT_RUN | Workstation, après fusion revue |
| H13 / 3 — CLI commune | [Contrat de scan](recettes/h13-scan-contract.md) | 25 tests + 147 sous-tests PASS ; runtime NOT_RUN | Propriétaire / Workstation, accès privé autorisé et SHA connus |
| H10 / 4 — profils | [Preview et budgets](recettes/h10-profile-preview.md) | 56 tests + 58 sous-tests PASS ; runtime NOT_RUN | Propriétaire / Workstation, capture privée autorisée |
| H16 / 5 — ESO/Keycloak | [Reliquats](recettes/h16-eso-keycloak.md) | 30 tests PASS ; ghcr-pull reçu le 21/12 soir ; parcours SSO NOT_RUN | Propriétaire / Workstation, accès autorisé |
| H04 / 6 — DECEPTION | [Inventaire préalable](recettes/h04-deception-inventory.md) | 23 tests / 45 sous-tests PASS, 5 NOT_RUN (root) ; runtime NOT_RUN, BLOCKED | Propriétaire / Workstation, inventaire autorisé |
| H19 / 7 — HAOS | [Recette finale](recettes/h19-haos-final.md) — source : `docs/recettes/h19-haos-final.md` | CODED/TESTED hors ligne ; réception NOT_RUN | Propriétaire / Workstation, après fusion revue et accès VM autorisé |
| H18 / 8 — inventaire | [Identités HAOS](recettes/h18-haos-inventory.md) | CODED/TESTED hors ligne ; réception NOT_RUN | Propriétaire / Workstation, après H19 et accès privé autorisé |
| H20 — providers OpenTofu | [Plans après montée des providers](recettes/h20-tofu-providers.md) | `tofu validate` PASS sur 8 racines ; plans réels NOT_RUN | Propriétaire / Workstation, après fusion revue et avant tout apply |
