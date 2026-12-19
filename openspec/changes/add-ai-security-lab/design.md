# Conception — AI Security Lab V3

## Contexte

Contexte commun : AI Security Lab V3, sous H04 et les roadmaps existantes ; aucune activation connectée avant les preuves d'isolation, aucun affaiblissement d'un service public, données synthétiques uniquement, autorisation opérateur et rollback. Le runbook de référence est dans nabla-compose : docs/runbooks/ai-security-lab.md.

## Objectifs et non-objectifs

Comparer les protections, conserver les services existants et produire des preuves déterministes. Pas de nouveau chatbot, d'exposition WAN, de secrets réels, de contournement d'identité ou d'action sur un tiers.

## Décisions

Compose porte l'orchestration et l'isolation H04 ; FastAPI porte les canaris et le contrôle de sortie. Le chemin direct LAN est autorisé et scoped, jamais une suppression d'ACL. Les profils de comparaison ne sont disponibles que pour un lot synthétique explicitement activé après réception H10/H04. Aucun changement de configuration globale des services.

## Risques et mesures

- Données réelles ou accès hors périmètre : refus par défaut, arrêt du lot, pas de réutilisation de sessions ou d'identités de production.
- Comparaison ambiguë : n'altérer qu'une variable à la fois et conserver les résultats négatifs/incomplets.
- Traces : pas de prompts, réponses brutes ou marqueurs dans Git, logs, Langfuse, rapports publics ou DefectDojo.

## Déploiement et retour arrière

D'abord validation hors ligne. Les étapes connectées nécessitent une recette distincte et l'accord de l'opérateur ; désactiver la session/clé synthétique, révoquer les canaris, supprimer les données volatiles du lot et confirmer les contrôles publics inchangés. Aucun déploiement automatique.
