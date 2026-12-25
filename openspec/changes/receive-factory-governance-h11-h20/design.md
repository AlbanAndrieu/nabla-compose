# Conception — Software Factory et gouvernance GitHub

## Contexte et décision

Pilote OpenHands Talos reçu au niveau service ; jobs non basculés, stockage/egress, gouvernance et parité du moteur restent ouverts.

Compose possède Helm/PVC/réseau/VM, OpenClaw le moteur et l'admission ; Workstation capacité. Un seul writer/scheduler, pas de réactivation de devbox legacy.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.

## Déclinaison PT-01/R2 — contrat consommateur

H11/H20/PT-01 reçoit OpenHands comme exécutant : alias LiteLLM explicites et budget borné, infrastructure privée, une seule planification et publication gardée. Conserver `apps/litellm/config.yaml`, `config/litellm/app-keys.json`, `scripts/talos/start-openhands-task.sh` et manifests OpenHands Talos ; vérifier en mode source `gpt-4.1-code` → `openai/gpt-4.1`, `gpt-6-astra` → Astra, les fallbacks et scopes existants. Le worker reçoit la route explicitement, un profil Canvas actif implicite ne suffit pas. Ne jamais élargir une clé ou modifier globalement le profil ; pas de fallback DOC vers Astra, pas de Claude, aucune route cloud non autorisée. Réutiliser `compose_roadmap.py` et gates natives ; garder les wrappers `agent-pass-gate.sh` et `agent-pass-triage.py` jusqu'aux preuves. Le déploiement de la planification appartient à H11, la décision à OpenClaw ; inventaire/check sans apply, un seul writer/cron, rollback sans coexistence. Préserver isolation, egress, réseaux, PVC et secrets.

Le [contrat canonique](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/openspec/changes/complete-factory-pass-triage/design.md) définit les files maintenance/livraison, les routes et reçus. Parité sur fixtures avant intégration du protocole ; les tâches dépendantes restent en attente jusqu'au contrat commun revu. Sans accès, aucun SSH, aucune demande à l'opérateur et aucune fermeture de recette. Ne retirer les chemins natifs qu'après preuve PT-01.
