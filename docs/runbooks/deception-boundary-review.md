# Réception privée G4/G5 — retrait OpenHands et Dockhand observateur

Mode connecté uniquement, checkout canonique propre à la révision revue.
Les commandes ci-dessous ne sont pas à exécuter depuis un agent offline.
Lire [la matrice H04](../security/deception-lab.md) et préserver les autres
Apps volontairement stoppées, HAOS et le chantier OpenHands Talos H11.

## Retrait de l'App TrueNAS OpenHands

Retirer uniquement la configuration Compose legacy et l'App arrêtée, sans
supprimer image, ix volumes, dataset ou snapshot ; conserver la rétention
ZFS. L'identité catalogue reste `retired` à titre historique, sans sonde ou
binding runtime. Aucun déploiement Talos n'est déclenché. Préflight et retour
privé : état/containers, état du dataset et snapshot récupérable vérifié,
absence de tâche de démarrage/en cours. Pendant une fenêtre de maintenance,
suspendre les acteurs externes susceptibles de démarrer ou recréer cette App
et vérifier la version du middleware et le checkout réellement installés.

```bash
sudo AGENT_EXECUTION_MODE=workstation bash scripts/truenas/retire-openhands.sh --check
```

Une fois le plan et la récupération des données validés par le propriétaire :

```bash
sudo AGENT_EXECUTION_MODE=workstation NABLA_RUNTIME_CHANGE_APPROVED=yes \
  NABLA_OPENHANDS_BACKUP_VERIFIED=yes bash scripts/truenas/retire-openhands.sh --apply
sudo AGENT_EXECUTION_MODE=workstation bash scripts/truenas/retire-openhands.sh --check
```

Refus si App non arrêtée, résultat ambigu ou garde de profil non LEGACY.
Ne pas exécuter si un autre acteur peut la démarrer simultanément. Vérifier
séparément les éventuels sandboxes résiduels hors projet (sans prune global),
les profils, entrées de cron et redémarrage. Rollback de données depuis la
copie conservée uniquement ; ne pas remettre la définition à socket RW en
service. Dockhand : suivre [sa recette dédiée](../../apps/dockhand/README.md).

## Contrat de capture de frontière des conteneurs

Prolongement de l'audit autostart. L'opérateur collecte en lecture seule les
mêmes identifiants Docker complets et états, y compris les conteneurs arrêtés,
à un instant cohérent. Il projette uniquement les champs ci-dessous (pas de
Docker inspect brut, env, labels, secrets ou chemins de montage dans les
fichiers transmis). `null` indique une observation non démontrée. Pour
`dockerSocket`, `none` signifie seulement absence de montage direct constatée
sur ce périmètre ; examiner aussi mounts des parents `/`, `/run`, `/var/run`,
symlinks, volumes nommés, endpoints TCP et proxys, accès hôte et règles réseau
par preuve indépendante. `unknown` si non déterminable. Les booléens ne sont
pas une attestation et ne doivent pas être déduits d'un nom de conteneur.

Exemple **synthétique**, à ne pas confondre avec une capture réelle :

```json
[
  {
    "id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "dockerSocket": "read-only",
    "privileged": false,
    "hostNetwork": false,
    "hostPID": false,
    "hostIPC": false,
    "hostMounts": true,
    "extraDevices": false,
    "addedCapabilities": false,
    "noNewPrivileges": null
  }
]
```

`hostMounts` recense les accès bind mount hôte, `extraDevices` les passages de
périphériques et accès GPU, `addedCapabilities` les ajouts explicites ; aucun
`false` n'est une preuve de confinement exhaustif. Réception avec le même jeu
VM/autostart/containers que dans [TP-03](truenas-operational-profiles.md), sur
fichiers privés réguliers 0600, sans symlinks. `umask 077` avant toute capture.

```bash
python3 scripts/truenas/audit-operational-profile-autostart.py \
  --vm-json "$PRIVATE_DIR/vms.json" \
  --containers-json "$PRIVATE_DIR/containers.json" \
  --boundaries-json "$PRIVATE_DIR/container-boundaries.json" \
  > "$PRIVATE_DIR/boundary-review.json"
```

Enregistrer SHA installé, révisions catalogue/opérateur, provenance, instant
UTC et couverture réelle dans le dossier privé. Revoir chaque `reviewReasons`
et chaque inconnu, y compris les usages légitimes du socket de la plateforme
(hors lab). Ne publier que les compteurs et les statuts globaux. Une liste
vide, un snapshot partiel ou même zéro finding ne prouve pas l'absence de
voies de contournement : `runtimeVerified=false`, `activationAllowed=false`.
Ce contrôle ne remplace ni l'isolation hyperviseur, ni une recette réseau
négative, ni la vérification des clés, sauvegardes et accès stockage.
