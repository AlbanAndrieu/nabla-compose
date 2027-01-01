# Conception — Réponse à compromission et kill switch

Réutiliser Keycloak, Entra ID, Cloudflare Access, Vaultwarden, Wazuh,
TrueNAS/ZFS, Talos et le kill switch existant. Ne pas révoquer le compte
de secours ni le canal SSH FIDO2 ; utiliser une workstation saine ou une
console indépendante. Les jetons d'accès JWT autonomes peuvent rester
valides jusqu'à expiration ; tester les refus côté ressources et bloquer
la réauthentification immédiatement si l'attaque continue.

Les snapshots de datasets et zvols sont des preuves de stockage, non des
captures RAM, et ne garantissent pas la cohérence applicative. Inventorier
VM/disques, montages Docker et couches écrites, applications et journaux ;
aucune destruction ou restauration automatique. Préserver une copie
isolée, horodatée, protégée et hachée si possible. Pas de snapshot global
récursif implicite ni de transfert de données personnelles.

Le kill switch garde l'ordre historique des actions mais sélectionne les
charges réellement actives et déduplique par cible runtime. Le journal
privé versionné est écrit avant et après chaque action ; une opération
incertaine reste visible ; un second arm ne doit pas écraser le journal.
La reprise ne redémarre jamais une charge initialement arrêtée. Un
disarm partiel garde le journal et peut reprendre les actions restantes.
Aucune réouverture automatique des comptes : la restauration d'identité
est une décision distincte. Préserver le canal LAN/SSH, retirer les
exceptions host WAN implicites ; la chaîne forward Docker/VM et les flux
LAN restent un périmètre à qualifier sur l'installation réelle.

Sources et gestes opérateur dans
[le runbook](../../../docs/runbooks/incident-response-kill-switch.md).
