# Tâches — Infrastructure CyberBench (CB-02/06/09)

## 1. P0 — LiteLLM et ressources

- [x] 1.1 [hors-ligne] Préparer un profil de configuration non activé avec aliases 8B, clé scoped et quotas, tests de refus et absence de fallback ; réutiliser le gateway Workstation et les règles de budget.
  - Preuve hors ligne 31/12 : `config/litellm/cyberbench-policy.example.json`, validation sans réseau `python3 scripts/testing/cyberbench-profile.py config/litellm/cyberbench-policy.example.json`, refus testés dans `tests/test_cyberbench_profile.py`. Profil non chargé par LiteLLM ; capacité/licence/révision/clé réelle NOT_RUN (1.3).
- [x] 1.2 [hors-ligne] Préparer les contrôles d'expurgation Langfuse/Prometheus, reçu de capacité et métriques nullables compatibles FastAPI, jeux de test sans réseau.
  - Preuve hors ligne 31/12 : `scripts/testing/cyberbench-evidence.py`, `tests/test_cyberbench_evidence.py` et fixture `tests/fixtures/cyberbench/evidence-not-run.json` ; contrôle de marqueurs sans reprise du contenu, reçu minimal source/SHA/UTC/statut, champs Measurements de FastAPI conservés à null. Aucun export réel inspecté, aucune réception de capacité (1.3).
- [ ] 1.3 Recetter avec CB-03 la capacité et la route Workstation, autoriser la seule clé de test et vérifier rollback ; cloud uniquement décision OWNER. NOT_RUN.

## 2. P1 — sources de sécurité

- [x] 2.1 [hors-ligne] Définir projection de fixtures normalisées H13/H05/H17/H16 vers FastAPI avec références V2, statut/fraîcheur, allowlist, tests négatifs ; ne pas recréer les règles ni collecteurs existants.
  - Preuve hors ligne 31/12 : `scripts/testing/cyberbench-sources.py`, `tests/test_cyberbench_sources.py` et fixture `tests/fixtures/cyberbench/sources-not-run.json` ; allowlist V2 fournie explicitement, révision exacte, statut/fraîcheur, dédoublonnage UTC et preuves opaques. Projection locale OWNER/SERVICE, aucun collecteur ni envoi ; intégration FastAPI/réception réelle (2.2) NOT_RUN.
- [ ] 2.2 Vérifier réception réelle des flux existants Wazuh/Suricata/Keycloak/auditd et rapprochement DefectDojo/V2, Mimir/Alertmanager/Apprise sans envoi additionnel. NOT_RUN.

## 3. P3 — étude XDR / Deception

- [ ] 3.1 Après CB-05/06/07, qualifier les écarts de couverture ATT&CK et ressources, comparer réutilisation des briques avant MISP/OpenCTI ou nouvel indexer ; H04 BLOCKED tant que l'isolation n'est pas reçue.
- [ ] 3.2 Valider OpenSpec strict, gates natives et preuves au SHA ; aucun archivage sans réception.
