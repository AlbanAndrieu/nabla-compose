# Boucle roadmap du 04/12/2026 : état

Mode sprint ([skill](../../.agents/skills/nabla-roadmap-loop/SKILL.md)). La PR #495
a été fusionnée le 04/12 à 20:14Z sans les commits HAOS ; ils sont rejoués sur
`chore/roadmap-20261204`, la nouvelle PR du dépôt pour la suite de la boucle.

## Compteur

| Passe | Début | Fin | Réconciliation |
|---|---|---|---|
| 1 | 04/12 | en cours | après la passe 3 |

## Journal

| Item | Statut | Preuve |
|---|---|---|
| H19 / HAOS neuf en VM TrueNAS | DEPLOYED | `9831b1af` appliqué en réel (script adapté TrueNAS 27.0.0-RC.1) ; runtime observé depuis l'hôte le 04/12 11:30Z : VM `haos` DHCP `172.17.0.19` (ARP REACHABLE), Core HA `:8123` (aiohttp), observer `:4357` sain, `/onboarding.html` HTTP 200. Propriétaire en cours d'onboarding ; ACCEPTED (onboarding complet, sauvegardes, post-reboot, Overkiz) reste propriétaire |
| H19 / convergence catalogue : App Compose HA retirée | CODED | `apps/homeassistant/compose.yml` x-nabla `status: disabled` (App stoppée, données conservées, rollback = redémarrage) ; `catalog/services.json`, `service-topology.json`, `operator-inventory.json` régénérés ; le faux rouge Gatus `:30103` se lit désormais comme dérive intentionnelle (motif Sentry). Tests : 94 contrats catalogue + roadmap + 2 générateurs `--check` verts |
| H05 / efficacité LAN Gatus après #493 | TESTED (observation) | Gatus 65/71 up le 04/12 17:46Z. 6 down : 3 dérive Sentry volontaire (sentry, sentry-edge, sentry-clickhouse — attendu, mémoire `sentry-stopped-intentional-drift`), `home-assistant :30103` (App retirée → disabled ci-dessus), plus `mongodb` et `code-server :8443` (hors de ce lot). Aucun échec de résolution `*.int` observé |
| H05 / sondes rouges hors lot : `mongo`, `code` | CODED (corrigé) | Démarrées à tort le 04/12 ~20:15Z : le propriétaire les avait arrêtées volontairement (code-server pour économiser les ressources ; mongo ne sert qu'à Graylog, lui-même `disabled`). Arrêtées de nouveau le 04/12 ~22:10Z et déclarées `status: disabled` dans `apps/code` et `apps/mongo` (catalogue régénéré), pour que les passes suivantes ne les redémarrent plus |
| H05 / résolution interne `hello.int` | TESTED (observation) | 04/12 ~20:18Z : conteneur `gatus` `HostConfig.Dns=["172.17.0.24"]` ; Pi-hole `172.17.0.24` répond `172.17.0.24` (LAN) pour `hello.int.albandrieu.com`, DNS public `1.1.1.1` répond l'IP WAN. La sonde Gatus résout donc par la réponse interne. L'arbitrage du record public `hello.int` reste H04 (question parquée inchangée) |
| H10 / Ollama TrueNAS après #487 | DEPLOYED | App `ollama` trouvée RUNNING depuis le 22/11 16:47Z alors que `apps/ollama/compose.yml` la déclare `status: disabled` et `restart: "no"` (« never auto-start after cutover »). Consommateurs vérifiés : LiteLLM route vers la workstation `172.17.0.57`, Open WebUI `ENABLE_OLLAMA_API=false` via LiteLLM `:4000`. Arrêtée le 04/12 ~20:19Z (`app.stop`) : STOPPED, 226 Mio libérés. Rollback : `midclt call -j app.start ollama` |
| H05 / checkout TrueNAS bloqué depuis le 02/12 | DEPLOYED | Cause : gitlinks `apps/fastapi-sample` et `apps/openclaw` modifiés dans le checkout (mises à jour Sample/OpenClaw), donc le cron horaire refuse le fast-forward. 04/12 ~21:25Z : `git merge --ff-only origin/master` en `albandrieu` (un `gc --auto` concurrent a interrompu le premier essai, sans fichier root), checkout `650dcca2` → `1e2f7b4b` ; gitlinks laissés tels quels. Le prochain cron redeviendra bloqué tant que la dérive des gitlinks persiste (question parquée) |
| fastapi-sample #486 / AISEC-01 (modèle uncensored) | DEPLOYED (modèle), Sample désactivé | `huihui_ai/qwen3.5-abliterated:4b` tiré sur l'Ollama workstation ; LiteLLM redémarré sur la config `1e2f7b4b` : `/v1/models` liste `qwen-abliterated`, chat 200 (4,8 s), contrat d'outil synthétique `PASS`. Sample 1.50.0 `acb068dc` déployé (`update-fastapi-sample.sh` vert) ; route désactivée : 401 sans clé, 404 avec clé MCP valide, absente d'OpenAPI. Détail dans la roadmap FastAPI (AISEC-01, PR fastapi-sample#485) |
| AISEC-01 / secrets | DEPLOYED (secrets), route en attente de #501 | 04/12 22:30Z via `bw-session run` : `provision-model-security-eval.py --apply` a vérifié le runtime `fastapisample` identique au coffre, créé la clé virtuelle LiteLLM limitée à `qwen-abliterated`, ajouté `MODEL_SECURITY_EVAL_ACCESS_KEY` et `MODEL_SECURITY_EVAL_LITELLM_KEY` à `nabla/prod/fastapisample`, puis réinstallé le runtime (`install` OK). `app.redeploy sample` : healthy, les deux variables présentes (noms seulement). `MODEL_SECURITY_EVAL_ENABLED=true` arrive avec #501 ; recette live ensuite |
| TP-05 / graphe profils IA & smart-home | CODED | Portés depuis l'excursion #496 (commits HAOS non poussés, superflus car #498 a déjà rejoué le HAOS dans master). litellm `routesTo` repointé de l'App NAS `ollama` (disabled) vers la Resource workstation `gpu-openai-compatible-inference` ; racines de `smart-home-security` débarrassées de l'App HA retirée (H19). Previews `private-ai` et `smart-home-security` débloquées ; `deception`/`media` restent refusés à juste titre. 45 tests catalogue/profils verts |

## Questions parquées

- **Repointage de la sonde Gatus Home Assistant vers la VM HAOS** (propriétaire) :
  dépend d'une réservation DHCP / IP fixe pour `00:a0:98:54:21:f5` (actuellement
  `172.17.0.19`) et de la fin de l'onboarding ; `:8123/manifest.json` renvoie 307
  tant que HAOS n'est pas onboardé. Ne pas câbler une IP DHCP dans le monitoring
  déployé avant cette décision.
- **H05 / isolation résolution interne #493** (owner, entremêlé H04) : le seul
  endpoint Gatus par nom est `hello.int`, qui porte aussi un record public
  Cloudflare ; son « up » ne prouve pas la résolution *interne seule* via
  Pi-hole. L'arbitrage du record public `hello.int` relève de H04 (exposition
  WAN). Preuve d'isolation non concluante sans cette décision.
- **H17 / Resource catalogue HAOS** (owner, NetBox) : la VM HAOS tourne (H19)
  mais n'a pas de Resource V2. Le runbook d'inventaire physique modélise une VM
  en NetBox natif (VirtualMachine liée au Device hôte) et note la jointure
  NetBox/VM/HAOS « pas encore implémentée » (jointure OWNER NetBox NOT_RUN).
  Ne pas créer de Resource HAOS ad-hoc qui préempterait ce modèle.
- **AISEC-01** : secrets provisionnés le 04/12 ; reste la fusion de #501 par le
  propriétaire pour activer la route, puis la recette live.
- **Dérive des gitlinks du checkout TrueNAS** : résolue par décision du
  propriétaire (04/12) : chaque passe se termine par l'épinglage des sous-modules
  sur la tête de leur branche par défaut (skill mis à jour).
- Reliquats hérités (propriétaire) : rotation `LITELLM_API_KEY`, fusion de #495
  (et branches nexus/sentry débloquées), leads du run security-audit.

## Laissé aux autres sessions

- Périmètre Talos/workstation worker (sessions dédiées), VM arrêtées volontairement.
