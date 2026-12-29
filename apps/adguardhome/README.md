# AdGuard Home

Chiffre les requêtes DNS du homelab vers Internet (DoH). Décision du propriétaire,
28/12/2026 : garder AdGuard Home pour cet usage et le décrire dans Git.

Pi-hole garde le filtrage, les statistiques et les noms `*.int.albandrieu.com`. AdGuard ne
filtre rien et ne tient pas de journal des requêtes.

**Recette et bascule de Pi-hole reportées** par le propriétaire le 28/12 : ne pas les lancer
sans sa demande. Suivi : [tâches 2.1 à 2.3](../../openspec/changes/review-platform-resources-h08/tasks.md).

| Quoi | Source |
| --- | --- |
| Conteneur | [`compose.yml`](compose.yml), Custom App `adguard-home` |
| Réglages DNS | [`terraform/adguard`](../../terraform/adguard/main.tofu), appliqués par l'opérateur |
| Compte et hash du mot de passe | `/mnt/cpool/adguardhome/conf/AdGuardHome.yaml` sur le NAS, **jamais dans Git** |

L'état OpenTofu ne contient pas le mot de passe : il reste dans l'environnement de l'opérateur.

## Étape 1 — Reprendre l'App du catalogue

État : **CODED / TESTED ; DEPLOYED NOT_RUN**. Tant que Pi-hole n'utilise pas AdGuard, cette
étape ne coupe pas le DNS. À lancer sur TrueNAS, dans `/mnt/cpool/compose/nabla-compose`,
avec ce changement fusionné. L'ancien volume est copié, puis conservé.

```bash
OLD=/mnt/.ix-apps/app_mounts/adguard-home
NEW=/mnt/cpool/adguardhome
grep -c '^schema_version' "$OLD/config/AdGuardHome.yaml"     # 1 ; sinon arrêter ici
sudo midclt call -j app.stop adguard-home
sudo zfs create cpool/adguardhome
sudo mkdir -p "$NEW/conf" "$NEW/work"
sudo cp -a "$OLD/config/." "$NEW/conf/"
sudo cp -a "$OLD/work/." "$NEW/work/"
# Ports internes du nouveau conteneur ; l'App du catalogue peut en utiliser d'autres.
sudo sed -i -e '/^http:/,/^[a-z]/ s/^  address: .*/  address: 0.0.0.0:3000/' \
  -e '/^dns:/,/^[a-z]/ s/^  port: .*/  port: 53/' "$NEW/conf/AdGuardHome.yaml"
sudo chown -R 568:568 "$NEW/conf" "$NEW/work"
sudo chmod 700 "$NEW/conf" "$NEW/work"
sudo midclt call -j app.delete adguard-home '{"remove_images": false, "remove_ix_volumes": false}'
python3 scripts/truenas/reconcile-custom-apps.py --check
sudo python3 scripts/truenas/reconcile-custom-apps.py --apply \
  --expected-plan-hash <hash> --acknowledge I_ACCEPT_TRUENAS_CUSTOM_APP_RECONCILE
```

**Retour arrière :** supprimer la Custom App et réinstaller l'App du catalogue
v0.107.79 sur ses anciens volumes `config` et `work`, restés intacts.

## Étape 2 — Appliquer les réglages

Depuis la workstation, avec le compte AdGuard lu dans Vaultwarden :

```bash
read -r ADGUARD_USERNAME; read -rs ADGUARD_PASSWORD; export ADGUARD_USERNAME ADGUARD_PASSWORD
scripts/infra/terragrunt-safe.sh infrastructure/adguard init
scripts/infra/terragrunt-safe.sh infrastructure/adguard plan
scripts/infra/terragrunt-safe.sh infrastructure/adguard apply
scripts/infra/terragrunt-safe.sh infrastructure/adguard plan    # No changes
```

Le premier `apply` remplace les réglages faits dans l'interface, dont les serveurs Quad9.
Il ne touche ni aux réécritures, ni aux règles, ni aux clients : les relire avant.
Un réglage DNS, DHCP ou TLS absent du fichier revient à sa valeur par défaut.

## Étape 3 — Réception

```bash
dig +short -p 553 @172.17.0.24 example.com                       # une adresse
dig +tcp +short -p 553 @172.17.0.24 example.com                  # une adresse
dig -p 553 @172.17.0.24 dnssec-failed.org | grep status          # SERVFAIL
# Sur TrueNAS, pendant quelques requêtes : seul le port 443 doit sortir.
sudo nsenter -t "$(docker inspect -f '{{.State.Pid}}' ix-adguard-home-adguard-1)" -n \
  timeout 20 tcpdump -Q out -ni eth0 'dst port 53 or dst port 443'
```

Une requête vers `1.1.1.1:53` pour `cloudflare-dns.com` est normale : AdGuard cherche
l'adresse de son serveur. Toute autre question en clair est un échec.

## Étape 4 — Y faire passer Pi-hole

Changement séparé, **après** réception de l'étape 3, dans `apps/pihole/compose.yml` :

```yaml
FTLCONF_dns_upstreams: "172.17.0.24#553"
```

AdGuard doit être le **seul** serveur. Avec `1.1.1.1` à côté, Pi-hole choisit le plus
rapide et une partie des requêtes repart en clair. Contrepartie : si AdGuard s'arrête,
Pi-hole ne résout plus les noms publics. Les clients du R7000 ont encore la Freebox en
secours (en clair) ; les conteneurs qui interrogent Pi-hole directement n'ont rien.

## Reconstruire sans l'ancien volume

Restaurer un snapshot de `cpool/adguardhome`. Sans snapshot, écrire un `AdGuardHome.yaml`
minimal (`http.address`, `users` avec un hash bcrypt, `dns.port`, `schema_version: 34`) :
sans ce fichier, AdGuard exige root et refuse de démarrer. Puis reprendre à l'étape 2.

## Reçu

28/12/2026, conteneurs locaux, image et réglages de ce dépôt :

- démarre sans root, système de fichiers en lecture seule, 46 Mio de mémoire ;
- `apply` puis `plan` vide, y compris après redémarrage ; un secours en clair ajouté à la
  main est détecté puis retiré ;
- noms publics résolus, `dnssec-failed.org` refusé, trafic sortant vers le port 443 seulement ;
- Pi-hole épinglé, avec AdGuard comme seul serveur : noms publics résolus, nom privé inconnu
  gardé en local, plus de réponse quand AdGuard est arrêté, reprise au redémarrage.

Non testé : l'adresse `https://1.1.1.1/dns-query` (l'environnement d'essai intercepte TLS ;
`https://cloudflare-dns.com/dns-query` répondait) et la vraie configuration du NAS, jamais lue.
