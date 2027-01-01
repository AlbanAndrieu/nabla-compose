---
name: homelab-incident-response
description: Guider une réponse à compromission de compte ou de service du homelab, révoquer sessions et refresh tokens, conserver les preuves, préparer le kill switch puis la reprise avec YubiKey.
---

# Réponse à incident — homelab Nabla

Lire le [runbook canonique](../../../docs/runbooks/incident-response-kill-switch.md)
et le [kill switch existant](../../../docs/runbooks/kill-switch-20261129.md).
Ce skill organise les gestes autorisés, pas une autorisation d'agir.
Un agent distant/offline ne fait que préparer les plans et tests locaux.
Pas de réseau LAN, secret, exécution `--apply`, snapshot ou mutation
d'identité par un agent. Le propriétaire utilise un poste sain.

1. **Révoquer** : identifier SID/UUID immuable, tenant/realm et applications ;
   exporter alertes/journaux privés, invalider sessions Keycloak, Entra et
   Access, révoquer aussi sessions applicatives, offline tokens, clés/API
   compromises. Vérifier refus refresh/access/session ; le logout seul
   n'est pas un blocage. Si l'attaque continue, bloquer le compte dès maintenant.
2. **Verrouiller et préserver** : désactiver uniquement les comptes ciblés ;
   protéger compte de secours et clés YubiKey. Inventorier les VM et
   conteneurs, capturer preuves volatiles si sûr, snapshots ZFS ciblés des
   zvols/datasets/bind mounts ; noter ce qui manque. Ne pas restaurer.
3. **Isoler** : revue du plan par
   `python3 scripts/truenas/kill-switch.py check`. Le propriétaire choisit
   le confinement ciblé ou le kill switch global. Si chiffrement/exfiltration
   actif, isoler sans attendre les phases précédentes. Vérifier aussi
   ingress WAN, flux Docker/VM et workstation, pas seulement TrueNAS.
4. **Reprendre** : éradiquer, rotation des secrets, restaurer en espace isolé,
   vérifier négatifs, YubiKey et garde profil ; redémarrer les seules charges
   précédemment actives. Réouverture WAN et comptes par décisions distinctes.

Pour chaque action : incident ID, UTC, acteur, périmètre, autorisation,
preuve redacted, résultat `PASS / FAIL / DENIED / NOT_RUN / PARTIAL`,
prochain contrôle. Journal et pièces hors Git, données personnelles exclues.
Ne pas effacer l'état partiel ni déduire une révocation ou une isolation
complète d'un HTTP 200 ou d'un arrêt de service. Ne jamais tester avec une
identité de production sans accord, ni désactiver les deux voies de secours.
