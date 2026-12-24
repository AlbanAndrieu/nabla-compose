# Tâches — Réception WAN et capteurs publics existants

## 1. Résidus H04 résidu WAN (hors lab privé)

- [ ] 1.1 Vérifier sous périmètre autorisé les résidus Cloudflare/Traefik/WAF, contrôle négatif DNS/tunnels/Access et preuve d'absence d'exposition privée ; décision de droits WAF opérateur.
- [ ] 1.2 Conserver Project Honey Pot et CrowdSec indépendants ; réception publique passive et rollback sans contre-exploitation ; DECEPTION privé reste dans ses changements.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## 2. Ports publiés sur la seule adresse LAN

- [x] 2.1 Lier à `172.17.0.24` les ports publiés sur toutes les adresses de TrueNAS (IPv6 comprise) quand rien ne les utilise en boucle locale, retirer le port 9600 d'OpenSearch, sans consommateur, et refuser en CI tout nouveau port non lié. **24/12, CODED/TESTED**, sans attendre le propriétaire : c'est la convention déjà suivie par la plupart des Apps.
- [ ] 2.2 **Avant** de redéployer (`NOT_RUN`, attend SSH) : `ss -tnp state established` sur TrueNAS ne montre aucun client de ces ports en boucle locale ou en IPv6. S'il y en a un, le pointer d'abord vers `172.17.0.24`.
- [ ] 2.3 Redéployer une App à la fois. Attendu : `ss -tlnp` ne montre plus `0.0.0.0` ni `[::]` pour ses ports, et sa sonde Gatus reste verte. Retour arrière : SHA précédent.
- [ ] 2.4 Traiter les exceptions listées dans `tests/test_published_ports_contract.py` : faire passer les scripts de la boucle locale à l'adresse LAN, puis lier ces ports.
