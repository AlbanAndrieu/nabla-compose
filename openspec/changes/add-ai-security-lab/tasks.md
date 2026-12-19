# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Rédiger le contrat, le runbook et la matrice initiale.
- [ ] 1.2 Recevoir les dépendances `complete-deception-profile` et `complete-deception-components` avant toute recette connectée ; le runner de confiance reste séparé du guest isolé. H16/Keycloak et H05/H17 : preuves scoped/fraîcheur requises, pas de réouverture des autres gates.
- [ ] 1.3 Réutiliser la procédure de provisionnement de clés/alias de test existante (AISEC-01/02/03) ; scope et quotas distincts, zéro clé support réelle, pas de master key, refus de fallback non autorisé. Recette ACL indépendante du chemin.
- [ ] 1.4 Recetter l'expurgation des traces LiteLLM/Langfuse et la provenance des tags ; vérifier disponibilité/version/budget des dépendances sans relancer Langfuse/ClickHouse automatiquement. Mesures indisponibles NOT_RUN, jamais zéro.
- [ ] 1.5 Exécuter le runbook avec validation opérateur, publier les seuls agrégats puis vérifier le rollback.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
