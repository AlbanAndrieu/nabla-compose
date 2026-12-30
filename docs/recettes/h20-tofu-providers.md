# H20 — providers OpenTofu, montées du 28 au 30/12

## Item

Montées sans apply. Mineures : Garage 1.0.5, Radarr 2.6.0, Sonarr 3.6.0, Nexus
(`sonatyperepo`) 1.24.0. Majeures déjà sur `master` : Vercel 5.33.3 (#904),
AzureRM 5.16.0 (#901), Grafana 5.3.0 (#902), TrueNAS 3.5 (#903).
`tofu validate` prouve le schéma, pas l'absence d'écart avec l'état réel.

## Préconditions

Workstation autorisée, après fusion revue ; identifiants fournis par la méthode
habituelle de chaque racine (Vaultwarden), jamais écrits dans Git. Un apply peut
réécrire l'état dans un format que l'ancien provider ne relit pas : garder une
copie de l'état avant le premier apply de chaque racine.

## Commandes

Une racine à la fois, dans l'ordre du risque croissant : `garage`, `media`,
`grafana`, `nexus`, `sentinel`, `defender-free`, `vercel-waf`, `truenas`. Backend et
variables : suivre le `README.md` de la racine quand il existe.

```bash
cd terraform/<racine>
tofu init -lockfile=readonly
tofu plan -detailed-exitcode
```

`defender-free` n'a pas de verrou versionné : `tofu init` sans `-lockfile=readonly`.
Ne pas enregistrer le plan. Aucun `apply` ne découle de cette fiche.

## Critères d'acceptation

- Code de sortie 0 (aucun changement), ou 2 avec un écart expliqué ligne à ligne.
- Aucune destruction ni recréation. Sinon : revenir à l'ancienne version pour
  cette racine seule et noter la ressource en cause.

## Reçu

NOT_RUN au 30/12/2026 : aucun plan joué avec les identifiants réels.
