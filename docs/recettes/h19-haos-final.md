# H19 — réception finale HAOS

## Item

Rang 7, H19 P1 ; tâche OpenSpec `receive-haos-iot-h19-h18` 1.1.
Le contrôleur refuse désormais les registres ambigus au lieu d'annoncer
une intégration présente. Il refuse aussi les références à une intégration
absente, même pour une entité désactivée ; les entités manuelles sans
référence restent admises. Il ne prouve pas une sauvegarde restaurable.

## Préconditions

Propriétaire / agent Workstation autorisé, après fusion revue ; versions et
SHA réellement utilisés consignés. Accès privé à HAOS et au stockage de
sauvegarde ; jeton longue durée valide fourni par l'opérateur, jamais Git.
Conserver l'App Home Assistant héritée arrêtée. Ne pas modifier le proxy,
redémarrer ni restaurer implicitement. La restauration doit cibler une VM
isolée, sans accès aux actionneurs ni conflit d'identité avec la production.

## Commandes

Hors ligne dans le clone :

```bash
uv run pytest -q tests/test_haos_configuration.py tests/test_set_haos_http_port.py tests/test_haos_iot_inventory.py
```

Dans l'app Terminal officielle HAOS uniquement, copier le script revu selon
le [runbook existant](../runbooks/homeassistant-os-fresh-install.md), puis :

```bash
bash /config/check-haos-configuration.sh --check --validate-config
```

Capturer en privé les versions Core/OS/Supervisor et l'état Supervisor.
Créer une sauvegarde neuve chiffrée et effectuer la restauration isolée via
l'interface HAOS suivant le runbook, uniquement sur autorisation explicite.
Après reboot autorisé, comparer identité VM/NetBox, état Core/Supervisor et
absence de seconde instance active. Aucun export des registres dans la PR.

## Critères d'acceptation

- Contrôleur : code 0, versions présentes, Supervisor sain/supporté et
  configuration valide ; registre ambigu = code 1 sans donnée privée.
- Reçu privé daté de sauvegarde, restauration isolée et retour arrière ;
  la simple ligne `backup_restore=NOT_VERIFIED` ne ferme jamais H19.
- État après reboot, identité cohérente et ancienne App toujours arrêtée.
- Aucun achat, appairage ou changement d'alarme/volet.

## Reçu

NOT_RUN : devbox hors ligne, sans VM ni preuve privée de restauration.
À renseigner par propriétaire / Workstation : UTC, SHA du script, versions,
environnement, sauvegarde et cible isolée, résultat réel et retour arrière.
La tâche 1.1 reste ouverte jusqu'à réception ; aucune acceptation déduite
des tests ou de la fusion de la PR.
