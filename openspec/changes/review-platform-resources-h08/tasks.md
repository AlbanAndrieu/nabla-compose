# Tâches — Convergence des ressources et Apps

## 1. Résidus H08 (non urgent)

- [ ] 1.1 Attendre décision de priorité ; inventorier écarts Joplin, Nexus Docker N4, version/restore et Scanopy digests, sans refaire dépôts déjà reçus.
- [ ] 1.2 Revoir n8n DB/HTTPS/volume, OpenSearch épinglage et anciennes références pfSense ; mesurer avant/après ressources ; conserver services existants et rollback.

## 2. DNS chiffré et accès distant (reportés, décision du propriétaire du 28/12)

Code fusionné par #905. Ne pas relancer avant une demande du propriétaire.

- [ ] 2.1 [OWNER] Reprendre AdGuard Home sur TrueNAS et recevoir le DNS chiffré : étapes 1 à 3 de la [recette](../../../apps/adguardhome/README.md).
- [ ] 2.2 [OWNER] Après le reçu de 2.1 seulement, basculer Pi-hole vers AdGuard : `FTLCONF_dns_upstreams: "172.17.0.24#553"` dans `apps/pihole/compose.yml`, seul amont. Jusque-là, Pi-hole interroge Internet en clair ; aucune bascule partielle.
- [ ] 2.3 [OWNER] Après la fusion de 2.2, redéployer Pi-hole et refaire la recette : noms publics et `*.int.albandrieu.com` résolus, seul le port 443 sort, retour arrière essayé.
- [ ] 2.4 [OWNER] Démarrer Tailscale, sans urgence et indépendamment de 2.1 : [recette](../../../apps/tailscale/README.md), règles d'accès avant l'App.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
