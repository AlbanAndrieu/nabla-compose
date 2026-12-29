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
| Au 24/12 | Rien : App du catalogue TrueNAS, réglages faits dans l'interface, volume `ixVolume` |
| Conteneur | Possible en Custom App Compose, comme Pi-hole ; il faut d'abord copier `config` et `work` |
| Réglages | Possible avec le fournisseur OpenTofu `gmichels/adguard` (1.8.1, 15/12/2026) : `adguard_config` couvre `upstream_dns`, `bootstrap_dns` et `fallback_dns` ; listes, réécritures, règles et clients ont leur ressource. Testé avec AdGuard 0.107.79 le 28/12 |
| Pi-hole | Déjà dans Git : `FTLCONF_*` de `apps/pihole/compose.yml`. Une valeur posée ainsi n'est plus modifiable dans l'interface. Les listes de blocage ne sont pas dans Git |

## Décision

**Garder AdGuard Home, pour le DNS chiffré seulement** (propriétaire, 28/12/2026). L'avis
du 24/12 proposait de le retirer ; il est écarté. Le doublon disparaît autrement : AdGuard
ne filtre plus, Pi-hole garde le filtrage et les noms privés.

Le conteneur et les réglages sont dans Git, avec la reprise de l'App existante :
[`apps/adguardhome`](../apps/adguardhome/README.md). La compatibilité du fournisseur
OpenTofu avec la version 0.107.79 est testée.

Jusqu'à la dernière étape de cette reprise, Pi-hole interroge Cloudflare en clair.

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

Retour arrière : annuler le commit et redéployer.

## Reçu

24/12/2026, conteneur local, **CODED / TESTED ; DEPLOYED NOT_RUN** : image épinglée lancée
avec ce réglage, les deux serveurs sont dans `dnsmasq.conf`, un nom public et un nom privé
inconnu répondent comme attendu. Une valeur `tls://` est acceptée sans avertissement et
recopiée telle quelle : à ne jamais utiliser avec cette version.
