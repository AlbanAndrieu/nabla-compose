# Étude — Tor et VPN pour le homelab et la workstation

Date : 28/12/2026. Rien n'est activé. Sources : ce dépôt et les
documentations liées. Aucun débit ni aucune fuite n'a été mesuré sur le réseau réel.

## Réponse courte

- **Ne pas faire passer tout le homelab** par un VPN ou par Tor : cela casserait le tunnel
  Cloudflare et ralentirait sauvegardes et mises à jour, pour un gain faible.
- **Accès à distance : Tailscale**, déjà installé mais arrêté. C'est le premier besoin réel.
- **Téléchargements : ProtonVPN dans Gluetun**, déjà codé, à activer après l'abonnement.
- **Workstation : VPN à la demande**, pas en permanence.
- **Tor : Tor Browser sur la workstation**, à la demande. Pas de service Tor permanent.

## Trois besoins différents

| Besoin | Outil | Ce qu'il ne fait pas |
| --- | --- | --- |
| Entrer chez soi depuis l'extérieur | VPN d'accès (Tailscale, WireGuard) | Ne cache pas l'adresse IP des sorties |
| Cacher son adresse IP au site visité et ses sites au fournisseur d'accès | VPN de sortie (ProtonVPN) | Déplace la confiance vers le fournisseur VPN |
| Ne laisser personne relier la visite à soi | Tor | Lent, souvent bloqué, inutile si l'on se connecte à un compte |

Le DNS chiffré ([AdGuard Home](../apps/adguardhome/README.md)) cache les noms demandés.
Le fournisseur d'accès voit encore les adresses IP contactées et souvent le nom du site
dans la connexion TLS.

## Accès à distance

La Freebox est devant le R7000, qui fait un second NAT. C'est ce qui décide :

| Voie | Fonctionne ici ? | Avis |
| --- | --- | --- |
| Serveur WireGuard de la Freebox | Il mène à `192.168.1.0/24`, pas au LAN `172.17.0.0/24`. Il faudrait ouvrir des redirections sur le R7000. Coupé exprès le 19/11 | Non |
| WireGuard sur TrueNAS | Deux redirections de port en chaîne et un port ouvert sur Internet | Non |
| **Tailscale sur TrueNAS** | Connexion sortante, aucun port ouvert, traverse les deux NAT | **Oui** |
| Cloudflare Tunnel et Access | Déjà en service pour les sites web publiés | Garder pour le web ; pas pour SSH ni SMB |

Le [plan personnel de Tailscale](https://tailscale.com/pricing) est gratuit jusqu'à six
utilisateurs. Sa contrepartie : Tailscale gère l'annuaire des machines et leurs clés
publiques. Pour garder la main, activer
[Tailnet Lock](https://tailscale.com/kb/1226/tailnet-lock), qui exige la signature d'une
de vos machines pour en ajouter une.

Réglages voulus :

- n'annoncer que `172.17.0.24/32` et `172.17.0.57/32`, pas tout le LAN ;
- n'autoriser que vos appareils, et seulement les ports utiles (443, SSH) ;
- envoyer `int.albandrieu.com` à Pi-hole (`172.17.0.24`) ;
- proposer TrueNAS comme *exit node* : sur un Wi-Fi public, le trafic du portable sort alors
  par la maison, sans abonnement ;
- jamais de Funnel, qui publie un service sur Internet.

## Flux par flux

| Flux | Aujourd'hui | Recommandation |
| --- | --- | --- |
| Torrents et recherches d'indexeurs | Gluetun codé, pas activé | **VPN obligatoire**, coupé si le tunnel tombe. Jamais Tor : [le projet Tor le déconseille](https://support.torproject.org/misc/misc-4/) |
| Tunnel Cloudflare | Direct | Direct : un VPN couperait les sites publiés |
| Sauvegardes, images Docker, mises à jour | Direct, TLS | Direct : volumineux et déjà chiffré |
| API d'IA, GitHub, messagerie, banque | Direct | Direct : vous y êtes identifié, et une IP de VPN ou de Tor déclenche des blocages |
| Scans de sécurité de vos propres sites | Direct | Direct : les sites bloqueraient Tor, le résultat serait faux |
| SearXNG | Direct | Direct ; VPN possible plus tard. Beaucoup de moteurs refusent Tor |
| Nœud Bitcoin | En clair, la nuit | Seul cas utile pour Tor côté serveur, mais sans urgence : le nœud n'a pas de portefeuille. [Bitcoin Core le prend en charge](https://github.com/bitcoin/bitcoin/blob/master/doc/tor.md). Ne pas imposer `onlynet=onion`, qui réduit la diversité des pairs |
| DNS | En clair, chiffrement préparé | DoH par AdGuard ; pas de Tor, trop lent pour tout le foyer |
| Navigation courante de la workstation | Direct, DNS déjà chiffré | Direct chez soi ; exit node ou ProtonVPN en déplacement |
| Recherche sensible ponctuelle | Direct | **Tor Browser**, sans se connecter à un compte |

## Workstation

- **Un seul VPN prend tout le trafic à la fois.** Tailscale et ProtonVPN se disputent les
  routes et le DNS ([limites documentées](https://tailscale.com/kb/1105/other-vpns)).
  Tailscale pour l'accès ; ProtonVPN seulement quand il faut une autre IP.
- ProtonVPN doit exclure `172.17.0.0/24` et laisser `~int.albandrieu.com` à Pi-hole. Sinon
  les interfaces privées, NFS et le nœud Talos hébergé sur la workstation décrochent.
- Ne pas envoyer tout le système dans Tor : comptes, mises à jour et navigateur habituel y
  révèlent l'identité, ce qui annule l'intérêt.
- Garder tout usage professionnel hors de ces VPN personnels et de Tor.

Ces réglages appartiennent au dépôt `ansible-workstation`.

## Tor côté serveur

L'App `arti` 2.6.0 est installée et arrêtée. **La laisser arrêtée** : aucun flux n'en a
besoin aujourd'hui, et un proxy ouvert sur le LAN servirait à tout appareil compromis.
Si Bitcoin doit l'utiliser : version à jour, réseau Docker privé partagé avec `bitcoind`
seul, aucun port publié. Ne jamais héberger de nœud de sortie : votre adresse IP
répondrait du trafic d'inconnus.

## Plan proposé

| Ordre | Action | Coût | Qui |
| --- | --- | --- | --- |
| 1 | Terminer le DNS chiffré ([recette](../apps/adguardhome/README.md)) | 0 € | Propriétaire, sur le NAS |
| 2 | Démarrer Tailscale, décrit dans Git ([recette](../apps/tailscale/README.md)) | 0 € | Propriétaire |
| 3 | Souscrire ProtonVPN, puis activer Gluetun et passer sa [batterie anti-fuite](arr-media-library-roadmap.md) | Abonnement | Propriétaire |
| 4 | Client ProtonVPN et Tor Browser sur la workstation, à la demande | Inclus dans 3 | `ansible-workstation` |
| 5 | Bitcoin par Tor, si l'anonymat du nœud devient un besoin | 0 € | Plus tard |

Étape 2 acceptée par le propriétaire le 28/12 et écrite : [`apps/tailscale`](../apps/tailscale/README.md).
Le démarrage et l'approbation de la machine lui restent réservés.

Report du propriétaire, 28/12 : les étapes 1 et 2 ne sont pas urgentes. Suivi :
[tâches 2.1 à 2.4](../openspec/changes/review-platform-resources-h08/tasks.md).
