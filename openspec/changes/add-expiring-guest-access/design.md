# Conception — Accès invités nominatifs et à échéance

## Décisions

1. **Aucune identité dans Git.** Le dépôt est public. Le registre porte `guest-lawyer-01`, jamais un nom ni une adresse. Les adresses viennent de `TF_VAR_guest_access_identities` et d'un fichier privé `0600`, hors dépôt. L'état OpenTofu les contient : il reste dans le bucket Garage privé.
2. **Fin d'accès à deux verrous.** Une politique Access n'a pas de date de fin native. Un invité échu en sort au `plan`/`apply` suivant. D'ici là, chaque session de 8 h au plus exige l'approbation du propriétaire : sans approbation, pas d'accès. Durée maximale 90 jours, prolongée par une nouvelle revue.
3. **Une porte par application.** Le contrôle refuse un invité sur une application dont `ready` vaut `false`.
4. **Budget.** Équipe 20 USD / 30 j, 5 USD / 30 j par personne, modèle `gpt-4.1` seul. Montants confirmés par le propriétaire le 23/12.
5. **Pas de suppression.** À l'échéance, le compte OpenWebUI passe `pending` et quitte le groupe ; ses conversations restent jusqu'à décision du propriétaire.

## État des applications

| Application | Porte | Raison |
| --- | --- | --- |
| OpenWebUI | Fermée | Scripts prêts, jamais exécutés sur l'instance réelle. Envoi des pièces à GPT-4.1 autorisé le 23/12 ; recette avec un compte de test requise. |
| OpenRAG | Fermée | Sans OAuth, il ne sépare pas les utilisateurs : un invité verrait tout le corpus. |
| OpenHands | Fermée | Il exécute du code avec des accès GitHub, sur une instance commune, en LAN seul. Instance dédiée sans secret requise. |
| Documents Bababou | Fermée | La passerelle qui vérifie le JWT et les droits par pièce n'existe pas. |

## Décision du 23/12 : envoi à GPT-4.1

Le plan BB-07 interdisait l'envoi d'une pièce à un modèle externe. Le propriétaire l'autorise pour GPT-4.1 et pour les accès invités. L'accord ne choisit pas les pièces (tâche 2.3) et n'ouvre aucune application : chaque porte garde sa recette. Il ne vaut pour aucun autre modèle externe. Alternative locale conservée : `legal-local`.

## Limites connues

- OpenWebUI appelle LiteLLM avec sa clé commune. Le plafond **par personne** s'applique (en-tête d'identité transmis), mais le plafond **d'équipe** ne couvre OpenWebUI qu'après la tâche 3.2.
- Les services gardent leur propre connexion après Access : l'invité a aussi un mot de passe OpenWebUI.
- Une pièce déjà téléchargée ne peut pas être reprise.
- Le contrôle quotidien signale un accès échu, il ne ferme rien : le retrait des comptes dépend d'un lancement manuel jusqu'à la tâche 4.5. D'ici là, chaque session exige l'approbation du propriétaire.

## Retour arrière

Retirer l'entrée du registre, puis relancer les trois outils. Ne pas repasser une porte à `false` après un `apply` : `prevent_destroy` bloque la suppression de la politique ; une politique sans invité ne laisse entrer personne.
