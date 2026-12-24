# Accès invités à échéance

Spec : [add-expiring-guest-access](../../openspec/changes/add-expiring-guest-access/tasks.md). État : CODED/TESTED hors ligne, aucun invité, toutes les applications fermées.

## Ajouter une personne

Prérequis : l'application visée a `ready: true` et les décisions 2.1 à 2.3 sont prises.

1. Ajouter une entrée dans `terraform/cloudflare/guest-access.json`, sans nom ni adresse :

   ```json
   {
     "id": "guest-lawyer-01",
     "role": "lawyer",
     "startsOn": "2027-01-04",
     "expiresOn": "2027-03-31",
     "apps": ["openwebui"],
     "documents": []
   }
   ```

2. Contrôler puis faire relire la PR : `python3 scripts/access/guest_access.py --check`.
3. Après fusion, sur la Workstation, charger `TF_VAR_guest_access_identities` et `TF_VAR_guest_access_approvers` depuis Vaultwarden, sans les afficher, puis lancer `plan` et `apply` par `scripts/infra/terragrunt-safe.sh`.
4. Sur TrueNAS : `sudo python3 scripts/access/reconcile-guest-litellm.py`, relire, puis `--apply`.
5. Avec les accès administrateur OpenWebUI : `python3 scripts/access/reconcile-guest-openwebui.py --check --identities FICHIER`, puis `--apply`. Définir ensuite le premier mot de passe dans l'administration OpenWebUI.

`FICHIER` est un JSON privé `0600`, hors dépôt : `{"guest-lawyer-01": "adresse"}`.

## Retirer une personne

Le cron horaire TrueNAS signale chaque jour à 08:00 un accès échu encore déclaré (`Accès invités échus à retirer`) ; il ne ferme rien lui-même.

À l'échéance ou avant, retirer l'entrée, puis relancer les étapes 3 et 5. Pour une urgence, révoquer d'abord la session dans Cloudflare Zero Trust. Tant que l'étape 3 n'a pas été relancée, ne plus approuver ses sessions.

## Recette avant `ready: true`

- compte de test inconnu : refus ; sans approbation : refus ; avec MFA et approbation : accès ;
- l'invité ne voit que `gpt-4.1`, aucune conversation ni base de connaissances d'un autre compte ;
- plafond personnel atteint : appel refusé ;
- lendemain de l'échéance et retrait anticipé : refus sur Access et sur OpenWebUI ;
- journaux sans adresse, jeton ni contenu de pièce.
