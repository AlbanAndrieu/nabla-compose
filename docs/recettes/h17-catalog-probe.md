# H17 — sonde du catalogue depuis FastAPI Cloud

## Item

H17 P0 ; OpenSpec `receive-catalog-v2-h17` 1.1 et 1.2.

## Déjà fait

- Exception Vercel appliquée le 19/12 (`terraform/vercel-waf/alban.tf`).
- 23/12 : `SITE_CATALOG_PROBE_KEY` posée en variable secrète dans FastAPI Cloud
  (source : Vaultwarden `nabla/prod/fastapisample`), redéploiement `success`,
  `/livez` 200. Aucune valeur affichée.

## Préconditions

Jeton d'accès Keycloak du propriétaire pour `/sickz` (401 sans jeton). SSH requis
seulement pour comparer la vue TrueNAS (1.1).

## Commandes

Présence de la variable, depuis `~/w/fastapi-sample` (noms seulement) :

```sh
.venv/bin/fastapi cloud env list | grep SITE_CATALOG_PROBE_KEY
```

Résultat de la sonde. Saisir le jeton sans l'écrire dans l'historique :

```sh
read -rs TOKEN
curl -fsS -K <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  https://fastapi-sample.fastapicloud.dev/sickz | jq '.. | objects | select(has("challenge_bypass_header"))'
unset TOKEN
```

Si la variable manque ou doit être reposée (depuis `~/w/fastapi-sample`) :

```sh
bw-session run bash -c 'bw get item nabla/prod/fastapisample | jq -rj ".fields[] | select(.name==\"SITE_CATALOG_PROBE_KEY\") | .value" | .venv/bin/fastapi cloud env set SITE_CATALOG_PROBE_KEY --value-stdin --secret'
```

## Critères d'acceptation

- `challenge_bypass_header: true` et `http_status` 401 ou 403 : le refus vient de
  l'application, 1.2 est prouvée.
- `reason: vercel_challenge` : la valeur diffère de celle de la règle Vercel.
  Comparer les sources, ne pas élargir la règle.
- 1.1 reste ouverte tant que Compose, FastAPI Cloud, TrueNAS et le Site ne sont
  pas relevés à la même révision.

## Reçu

23/12 : variable DEPLOYED ; lecture de `/sickz` NOT_RUN (jeton Keycloak absent) ;
ACCEPTED NOT_RUN.
