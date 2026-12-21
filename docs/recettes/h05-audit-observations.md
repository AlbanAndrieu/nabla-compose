# H05 — Audit sans faux succès

## Item

Portefeuille H05 P0, rang 2 ; OpenSpec `receive-observability-h05-h14`, tâche 1.1.
Draft #711 : les sources absentes ou partielles ne valent pas PASS, un board
périmé ne vaut ni PASS ni FAIL actuel. Les identifiants publiables restent filtrés.

## Préconditions

Responsable : agent de recette Workstation / propriétaire. Réception NOT_RUN
depuis la devbox hors ligne ; aucun accès TrueNAS, aucun apply ni redémarrage.
Après revue et fusion explicites, vérifier le SHA du checkout réellement servi
sur TrueNAS. Conserver les résultats privés ; ne pas copier les réponses brutes
ou adresses internes dans GitHub. Ne pas relancer ClickHouse/Langfuse.

## Commandes

Tests locaux depuis le checkout de la PR :

```bash
AGENT_EXECUTION_MODE=offline uv run pytest -q tests/test_collect_fastapi_audit_snapshot.py
```

Sur TrueNAS, via la Workstation autorisée, depuis le checkout déployé :

```bash
git rev-parse HEAD
sudo python3 scripts/truenas/collect-fastapi-audit-snapshot.py
```

Sans `--write` : aucune modification de l'instantané servi. Comparer ensuite
le reçu planifié existant de `/api/audit/snapshot` via le lecteur LAN autorisé,
et ses `checkout_sha`, `generated_at`, verdicts et compteurs ; ne jamais afficher
la clé. Pour le relais Cloud et le reboot, poursuivre la recette existante
[H05](../runbooks/homelab-runtime-acceptance.md), sans provoquer une panne.

## Critères d'acceptation

- SHA exact et UTC du reçu privés ; un agrégat neuf ne rend pas un board stale frais.
- Board stale/pending : UNVERIFIED ; source vide ou partielle sans panne :
  UNVERIFIED ; panne fraîche : FAIL même si son identifiant est expurgé.
- Source intégralement vérifiée : PASS ; scheduled reste attendu et les cibles
  Prometheus planned/disabled restent expected_down.
- Échec de transport : NOT_RUN, pas DOWN. Un agrégat sans échec mais sans preuves
  complètes reste INCOMPLETE. Aucun changement du schéma v1.
- Ne pas clôturer H05/1.1 avant parité Cloud/TrueNAS, fraîcheur Gatus et preuve
  après veille/reboot sur versions réellement servies.

## Reçu

NOT_RUN (21/12/2026) : devbox sans accès runtime. Tests synthétiques locaux
uniquement ; DEPLOYED et ACCEPTED non établis. Compléter ici avec date, SHA,
périmètre et verdict expurgé après exécution autorisée ; preuve brute privée.
