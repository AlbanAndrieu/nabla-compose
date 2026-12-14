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

## Convergence avec #582 et #583

Le module CTEM `scan_evidence_io.py` conserve le contrat JSON strict,
la limite de 16 MiB et le refus des sorties vides. Il délègue désormais
l'I/O à `nabla_ops/private_io.py` : refus des hardlinks, détection de
modification concurrente et publication exclusive d'un fichier complet
sur le même filesystem. Le répertoire parent reste sous contrôle de
l'appelant. Pas de changement du contrat d'identité ni du préflight V3.
L1 synthétique : roundtrip, refus hardlink, doublons JSON, limites,
symlinks et nettoyage après fsync échoué ; L2/L3 et runtime NOT_RUN.

## Réduction des doublons de scanners (#568/#571)

| But | Brique OSS existante | Choix de préparation |
| --- | --- | --- |
| Détection de bibliothèques JS vulnérables | [ZAP Retire.js add-on](https://www.zaproxy.org/docs/desktop/addons/retire.js/) | Pilote passif ZAP sur les pages réellement visitées ; comparer couverture au CLI avant remplacement, garder SCA distinct. |
| Préflight et identité HTTP | Python urllib et corpus V3 #583 | Conserver 38 vecteurs ; aucune autorisation fondée sur le marqueur de scan. |
| Découverte DNS et empreintes | Subfinder / Nuclei existants | Ne pas dupliquer la détection ; rapports publics agrégés, détails privés. |
| TLS/PQC | testssl et pqcscan existants | Mutualiser uniquement la projection et la preuve de couverture ; ne pas assimiler négociation hybride à certification. |
| Télémétrie | [OpenTelemetry CNCF Graduated](https://www.cncf.io/announcements/2026/05/21/cloud-native-computing-foundation-announces-opentelemetrys-graduation-solidifying-status-as-the-de-facto-observability-standard/) et Prometheus | Réutiliser Alloy existant ; pas de daemon supplémentaire. |

Recette suivante : Retire.js doit marquer un téléchargement manquant ou une
exclusion expirée comme incomplet ; ne jamais transmettre de jeton Access
à un CDN tiers. Ne pas publier de WAN via workflow_dispatch public.
Ne pas étendre le périmètre Access ni supprimer de scanner avant preuve
de parité. Les projets spécialisés déjà installés sont conservés sans
présumer une majorité de marché ; pas de dépendance supplémentaire.

## Lot 2 — preuves SAST et crypto, puis mises à jour (12/12)

- SAST : lecture privée et publication exclusive du baseline SARIF via
  `nabla_ops.private_io` (20 MiB, non vide, parent canonique), sans modifier
  l'identité des findings ni la validation OASIS.
- Crypto : lecture via la même primitive, avec parent privé et option
  `allow_empty` préservés. La publication crypto reste remplaçable (un échec
  récent doit remplacer une preuve de succès ancienne) ; ne pas la convertir
  en publication exclusive. H17 public/catalogue et privé : contrats différents,
  migration différée jusqu'à recette des deux modes.
- Dépendances : [Renovate OSS](https://github.com/renovatebot/renovate) et son
  [manager Compose](https://docs.renovatebot.com/modules/manager/docker-compose/)
  plutôt qu'un scanner de tags maison. Token absent = erreur explicite ;
  fenêtres hebdomadaires élargies au lundi entier et mensuelles aux jours
  déjà définis. Sentry, Wazuh et Scanopy : groupes par stack, pas de lot global
  Docker. Langfuse : approbation explicite, aucun automerge. Les images
  interpolées (OpenRAG notamment) et digests Scanopy restent à vérifier
  avec un dry-run réel ; aucun tag ni digest inventé.
- Pour les contrôles génériques : [OPA](https://www.openpolicyagent.org/) (Apache-2.0,
  CNCF Graduated) à évaluer uniquement si les politiques Checkov/Trivy existantes
  ne couvrent pas les invariants. Pas de nouveau moteur dans ce lot.
  [JSON Schema](https://json-schema.org/) et [jsonschema](https://github.com/python-jsonschema/jsonschema)
  déjà utilisés restent la référence pour les contrats structurels.
  La gouvernance et la maturité ne prouvent pas une majorité universelle ;
  aucune dépendance nouvelle n'est installée.

Recette : valider les tests SAST/crypto/Renovate sur le SHA exact, puis
`mise run agent-pre-push` sur workstation. Réactiver le token par le
propriétaire ou arbitrer la migration vers une unique App hébergée ; tester
Renovate en dry-run et vérifier le Dashboard et les dépendances ignorées.
L2/L3, exécution Renovate authentifiée et runtime NOT_RUN. Aucun déploiement.

## Lot 3 — couverture Retire.js (12/12)

Le CLI existant reste la référence jusqu'à une recette de parité avec le
[module passif officiel ZAP](https://www.zaproxy.org/docs/desktop/addons/retire.js/).
Les téléchargements partiels, références non éligibles, limites, exclusions
expirées et rapports outil incomplets ne produisent plus un succès de couverture.
Les findings effectivement détectés restent exploitables. Les CDN directement
référencés restent anonymes ; toute redirection hors origine HTTPS est refusée.
Le rapport ne publie pas la destination d'une redirection. Aucun jeton n'est
ajouté, aucun WAF affaibli. Le périmètre reste les scripts externes statiques
référencés par les pages revues (ni JS dynamique, ni inline). Avant retrait du
CLI, comparer sur une même version des données Retire.js les scripts réellement
visités, les CVE et les échecs de collecte ; ZAP ne couvre pas une ressource
qu'il n'a pas observée. Parité live NOT_RUN, aucun nouveau daemon.

## Lot 3 — réduction du code d'orchestration TrueNAS (12/12)

AutoKuma, Wazuh, Cyberbro et Scrutiny délèguent la création et mise à jour des
Custom Apps au même moteur natif `midclt` + `jq` (outils déjà installés ; [jq](https://github.com/jqlang/jq), [middleware TrueNAS](https://github.com/truenas/middleware)).
Le mode include et le YAML rendu Scrutiny gardent leurs payloads différents.
AutoKuma seul redéploie explicitement une App existante après update.
Refus de requête échouée, réponse ambiguë, ID différent, App catalogue ou
Compose symlink. L'exigence `custom_app == true` peut révéler un écart de
schéma sur le middleware installé : arrêt sûr et adaptation après recette,
jamais conversion implicite. Ne pas supprimer les gates applicatifs,
les chemins ZFS ni les preuves. Aucun nouveau daemon ni bibliothèque.
Les scripts FastAPI/DSOMM restent candidats (payload et cycle de vie distincts).
Recette locale synthétique du moteur : 16 scénarios ; L2/L3 et TrueNAS NOT_RUN.

## Lot 4 — FastAPI Sample et DSOMM (14/12)

Le moteur commun de #581 couvre aussi le JSON structuré de DSOMM (update
objet, create chaîne) et le flux include de Sample (redeploy uniquement
si existant). Sample conserve sa requête sudo et son journal privé
via des fonctions limitées au sous-shell de réconciliation. Aucun
changement des étapes de build, stockage, secrets, smoke Caddy ou
acceptation. Le contrôle `custom_app == true` reste fail-closed.
Tests de payload et refus JSON ajoutés ; runtime et L2/L3 NOT_RUN.
Rollback : revert du lot uniquement, sans revenir sur #581.
