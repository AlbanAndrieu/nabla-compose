# ADR-0002 — Home Assistant OS neuf en VM TrueNAS

- **Statut :** accepted par décision opérateur du 02/12/2026 ; runtime NOT_VERIFIED.
- **Date initiale :** 2026-11-10 (proposition Container, remplacée).
- **Liens :** [étude H18/H19](../roadmap-homeassistant-integrations.md),
  [runbook installation HAOS](../runbooks/homeassistant-os-fresh-install.md).

## Décision

Abandonner la cible HA Container (App native et Custom Compose). Installer
**HAOS neuf** (Home Assistant OS) sur TrueNAS 26, sans migration, restauration
des anciennes entités ou reprise du recorder PostgreSQL. Piloter le cycle
de vie par le script versionné `scripts/truenas/deploy-homeassistant-os.py`.
L'ancienne instance est arrêtée, jamais désinstallée, et ses données demeurent
intactes : ce n'est pas une seconde instance active ni une cible de migration.

HAOS apporte Supervisor et les apps intégrées. Un bridge LAN existant permet
la découverte multicast sous réserve des limites du réseau ; les dongles
sont affectés exclusivement à la VM, sur sélection vérifiée. Pas de nouvel
accès WAN, de port publié sur le NAS ni de modification DNS pendant la recette.

## Alternatives et conséquences

- Container/Compose : supporté, mais sans Supervisor/apps ; abandonné pour H19.
- HAOS dédié : meilleure indépendance du NAS, achat et maintenance matériels ;
  non retenu tant que la VM répond au budget RAM/ZFS.
- Talos : HA Container possible, mais pas les fonctions intégrées de HAOS.
- HAOS VM : 2 vCPU/4 Gio RAM, zvol indépendant de 64 Gio, DHCP LAN et
  autostart après confirmation. Préserver une marge RAM de 2 Gio à l'issue
  de l'arrêt de l'ancienne App, sans surallocation forcée.

Les intégrations EnOcean/Somfy ne deviennent pas compatibles par magie :
H18 conserve ses tests radio, les références des modules et la lecture seule
de l'alarme. Les sauvegardes **nouvelles** HAOS et le catalogue existant
seront réconciliés après réception du runtime. Voir
[préconisations HA](https://www.home-assistant.io/installation/alternative/)
et [TrueNAS VM](https://www.truenas.com/docs/scale/26/virtualmachines/managingvms/).
