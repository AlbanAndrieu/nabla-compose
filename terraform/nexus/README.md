# Nexus — dépôts gérés par OpenTofu

**État (27/11/2026) :** lots N1 (APT, 7 proxys), N2 (npm : `npm-proxy`,
`npm-local`, `npm-all`) et N3 (PyPI : `pypi-proxy`, `pypi-local`, `pypi-all`)
appliqués format par format depuis la workstation ; l'état Garage
`nexus/tfstate.json` existe et le plan final avec `["apt","npm","pypi"]` répond
`No changes`. Docker, Hugging Face et Terraform ne sont pas activés. Les 9 dépôts
Maven/NuGet créés à la main restent hors de ce module. Unité Terragrunt :
[`infrastructure/nexus`](../../infrastructure/nexus/terragrunt.hcl), état
`nexus/tfstate.json` dans Garage, cible LAN `https://nexus.int.albandrieu.com`
([apps/nexus](../../apps/nexus/README.md)).

## Ce que l'unité gère, format par format

| Interrupteur | Défaut | Ressources |
| --- | --- | --- |
| `enabled_formats` contient `apt` | **oui** | 7 proxys APT dont `apt-ubuntu-26-04` et `apt-ubuntu-26-04-security` (lot N1) |
| `enabled_formats` contient `npm` | non | `npm-proxy`, `npm-local`, groupe `npm-all` (N2) |
| `enabled_formats` contient `pypi` | non | `pypi-proxy`, `pypi-local`, groupe `pypi-all` (N3) |
| `enabled_formats` contient `docker` | non | 7 proxys de registre, `docker-internal`, groupe `docker-all` (N4) |
| `enabled_formats` contient `huggingface` / `terraform` | non | `huggingface-proxy-repo`, `terraform-proxy` |
| `manage_rbac` | non | rôles `global-*`/`docker-*`, utilisateurs `home-ops` et `albandrieu` |
| `manage_realms` | non | liste des realms actifs (remplace **toute** la liste vivante) |

« Défaut » est celui du module. L'unité
[`infrastructure/nexus`](../../infrastructure/nexus/terragrunt.hcl) fixe
`enabled_formats = ["apt", "npm", "pypi"]` depuis le 27/11 : retirer un format
de cette liste **détruit** ses dépôts.

Élargir un format à la fois : l'ajouter à `enabled_formats` dans l'unité, plan
relu, `apply`, réception côté workstation, puis le format suivant. **Un
`TF_VAR_enabled_formats` exporté l'emporte sur `inputs`** (Terragrunt n'écrase
jamais un `TF_VAR_*` existant, vérifié avec 0.95.1) : le retirer avant un plan.
Le test hors ligne [`tests/formats.tftest.hcl`](tests/formats.tftest.hcl) fige
le contrat du module (défaut = APT seul, aucun realm/rôle/utilisateur).

**Realms** : relevé admin du 27/11, `NexusAuthenticatingRealm` seul actif (ni
`NpmToken` ni `DockerToken`). Avant `manage_realms=true`, recopier la liste
vivante à l'identique dans [`system.tofu`](system.tofu) : un oubli désactive le
realm en production.

**N4 Docker (29/11, `CODED`)** : l'unité passe `enabled_formats` à
`["apt","npm","pypi","docker"]` et `manage_realms=true` ; `system.tofu` garde
`NexusAuthenticatingRealm` et ajoute **`DockerToken`** seulement. Plan relu
le 29/11 avec `nabla-opentofu` : `10 to add, 0 to change, 0 to destroy`
(7 proxies, `docker-internal`, `docker-all`, liste des realms). L'`apply` du
realm exige un compte autorisé sur `security/realms` (403 pour
`nabla-opentofu`) : le faire avec `admin` **après rotation de son mot de passe
et rangement dans Vaultwarden**, ou ajouter `nx-settings-read`/`nx-settings-update`
au rôle `nabla-opentofu`. Les clients Docker ont aussi besoin d'un hôte
privé dont `/v2/` mène à `docker-all` (routeur Traefik, reste à coder).

**Utilisateurs** : plus de 1Password ni de mot de passe généré dans l'état.
Les mots de passe viennent de Vaultwarden par
`TF_VAR_nexus_user_passwords='{"home-ops":"…","albandrieu":"…"}'` (jamais dans
Git ni affichés). Au 27/11, seuls `admin` et `anonymous` existent : si
`albandrieu` est créé à la main d'ici là, l'importer avant le premier `apply`
avec `manage_rbac=true`.

## Identifiants (Vaultwarden, jamais affichés)

Attendus par [`config/secrets/manifest.json`](../../config/secrets/manifest.json),
**présents dans Vaultwarden depuis le 27/11** :

- `nabla/prod/nexus-infrastructure` : champs `NEXUS_USERNAME`, `NEXUS_PASSWORD`
  du compte de service Nexus `nabla-opentofu` (rôle `nabla-opentofu` =
  `nx-repository-admin-*-*-*` + `nx-blobstores-read`). Il lit et écrit les
  dépôts, mais `security/users` et `security/realms` lui répondent 403 :
  `manage_realms` et `manage_rbac` exigent d'élargir ce rôle ;
- `nabla/prod/opentofu-drift-nexus` : utilisateur `nabla-opentofu-drift` du
  contrôle de drift quotidien, rôle `nabla-opentofu-read` (lecture seule),
  géré dans [`rbac-roles.tofu`](rbac-roles.tofu) depuis le 10/12 : il lit
  dépôts, rôles, utilisateurs et realms, ne modifie rien ;
- `nabla/prod/infrastructure-bootstrap` : champs `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY` de la clé Garage existante `opentofu` (bucket
  `opentofu-state` en lecture/écriture).

Les `apply` N1–N3 du 27/11 ont utilisé en mémoire le compte `admin`, avant la
création de ces champs. **À faire par le propriétaire** : changer le mot de
passe `admin`.

## Plan en lecture seule (workstation)

```bash
export BW_SESSION="$(bw unlock --raw)"   # ou ~/.local/bin/bw-unlocked
export NEXUS_USERNAME="$(bw get item nabla/prod/nexus-infrastructure | jq -r '.fields[]|select(.name=="NEXUS_USERNAME").value')"
export NEXUS_PASSWORD="$(bw get item nabla/prod/nexus-infrastructure | jq -r '.fields[]|select(.name=="NEXUS_PASSWORD").value')"
export GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID="$(bw get item nabla/prod/infrastructure-bootstrap | jq -r '.fields[]|select(.name=="AWS_ACCESS_KEY_ID").value')"
export GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY="$(bw get item nabla/prod/infrastructure-bootstrap | jq -r '.fields[]|select(.name=="AWS_SECRET_ACCESS_KEY").value')"
unset BW_SESSION
env -u TF_VAR_enabled_formats scripts/infra/terragrunt-safe.sh infrastructure/nexus plan -lock=false -detailed-exitcode -no-color
```

Attendu : `No changes` (code 0), vérifié le 27/11 avec `nabla-opentofu` sur les
13 ressources (7 APT, 3 npm, 3 PyPI). Un `destroy` sur `npm-*` ou
`pypi-*` signale un `TF_VAR_enabled_formats` encore exporté ou une régression de
l'unité. Pour un nouveau lot (N4 Docker), ajouter `-out=nexus-n4.tfplan` et
n'attendre que des créations du format ajouté, aucun
`sonatyperepo_security_realms`, `sonatyperepo_role` ni `sonatyperepo_user`.
Pour la PR, ne joindre que les adresses et la ligne `Plan:`
(`grep -E '^  # |^Plan:'`), jamais le plan binaire ni l'état.

## Apply et réception

`apply` uniquement après approbation explicite du propriétaire sur le plan
relu, unité par unité (`terragrunt-safe.sh` sauvegarde l'état Garage avant) :

```bash
scripts/infra/terragrunt-safe.sh infrastructure/nexus apply nexus-n4.tfplan
```

Réception depuis `ansible-workstation` : `mise run nexus-clients-check`
(5 sondes attendues à 200), puis le runbook client
`docs/workstation-nexus-package-cache.md` (N1 APT → N2 npm → N3 PyPI → N4 Docker).
