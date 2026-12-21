# Tâches — DAST-03/06

## 1. Préparation

- [ ] Réconcilier les tâches existantes H13/H04/AISEC/W15 applicables sans rejouer les acquis.
- [ ] Réutiliser LiteLLM, Langfuse et les profils existants; alias de modèles explicites, budgets et traces expurgées. PentAGI uniquement à la demande après réception H10/H04; aucun nouveau service permanent ni exposition publique.
- [ ] Valider les contrats hors ligne et les tests négatifs.

- [x] Coder l'alias opt-in pentest vers gpt-5.6, le contrat de deux clés distinctes et les tests hors ligne.
- [ ] Confirmer l'alias réel, les droits exclusifs, la tarification effective, la limite de budget, l'absence de fallback et l'expurgation des traces côté Workstation et TrueNAS. Provisionner les clés via Vaultwarden uniquement après revue.

- [x] Autoriser uniquement le JSON DAST minimal du collecteur Strix, via import privé TLS TrueNAS avec engagement existant, jeton dédié, SHA-256 approuvé et tests négatifs.
- [ ] Confirmer l'idempotence et la classification dynamique/non vérifiée dans DefectDojo; aucune clôture automatique.

## 2. Réception

- [ ] Vérifier les prérequis inter-dépôts et obtenir l'autorisation opérateur avant toute exécution connectée.
- [ ] Produire les preuves datées et vérifier le rollback.

État runtime : NOT_RUN.
