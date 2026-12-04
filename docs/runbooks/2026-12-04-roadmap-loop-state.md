# Boucle roadmap du 04/12/2026 : état

Mode sprint ([skill](../../.agents/skills/nabla-roadmap-loop/SKILL.md)). Branche
`docs/consolider-roadmap-homelab-20261202` (PR #495). Le travail s'ajoute à la
PR ouverte du dépôt ; `9831b1af` (HAOS/TrueNAS 27) y attend le push YubiKey.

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
- Reliquats hérités (propriétaire) : rotation `LITELLM_API_KEY`, fusion de #495
  (et branches nexus/sentry débloquées), leads du run security-audit.

## Laissé aux autres sessions

- Périmètre Talos/workstation worker (sessions dédiées), VM arrêtées volontairement.
