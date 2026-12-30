# Tâches — Infrastructure CyberBench (CB-02/06/09)

## 1. P0 — LiteLLM et ressources

- [x] 1.1 [hors-ligne] Préparer un profil de configuration non activé avec aliases 8B, clé scoped et quotas, tests de refus et absence de fallback ; réutiliser le gateway Workstation et les règles de budget.
  - **31/12 — CODED/TESTED :** profil `config/litellm/cyberbench-profile.example.json` non chargé par LiteLLM, validation `scripts/cyberbench/profile.py`, 14 tests hermétiques dans `tests/test_cyberbench_profile.py` ; aliases 8B, clé test distincte, concurrence 1, quotas et refus des replis. Aucun secret créé, aucune route active modifiée. Capacité, licences/révisions et efficacité des limites runtime : NOT_RUN, recette CB-03/1.3.
- [x] 1.2 [hors-ligne] Préparer les contrôles d'expurgation Langfuse/Prometheus, reçu de capacité et métriques nullables compatibles FastAPI, jeux de test sans réseau.
  - **31/12 — CODED/TESTED :** `scripts/cyberbench/evidence.py` et 12 tests dans `tests/test_cyberbench_evidence.py` : mesures nullables, projection fermée sans texte libre, contrôle de captures Langfuse/Prometheus et refus des canaris/champs de contenu. Fragment interne uniquement, pas un nouveau schéma `cyberbench/v1`. Réception capacité et exports réels NOT_RUN ; aucun client réseau ni qualification inférée.
- [ ] 1.3 Recetter avec CB-03 la capacité et la route Workstation, autoriser la seule clé de test et vérifier rollback ; cloud uniquement décision OWNER. NOT_RUN.

## 2. P1 — sources de sécurité

- [x] 2.1 [hors-ligne] Définir projection de fixtures normalisées H13/H05/H17/H16 vers FastAPI avec références V2, statut/fraîcheur, allowlist, tests négatifs ; ne pas recréer les règles ni collecteurs existants.
  - **31/12 — CODED/TESTED :** `scripts/cyberbench/sources.py`, fixtures synthétiques des quatre lots et 11 tests `tests/test_cyberbench_sources.py` : allowlist privée OWNER/SERVICE, références V2 bornées, état source préservé, fraîcheur séparée, dédoublonnage par ID/fenêtre, refus des conflits et retrait du texte hostile. Aucun collecteur ni règle recréé ; branchement FastAPI et flux réels NOT_RUN.
- [ ] 2.2 Vérifier réception réelle des flux existants Wazuh/Suricata/Keycloak/auditd et rapprochement DefectDojo/V2, Mimir/Alertmanager/Apprise sans envoi additionnel. NOT_RUN.

## 3. P3 — étude XDR / Deception

- [ ] 3.1 Après CB-05/06/07, qualifier les écarts de couverture ATT&CK et ressources, comparer réutilisation des briques avant MISP/OpenCTI ou nouvel indexer ; H04 BLOCKED tant que l'isolation n'est pas reçue.
- [ ] 3.2 Valider OpenSpec strict, gates natives et preuves au SHA ; aucun archivage sans réception.
