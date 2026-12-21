# Passe H05 du 21 décembre 2026

## Pourquoi

Premier item ouvert du portefeuille, rang 2 / H05 P0, OpenSpec 1.1 : ne pas
présenter l'absence de preuve comme une bonne santé actuelle.

## Preuves et consolidation

- Avant correctif : 12 échecs / 12 succès sur les nouveaux cas et l'existant.
- Après correctif : 26 tests ciblés PASS (0,11 s), sans réseau ni donnée réelle.
- Préflight Git natif PASS ; validateur portefeuille PASS (21 items).
- OpenSpec NOT_RUN : CLI absent, aucune installation hors dépendances verrouillées.
- `mise run agent-preflight` bloqué avant exécution par les téléchargements
  refusés du proxy (outils Kubernetes/Helm/AWS/op et dépendances betterleaks) ;
  préflight Git exécuté par son script natif, sans contourner le proxy.
- Portefeuille H05 consolidé ; constats OpenSearch/H18 hérités de #711 conservés,
  non présentés comme observations de cette passe.
- Pas de duplication de règles ClickHouse : le référent cite #692/#691, mais
  GitHub montre #692 fusionnée (H18 Freebox), #691 fermée (H18 Freebox), sans
  fichier de règle ClickHouse. Aucune panne actuelle inférée de cet historique.
- Recommandation P0 : recevoir d'abord le correctif d'audit et la parité H05 ;
  garder les tâches OpenSpec ouvertes jusqu'aux preuves runtime complètes.
- Refactoring/performance distinct non engagé : priorité au défaut de justesse,
  aucune mesure de gain annoncée. Reprise éventuelle par coder si profilage utile.

## Dépendances

| Item | Classe | Blocage | Fiche de recette ou question |
| --- | --- | --- | --- |
| 2 | RUNTIME | Réception du SHA déployé NOT_RUN : devbox hors ligne ; agent Workstation après revue/fusion | docs/recettes/h05-audit-observations.md |

## Publication et reprise

La convergence native via `uv run bash scripts/agent-quality-gate.sh --fix`
échoue à installer les dépendances Go des hooks : redirection vers
`storage.googleapis.com` refusée (403). Aucun scanner désactivé ni contournement.
L3 reste NOT_RUN ; ne pas pousser la branche de PR sans porte complète.
H13 proposé par le moteur n'est pas entamé : arrêt sur la porte de publication,
priorité à la réception et à la publication correcte de H05. Responsable : coder
prochaine passe après disponibilité de la chaîne autorisée, ou mainteneur sur
Workstation avec la même porte. OpenSpec CLI absent : validation NOT_RUN.
