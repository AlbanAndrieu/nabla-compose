# Évaluation — AdGuard Home face à Pi-hole

Date : 24/12/2026. Demande du propriétaire : usages d'AdGuard Home, doublon avec Pi-hole,
pilotage en IaC. Sources : ce dépôt et un essai local de l'image Pi-hole épinglée. La
configuration réelle d'AdGuard (volume `ixVolume` de TrueNAS) n'a **pas** été lue.

## Usage

Un seul consommateur est déclaré : Pi-hole, qui lui envoyait les noms publics sur
`172.17.0.24:553`. HAProxy le listait aussi, mais pfSense est retiré depuis le 18/11.
Aucun client du LAN ne lui est adressé par le DHCP ou le relais R7000.

## Doublon

| Fonction | Pi-hole | AdGuard Home | Conclusion |
| --- | --- | --- | --- |
| Filtrage publicité et pistage | oui | oui | Doublon |
| Noms privés `*.int.albandrieu.com` | oui, synchronisés depuis Traefik | non | Pi-hole seul |
| Statistiques | oui, mais le relais R7000 y apparaît comme un seul client | ne voyait que Pi-hole | Doublon, moins précis |
| DNS chiffré vers Internet (DoH) | non (FTL v6.9) | oui | **Seul apport d'AdGuard** |

## IaC

| Voie | État |
| --- | --- |
| Aujourd'hui | Rien : App du catalogue TrueNAS, réglages faits dans l'interface, volume `ixVolume` |
| Conteneur | Possible en Custom App Compose, comme Pi-hole ; il faut d'abord copier `config` et `work` |
| Réglages | Possible avec le fournisseur OpenTofu `gmichels/adguard` (1.8.1, 15/12/2026) : `adguard_config` couvre `upstream_dns`, `bootstrap_dns` et `fallback_dns` ; listes, réécritures, règles et clients ont leur ressource. Compatibilité avec AdGuard 0.107.79 non testée |
| Pi-hole | Déjà dans Git : `FTLCONF_*` de `apps/pihole/compose.yml`. Une valeur posée ainsi n'est plus modifiable dans l'interface. Les listes de blocage ne sont pas dans Git |

## Avis

**Retirer AdGuard Home.** Il double Pi-hole pour un seul apport, consomme de la mémoire et
ajoute une étape DNS sur la même machine : si TrueNAS s'arrête, les deux tombent ensemble.
Le mettre en IaC serait faisable, mais ne corrigerait pas ce doublon.

Conséquence acceptée : les requêtes sortent en clair vers Cloudflare, visibles du
fournisseur d'accès. C'était déjà le cas dès l'arrêt d'AdGuard. La workstation garde son
propre DNS chiffré.

Pour retrouver le chiffrement, dans cet ordre :

1. Attendre Pi-hole : ses développeurs ont annoncé en juillet 2026 un DoT/DoH natif dans FTL.
   Absent des notes de la dernière version stable lue (v6.9.1, 20/12/2026).
2. Si c'est urgent, `dnscrypt-proxy`, la solution documentée par Pi-hole : un petit
   conteneur dans la même App, entièrement décrit dans Git.
3. Remettre AdGuard Home seulement si une de ses fonctions propres devient nécessaire.

## Reste à décider par le propriétaire

- Supprimer l'App TrueNAS et son volume. Avant cela, exporter `AdGuardHome.yaml` dans un
  endroit privé (il contient le hash du mot de passe) et y chercher des réécritures ou des
  règles absentes de Pi-hole. Tant qu'elle est seulement arrêtée, le retour arrière est immédiat.
- Ensuite, passer l'entité `adguardhome` de `disabled` à `retired` et retirer ses références.

## Recette du changement Pi-hole

Redéployer coupe le DNS de Pi-hole quelques dizaines de secondes. Le R7000 garde la Freebox
en secours pour les noms publics, pas pour `*.int`. Sur TrueNAS, checkout à jour :

```sh
sudo -n midclt call -j app.redeploy pihole
sudo -n docker exec pihole pihole-FTL --config dns.upstreams        # [ 1.1.1.1, 1.0.0.1 ]
```

Depuis le LAN :

```sh
dig +short @172.17.0.24 example.com                     # une adresse
dig +short @172.17.0.24 sample.int.albandrieu.com       # 172.17.0.24
dig +tcp +short @172.17.0.24 example.com                # une adresse
```

Retour arrière : annuler le commit et redéployer. Remettre `172.17.0.24#553` n'a de sens
qu'avec AdGuard redémarré.

## Reçu

24/12/2026, conteneur local, **CODED / TESTED ; DEPLOYED NOT_RUN** : image épinglée lancée
avec ce réglage, les deux serveurs sont dans `dnsmasq.conf`, un nom public et un nom privé
inconnu répondent comme attendu. Une valeur `tls://` est acceptée sans avertissement et
recopiée telle quelle : à ne jamais utiliser avec cette version.
