# Mutualisation open source — H13/H17/H18

Décision de préparation du 12/12/2026 : privilégier les composants libres
éprouvés, déjà disponibles, et éviter les services permanents supplémentaires.
L'adoption se juge par maturité, gouvernance, maintenance, documentation,
intégration à l'écosystème et licences ; les étoiles GitHub ne prouvent pas
une majorité de marché. Ne pas adopter une dépendance uniquement parce
qu'elle implémente un motif générique.

## Motifs observés dans le code

| But | Exemples existants | Brique libre candidate | Décision |
| --- | --- | --- | --- |
| Lire et publier des preuves privées bornées | R7000, Traefik, corrélateur, SAST SARIF, reçus CTEM, placement | Python standard : os, pathlib, tempfile, json (PSF) | Mutualiser les primitives I/O, pas les schémas métier ; premier lot R7000/Traefik/corrélateur |
| Accès HTTP authentifié, refus de redirection et proxy | R7000, collecteurs API CTEM | urllib.request (PSF), Requests (Apache-2.0) | Standard library pour les scripts autonomes ; Requests à réutiliser si déjà dépendance du consommateur ; ne pas coder Digest |
| Inventaire d'intention et rapprochement réseau | R7000, NetBox, Scanopy, ntopng, HAOS | NetBox (Apache-2.0), pynetbox (Apache-2.0), collection netbox.netbox pour Ansible | NetBox IPAM/DCIM ; utiliser SDK/module natif après TLS/RBAC et schéma vérifiés ; pas de CMDB supplémentaire |
| Déclaratif, convergence, check/diff/apply | scripts TrueNAS, Talos, OpenTofu, Ansible workstation | Ansible Core (GPL-3.0) | Réutiliser Ansible pour opérations supportées ; conserver API TrueNAS et OpenTofu propriétaires du cycle de vie ; pas de mutation en dry-run |
| Télémétrie et normalisation | Prometheus, Alloy, journaux Traefik, ntopng | Prometheus (Apache-2.0), OpenTelemetry Collector/Alloy (Apache-2.0), ntopng Community (GPL-3.0) | Réutiliser les pipelines et métriques existants, pas de collecteur concurrent ; le calcul métier de provenance reste distinct |
| Identités et placement | catalogue V2, identity-map, hostedBy | Backstage (Apache-2.0, CNCF) | Conserver V2 canonique, NetBox IDs dans la projection privée |
| Vulnérabilités et cycle de vie | SARIF, scans CTEM, DefectDojo | DefectDojo Community (BSD-3-Clause), SARIF OASIS | Utiliser l'import natif, maintenir les frontières de provenance, pas de second moteur de findings |
| Tests de contrat | unittest et pytest, quality gate | unittest (PSF), pytest (MIT) | Réutiliser les frameworks en place, pas de framework maison |

Les projets communautaires NetBox, Ansible, Requests, Prometheus et Backstage
ont une adoption établie (communautés amont et écosystèmes documentés).
Scanopy existant (AGPL-3.0 pour l'édition libre) reste une source
d'observation, sans preuve suffisante ici d'adoption majoritaire. Pas
d'extension payante ni de nouveau scanner. Nmap a une licence NPSL
spécifique ; ne pas en faire une nouvelle dépendance en prétendant une
licence GPL standard. Les services existants ne sont pas retirés sur
ce seul critère.

## Frontières et plan

- Lot 1 : I/O propriétaire bornée, publication exclusive, authentification
  standard HTTP (R7000 uniquement), tests sans LAN. Les adaptateurs gardent
  leurs codes retour et schémas. Le fichier privé n'est pas une attestation.
- Lot 2 : examiner les consommateurs SAST, CTEM artefacts et placement
  un à un : leur politique peut exiger répertoire privé, taille non nulle,
  digest ou journal de révision. Ne pas affaiblir ces contrôles.
- Lot 3 : NetBox/pynetbox pilote lecture seule sur HTTPS privé ; vérifier
  l'API Scanopy installée et les exports ntopng Community. Réconcilier les
  IDs existants puis proposer un diff Ansible/NetBox approuvé. Pas
  d'écriture sur observation IP/MAC seule.
- Lot 4 : réutiliser Alloy/Prometheus pour télémétrie, DefectDojo pour
  findings, et catalogue V2 pour jointure. Aucun nouveau daemon.
- OASM : reste différé selon H10 (ressources et compatibilité Redis).

Déploiement et réception LAN NOT_RUN. La qualité gate locale complète
reste à exécuter sur la workstation.

## Sources amont

- [Python urllib.request](https://docs.python.org/3/library/urllib.request.html)
- [Requests](https://github.com/psf/requests)
- [NetBox](https://github.com/netbox-community/netbox) et [pynetbox](https://github.com/netbox-community/pynetbox)
- [Ansible](https://github.com/ansible/ansible) et [collection NetBox](https://docs.ansible.com/projects/ansible/latest/collections/netbox/netbox/index.html)
- [Prometheus CNCF](https://www.cncf.io/projects/prometheus/) ; [Collector](https://github.com/open-telemetry/opentelemetry-collector) ; [Alloy](https://github.com/grafana/alloy)
- [Backstage](https://github.com/backstage/backstage) ; [DefectDojo](https://github.com/DefectDojo/django-DefectDojo)
- [ntopng](https://github.com/ntop/ntopng) ; [Scanopy](https://github.com/scanopy/scanopy)
- [pytest](https://github.com/pytest-dev/pytest) ; [NPSL](https://nmap.org/npsl/)
