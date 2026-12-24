# Tâches — Home Assistant OS et inventaire physique

## 1. Résidus H19→H18

- [ ] 1.1 H19 : recevoir sauvegarde neuve/restauration/rollback, versions HAOS, Core et Supervisor, état post-reboot et ancienne App arrêtée ; jeton longue durée fourni par opérateur, jamais Git.
- [ ] 1.2 H18 : collecteurs NetBox/Scanopy/ntopng natifs, réconcilier doublon interfaces TrueNAS, inventaire IP/IoT, jointure OWNER et provenance V2.
- [ ] 1.3 Étudier compatibilité Flexom/Overkiz/EnOcean/io/RTS et inventaire HAOS en lecture seule avant décision USB/radio ; aucune mutation domotique.
- [x] 1.4 Contrôles hors ligne : registre HAOS ambigu (identifiant vide ou en double, documents multiples) refusé par `check-haos-configuration.sh` ; intégration ou parent absent refusé par `export-haos-iot-inventory.sh` avant tout export. Recettes [H19](../../../docs/recettes/h19-haos-final.md) et [H18](../../../docs/recettes/h18-haos-inventory.md) : NOT_RUN.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
