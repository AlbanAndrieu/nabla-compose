# Tailscale

Accès privé à distance à TrueNAS et à la workstation, sans port ouvert sur Internet.
Accord du propriétaire le 28/12/2026 pour le décrire dans Git. **Démarrer l'App et
approuver la machine lui restent réservés** : elle est déclarée `stopped`.

| Quoi | Source |
| --- | --- |
| Conteneur | [`compose.yml`](compose.yml) : sans root, sans privilège réseau, sans port publié |
| Qui accède à quoi, DNS privé | [`terraform/tailscale`](../../terraform/tailscale/main.tofu) |
| Identité de la machine | `/mnt/cpool/tailscale/state` sur le NAS, **jamais dans Git** |

## Accès donnés

| Depuis vos appareils | Ports |
| --- | --- |
| TrueNAS `172.17.0.24` | HTTPS par Traefik (443), SSH (22), DNS privé (53) |
| Workstation `172.17.0.57` | SSH (22) |
| Internet, par la maison (*exit node*, à la demande) | tous |

Tout le reste est refusé : partages SMB, interfaces publiées sur leur propre port, autres
machines du LAN. La passerelle ne peut pas ouvrir de connexion vers vos appareils. Un nouvel
appareil doit être approuvé. Attention : le port 443 donne accès à **tous** les services
`*.int.albandrieu.com`.

## Mise en service

**Pas urgent** (propriétaire, 28/12) : à lancer à sa demande.

État : **CODED / TESTED ; DEPLOYED NOT_RUN**. L'ordre compte : la règle d'accès d'abord,
sinon la politique par défaut de Tailscale laisse tous les appareils se joindre.

1. **Politique.** Dans la console Tailscale, créer un client OAuth limité à l'écriture de la
   politique, du DNS et des réglages. Depuis la workstation :

   ```bash
   read -r TAILSCALE_OAUTH_CLIENT_ID; read -rs TAILSCALE_OAUTH_CLIENT_SECRET
   export TAILSCALE_OAUTH_CLIENT_ID TAILSCALE_OAUTH_CLIENT_SECRET
   scripts/infra/terragrunt-safe.sh infrastructure/tailscale init
   scripts/infra/terragrunt-safe.sh infrastructure/tailscale import tailscale_acl.policy acl
   scripts/infra/terragrunt-safe.sh infrastructure/tailscale plan     # relire ce qui est remplacé
   scripts/infra/terragrunt-safe.sh infrastructure/tailscale apply
   ```

2. **App.** L'App du catalogue est arrêtée ; son volume est conservé, pas réutilisé. Sur
   TrueNAS, dans `/mnt/cpool/compose/nabla-compose` :

   ```bash
   sudo zfs create cpool/tailscale
   sudo install -d -o 568 -g 568 -m 700 /mnt/cpool/tailscale/state
   sudo midclt call -j app.delete tailscale '{"remove_images": false, "remove_ix_volumes": false}'
   python3 scripts/truenas/reconcile-custom-apps.py --check
   sudo python3 scripts/truenas/reconcile-custom-apps.py --apply \
     --expected-plan-hash <hash> --acknowledge I_ACCEPT_TRUENAS_CUSTOM_APP_RECONCILE
   sudo midclt call -j app.start tailscale
   ```

3. **Connexion.** Aucune clé à créer ni à stocker : le journal affiche un lien. L'ouvrir
   avec votre compte Tailscale et approuver la machine. Le lien change toutes les minutes ;
   prendre le dernier.

   ```bash
   sudo docker logs --since 2m ix-tailscale-tailscale-1 2>&1 | grep 'https://login'
   ```

   Dans la console, révoquer aussi les anciennes clés et retirer l'ancienne machine TrueNAS.

4. **Réception, depuis un téléphone en 4G/5G** :
   - `https://sample.int.albandrieu.com` s'ouvre ;
   - `http://172.17.0.24:20720` et `172.17.0.1` ne répondent pas ;
   - avec l'exit node, une page « quelle est mon IP » montre l'adresse de la maison.

   Puis passer l'entité à `active` et l'App à `running`.

**Retour arrière :** `app.stop tailscale`. Rien d'autre n'en dépend. En cas de doute sur un
appareil, le retirer dans la console Tailscale.

## Reçu

28/12/2026, réseau local de test : image et Compose du dépôt, serveur de coordination
Headscale 0.29.9, règles d'accès de ce dépôt (adresses et propriétaire adaptés) :

- la passerelle s'enregistre sans privilège, 16 Mio de mémoire, routes approuvées seules ;
- depuis un réseau séparé : ports 443 et 22 de TrueNAS et 22 de la workstation ouverts ;
  ports 80 et 445, port 443 de la workstation et une troisième machine bloqués, avec ou sans
  exit node ; Internet joignable par l'exit node ;
- connexion par lien, sans clé ; redéployée, elle reste connectée.

Non testé : le vrai service Tailscale, dont la validation de la politique
(`autogroup:owner`, bloc `tests`), le DNS privé, les réglages du compte et la traversée des
deux routeurs.
