## [0.272.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.272.0...0.272.1) (2027-01-01)


### Bug Fixes

* **deps:** rebuild catalog-producing branches after catalog changes ([#926](https://github.com/AlbanAndrieu/nabla-compose/issues/926)) ([25c0957](https://github.com/AlbanAndrieu/nabla-compose/commit/25c0957572cd76b568d4cf6dd332b72cf9caf41c))

# [0.272.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.271.0...0.272.0) (2027-01-01)


### Features

* **security:** add incident response skill and recoverable kill switch ([#925](https://github.com/AlbanAndrieu/nabla-compose/issues/925)) ([a013314](https://github.com/AlbanAndrieu/nabla-compose/commit/a0133143b7ade9cf16ffec9d9438328ff5c817c0))

# [0.271.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.270.0...0.271.0) (2027-01-01)


### Features

* **security:** expand reviewed releases for catalog V2 ([#924](https://github.com/AlbanAndrieu/nabla-compose/issues/924)) ([29c1627](https://github.com/AlbanAndrieu/nabla-compose/commit/29c1627246f5fcc0a1501f2a807ac0599bfc6d41))

# [0.270.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.269.0...0.270.0) (2026-12-31)


### Features

* **security:** OpenCVE, FreshRSS release feeds and budgeted GPT-4.1 ([#923](https://github.com/AlbanAndrieu/nabla-compose/issues/923)) ([d5bee7b](https://github.com/AlbanAndrieu/nabla-compose/commit/d5bee7b4de1da1b19e407ce4a95851601518c164))

# [0.269.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.5...0.269.0) (2026-12-31)


### Features

* **litellm:** porter le budget du coder à 250 USD et réactiver les services ([#922](https://github.com/AlbanAndrieu/nabla-compose/issues/922)) ([289776d](https://github.com/AlbanAndrieu/nabla-compose/commit/289776dddda9523f471ca556b34818afda004ba6))

## [0.268.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.4...0.268.5) (2026-12-31)


### Bug Fixes

* **test:** isolate host readiness probes and reconcile H20 ([#921](https://github.com/AlbanAndrieu/nabla-compose/issues/921)) ([df95791](https://github.com/AlbanAndrieu/nabla-compose/commit/df95791aa7328689d973ef5694daa8064f4489ba))

## [0.268.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.3...0.268.4) (2026-12-31)


### Bug Fixes

* **traefik:** charger l'extension CrowdSec depuis le disque ([#920](https://github.com/AlbanAndrieu/nabla-compose/issues/920)) ([a18596e](https://github.com/AlbanAndrieu/nabla-compose/commit/a18596e8804df42ca4c82ad82f8b4dcdafa88c13))

## [0.268.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.2...0.268.3) (2026-12-30)


### Bug Fixes

* **ctem:** bind findings evidence to import generation and reconcile roadmap ([#911](https://github.com/AlbanAndrieu/nabla-compose/issues/911)) ([d0baaa7](https://github.com/AlbanAndrieu/nabla-compose/commit/d0baaa7fc6c7555cf4a9a157baf5365133aabb01))

## [0.268.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.1...0.268.2) (2026-12-30)


### Bug Fixes

* **monitoring:** garder en pause les moniteurs des services arrêtés ([#919](https://github.com/AlbanAndrieu/nabla-compose/issues/919)) ([3be7b14](https://github.com/AlbanAndrieu/nabla-compose/commit/3be7b14a30f3a04d1aa3da1c37e7bc4cec475e65))

## [0.268.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.268.0...0.268.1) (2026-12-30)


### Bug Fixes

* **truenas:** ne plus construire FastAPI Sample sur l'hôte ([#917](https://github.com/AlbanAndrieu/nabla-compose/issues/917)) ([5435e46](https://github.com/AlbanAndrieu/nabla-compose/commit/5435e4600d53c56a086b7543688f3ffaa3e82437))

# [0.268.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.267.2...0.268.0) (2026-12-30)


### Features

* **deps:** regenerate catalog V2 after Renovate and harmonize automerge ([#914](https://github.com/AlbanAndrieu/nabla-compose/issues/914)) ([1ca8484](https://github.com/AlbanAndrieu/nabla-compose/commit/1ca84842ca373236fc1c130f3ebf43b3bbcc42a7))

## [0.267.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.267.1...0.267.2) (2026-12-29)


### Bug Fixes

* arrêter les fusions ClickHouse en boucle et réparer le scan externe ([#909](https://github.com/AlbanAndrieu/nabla-compose/issues/909)) ([54297bf](https://github.com/AlbanAndrieu/nabla-compose/commit/54297bfbec81188c40c59e557a41d21e78a1ab0d))

## [0.267.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.267.0...0.267.1) (2026-12-28)


### Bug Fixes

* **tests:** réaligner les contrats cassés sur master ([#906](https://github.com/AlbanAndrieu/nabla-compose/issues/906)) ([a37b732](https://github.com/AlbanAndrieu/nabla-compose/commit/a37b73235e6c6e6f2bcd23453c1fbb612a6fc746)), closes [#792](https://github.com/AlbanAndrieu/nabla-compose/issues/792) [#813](https://github.com/AlbanAndrieu/nabla-compose/issues/813) [#792](https://github.com/AlbanAndrieu/nabla-compose/issues/792) [#905](https://github.com/AlbanAndrieu/nabla-compose/issues/905)

# [0.267.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.266.1...0.267.0) (2026-12-28)


### Features

* **network:** DNS chiffré AdGuard et accès distant Tailscale décrits dans Git ([#905](https://github.com/AlbanAndrieu/nabla-compose/issues/905)) ([9b74c21](https://github.com/AlbanAndrieu/nabla-compose/commit/9b74c2187aee89224e1ef3ba124048985b1d0c45))

## [0.266.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.266.0...0.266.1) (2026-12-28)


### Bug Fixes

* **deps:** update dependency retire to v6.1.3 ([#813](https://github.com/AlbanAndrieu/nabla-compose/issues/813)) ([0087975](https://github.com/AlbanAndrieu/nabla-compose/commit/0087975cf9f233569826bec2c4b719d6b23f3077))

# [0.266.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.265.0...0.266.0) (2026-12-27)


### Features

* **security:** préparer le canari Amass sur Talos et le verrou de producteur commun ([#797](https://github.com/AlbanAndrieu/nabla-compose/issues/797)) ([dcdf42b](https://github.com/AlbanAndrieu/nabla-compose/commit/dcdf42b62e0711e5322ad87672a9d49f2a1bd66b))

# [0.265.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.264.3...0.265.0) (2026-12-26)


### Features

* **security:** préparer les scanners CTEM sur la workstation Talos ([#796](https://github.com/AlbanAndrieu/nabla-compose/issues/796)) ([a7c20e1](https://github.com/AlbanAndrieu/nabla-compose/commit/a7c20e12685c168ec90bbe57e3cf849f5f37e1ba))

## [0.264.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.264.2...0.264.3) (2026-12-26)


### Bug Fixes

* **security:** centralize private scan reports and verified finding receipts ([#793](https://github.com/AlbanAndrieu/nabla-compose/issues/793)) ([59a3ad2](https://github.com/AlbanAndrieu/nabla-compose/commit/59a3ad22645075717d84aa756415b6e62c38f71f))

## [0.264.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.264.1...0.264.2) (2026-12-26)


### Performance Improvements

* **renovate:** prioritize patches in bounded queue ([#795](https://github.com/AlbanAndrieu/nabla-compose/issues/795)) ([83f3bc2](https://github.com/AlbanAndrieu/nabla-compose/commit/83f3bc24b0220810336d3047d25b1b4f5ad4678f))

## [0.264.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.264.0...0.264.1) (2026-12-26)


### Performance Improvements

* **renovate:** increase bounded update throughput ([#794](https://github.com/AlbanAndrieu/nabla-compose/issues/794)) ([61a70be](https://github.com/AlbanAndrieu/nabla-compose/commit/61a70be911d450f3351d8cb4c69604d76be45a16))

# [0.264.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.263.0...0.264.0) (2026-12-25)


### Features

* **security:** harden Keycloak detection and project monitoring intent ([#792](https://github.com/AlbanAndrieu/nabla-compose/issues/792)) ([a746db8](https://github.com/AlbanAndrieu/nabla-compose/commit/a746db82092c9c3aba77d65a5b3e8f80c170f0f9))

# [0.263.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.262.1...0.263.0) (2026-12-25)


### Features

* **agents:** migrate to canonical PT-01/R2 routing pilot ([#791](https://github.com/AlbanAndrieu/nabla-compose/issues/791)) ([7f48693](https://github.com/AlbanAndrieu/nabla-compose/commit/7f486935caf7dcf3ff18ed415d4ca1214d1c1b94))

## [0.262.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.262.0...0.262.1) (2026-12-25)


### Bug Fixes

* **observability:** reconcile Keycloak monitoring with Talos ([#790](https://github.com/AlbanAndrieu/nabla-compose/issues/790)) ([d3abe01](https://github.com/AlbanAndrieu/nabla-compose/commit/d3abe01ffcc90ddfb654a89dba0a3ae1c8fde030))

# [0.262.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.261.0...0.262.0) (2026-12-24)


### Features

* **freshrss:** import a single approved feed into securitypublic ([#787](https://github.com/AlbanAndrieu/nabla-compose/issues/787)) ([6ced8dd](https://github.com/AlbanAndrieu/nabla-compose/commit/6ced8ddde15d3a1a1e0114deff3e19a16ff6407d)), closes [nabla-site-alban#422](https://github.com/nabla-site-alban/issues/422)

# [0.261.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.260.0...0.261.0) (2026-12-24)


### Features

* **litellm:** plafond openhands-pass à 20 USD et remise à zéro d'une route ([#785](https://github.com/AlbanAndrieu/nabla-compose/issues/785)) ([b81def5](https://github.com/AlbanAndrieu/nabla-compose/commit/b81def5e78e95dbe9edd05dc1b945eb14ad109dc))

# [0.260.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.259.1...0.260.0) (2026-12-24)


### Features

* **security:** activer no-new-privileges sur 36 services de plus (H04) ([#786](https://github.com/AlbanAndrieu/nabla-compose/issues/786)) ([d904fe8](https://github.com/AlbanAndrieu/nabla-compose/commit/d904fe82850e14aeeefc976ff855180bce83a83c))

## [0.259.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.259.0...0.259.1) (2026-12-24)


### Bug Fixes

* **dns:** stop forwarding Pi-hole to the stopped AdGuard Home ([#784](https://github.com/AlbanAndrieu/nabla-compose/issues/784)) ([f2e4619](https://github.com/AlbanAndrieu/nabla-compose/commit/f2e461999f4d6597a6a36c5276a48d2c58040229))

# [0.259.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.258.0...0.259.0) (2026-12-24)


### Features

* **talos:** prepare DSOMM on the workstation worker, disable AdGuard ([#783](https://github.com/AlbanAndrieu/nabla-compose/issues/783)) ([8e63afd](https://github.com/AlbanAndrieu/nabla-compose/commit/8e63afd1c5e7c85efc59cf326787bcf435cd57ea))

# [0.258.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.257.0...0.258.0) (2026-12-24)


### Features

* **agent-pass:** extension pass-triage des faits de roadmap Compose (PT-01, OpenSpec 1.3) ([#782](https://github.com/AlbanAndrieu/nabla-compose/issues/782)) ([260c619](https://github.com/AlbanAndrieu/nabla-compose/commit/260c619e9218efadbb62434af0c5a9e35734a9be))

# [0.257.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.256.0...0.257.0) (2026-12-24)


### Features

* publish RSS on Sunday and read Gatus for unprobed services ([#781](https://github.com/AlbanAndrieu/nabla-compose/issues/781)) ([4081b21](https://github.com/AlbanAndrieu/nabla-compose/commit/4081b2141df189c6f63b37893bd0058ceb3fcea0))

# [0.256.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.255.0...0.256.0) (2026-12-24)


### Features

* **talos:** préparer le pilote Docling sur taloswkws (H12) ([#780](https://github.com/AlbanAndrieu/nabla-compose/issues/780)) ([cb0531e](https://github.com/AlbanAndrieu/nabla-compose/commit/cb0531e99d8829b47e06a28d4327491dfc4b44f2))

# [0.255.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.254.0...0.255.0) (2026-12-24)


### Features

* **agent-pass:** maintenance quotidienne, accès runtime et roadmap lue sur master ([#779](https://github.com/AlbanAndrieu/nabla-compose/issues/779)) ([5f90c43](https://github.com/AlbanAndrieu/nabla-compose/commit/5f90c43eb8b82627dd07c95741e96d06902aeaf9))

# [0.254.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.253.0...0.254.0) (2026-12-24)


### Features

* **security:** activer no-new-privileges sur 62 services (H04) ([#778](https://github.com/AlbanAndrieu/nabla-compose/issues/778)) ([1b14d6e](https://github.com/AlbanAndrieu/nabla-compose/commit/1b14d6eeac549bb57afcb41d4f16929134125b26))

# [0.253.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.252.0...0.253.0) (2026-12-24)


### Features

* **security:** retirer le socket Docker de Traefik et dnsupdater (H04) ([#777](https://github.com/AlbanAndrieu/nabla-compose/issues/777)) ([435b754](https://github.com/AlbanAndrieu/nabla-compose/commit/435b7549ac4afae0e6ac074a944489d14c592d89))

# [0.252.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.251.0...0.252.0) (2026-12-24)


### Features

* **security:** lier les derniers ports et alerter sur les sondes Gatus (H04, H05) ([#776](https://github.com/AlbanAndrieu/nabla-compose/issues/776)) ([a0dc1d0](https://github.com/AlbanAndrieu/nabla-compose/commit/a0dc1d0dec8fd0539aeedf1edd30dde90696b835))

# [0.251.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.250.1...0.251.0) (2026-12-24)


### Features

* **security:** lier les ports restants de sept Apps à l'adresse LAN (H04) ([#775](https://github.com/AlbanAndrieu/nabla-compose/issues/775)) ([d4a8bba](https://github.com/AlbanAndrieu/nabla-compose/commit/d4a8bba1b515dfa029be4d65eeefc6947f9f22c5))

## [0.250.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.250.0...0.250.1) (2026-12-24)


### Bug Fixes

* **haos:** refuser les registres ambigus et les identités incohérentes (H19, H18) ([#773](https://github.com/AlbanAndrieu/nabla-compose/issues/773)) ([4f266f1](https://github.com/AlbanAndrieu/nabla-compose/commit/4f266f1dae513e3c8242815eee169c95d6349dee))

# [0.250.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.249.0...0.250.0) (2026-12-24)


### Features

* **security:** retirer aux conteneurs les secrets qu'ils ne lisent pas (H03) ([#772](https://github.com/AlbanAndrieu/nabla-compose/issues/772)) ([ee1141e](https://github.com/AlbanAndrieu/nabla-compose/commit/ee1141ed94b2d9799e716c19983d61ae0eefa853))

# [0.249.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.248.0...0.249.0) (2026-12-24)


### Features

* **security:** lier les ports publiés à l'adresse LAN (H04) ([#771](https://github.com/AlbanAndrieu/nabla-compose/issues/771)) ([83e04df](https://github.com/AlbanAndrieu/nabla-compose/commit/83e04dfd7a5f4915f2c442f0bbe081d28669d627))

# [0.248.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.247.0...0.248.0) (2026-12-24)


### Features

* **security:** vérifier l'identité du serveur PostgreSQL (H09) ([#770](https://github.com/AlbanAndrieu/nabla-compose/issues/770)) ([657449f](https://github.com/AlbanAndrieu/nabla-compose/commit/657449f19a70f6c2302a39a5aa6d88cf0c68c9db))

# [0.247.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.246.1...0.247.0) (2026-12-24)


### Features

* **access:** signaler chaque jour un accès invité échu (BB-07) ([#767](https://github.com/AlbanAndrieu/nabla-compose/issues/767)) ([3371318](https://github.com/AlbanAndrieu/nabla-compose/commit/3371318e475b33f4f46d6cb39c831475694b457c))

## [0.246.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.246.0...0.246.1) (2026-12-24)


### Bug Fixes

* **docling:** porter la mémoire à 4 Gio et limiter à une conversion à la fois ([#765](https://github.com/AlbanAndrieu/nabla-compose/issues/765)) ([aa09226](https://github.com/AlbanAndrieu/nabla-compose/commit/aa0922678448710bff686ed4620936b01ddffc23))

# [0.246.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.245.0...0.246.0) (2026-12-24)


### Features

* **observability:** signaler une alerte privée de sa source (H05) ([#769](https://github.com/AlbanAndrieu/nabla-compose/issues/769)) ([f7487a2](https://github.com/AlbanAndrieu/nabla-compose/commit/f7487a2da35f4f36395d3c1d98e0451b60711ec4))

# [0.245.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.244.0...0.245.0) (2026-12-24)


### Features

* **ops:** raccorder les derniers scripts de démarrage à la garde des profils (H10) ([#768](https://github.com/AlbanAndrieu/nabla-compose/issues/768)) ([fd0bc4b](https://github.com/AlbanAndrieu/nabla-compose/commit/fd0bc4b42ed7c4faaa3c3ac20734f7ed5240c59c))

# [0.244.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.243.1...0.244.0) (2026-12-24)


### Features

* **security:** contrat et import des preuves du Deception Lab (H04) ([#766](https://github.com/AlbanAndrieu/nabla-compose/issues/766)) ([ece3d4a](https://github.com/AlbanAndrieu/nabla-compose/commit/ece3d4a9faa0d3a1b39984fe6c7cc67969c3b084))

## [0.243.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.243.0...0.243.1) (2026-12-24)


### Bug Fixes

* **security:** fermer au LAN l'interface d'Alloy et la réception OTLP ([#763](https://github.com/AlbanAndrieu/nabla-compose/issues/763)) ([ead0996](https://github.com/AlbanAndrieu/nabla-compose/commit/ead09966871e2c8416b9fb7796557699121af2f3))

# [0.243.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.242.1...0.243.0) (2026-12-24)


### Features

* **security:** signaler un silence Alertmanager non déclaré ([#762](https://github.com/AlbanAndrieu/nabla-compose/issues/762)) ([fd73828](https://github.com/AlbanAndrieu/nabla-compose/commit/fd73828e9e9ceb8b02d84a826c068ba44c43c5ef))

## [0.242.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.242.0...0.242.1) (2026-12-23)


### Bug Fixes

* **security:** fermer au LAN les routes d'administration de Loki, Mimir et Tempo ([#761](https://github.com/AlbanAndrieu/nabla-compose/issues/761)) ([cbd7b4e](https://github.com/AlbanAndrieu/nabla-compose/commit/cbd7b4e8107959f33c531ea8a481f7bd8d0b385e))

# [0.242.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.241.0...0.242.0) (2026-12-23)


### Features

* **security:** alertes d'intrusion de la workstation (OpenSpec 3.2) ([#759](https://github.com/AlbanAndrieu/nabla-compose/issues/759)) ([20fce07](https://github.com/AlbanAndrieu/nabla-compose/commit/20fce0758b5e695ff31de5694264fd535c2efecd))

# [0.241.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.240.0...0.241.0) (2026-12-23)


### Features

* **observability:** conserver l'état des alertes Loki dans Mimir (OpenSpec 2.8) ([#757](https://github.com/AlbanAndrieu/nabla-compose/issues/757)) ([2f7bad8](https://github.com/AlbanAndrieu/nabla-compose/commit/2f7bad81f48a5171aed0d54cfa38ceddf877e158))

# [0.240.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.239.1...0.240.0) (2026-12-23)


### Features

* **litellm:** route codex, coder sur Astra et coûts au plus juste ([#756](https://github.com/AlbanAndrieu/nabla-compose/issues/756)) ([8d78d0f](https://github.com/AlbanAndrieu/nabla-compose/commit/8d78d0f111050ed81d158d15aead1f68525e807b))

## [0.239.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.239.0...0.239.1) (2026-12-23)


### Bug Fixes

* **cron:** respecter une plage de report vide et partager la connexion OpenWebUI ([#755](https://github.com/AlbanAndrieu/nabla-compose/issues/755)) ([6f5916a](https://github.com/AlbanAndrieu/nabla-compose/commit/6f5916a5f0c116f76e9f2f9c1a9df9cff25b57f4))

# [0.239.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.238.1...0.239.0) (2026-12-23)


### Features

* **access:** préparer des accès invités nominatifs à échéance ([#753](https://github.com/AlbanAndrieu/nabla-compose/issues/753)) ([371b653](https://github.com/AlbanAndrieu/nabla-compose/commit/371b6537cbd7e6d17aabd412f731d8276a971f45))

## [0.238.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.238.0...0.238.1) (2026-12-23)


### Bug Fixes

* **openhands:** résolution DNS **.cluster.local pour uv (musl) sous Cilium ([#752](https://github.com/AlbanAndrieu/nabla-compose/issues/752)) ([8e2f665](https://github.com/AlbanAndrieu/nabla-compose/commit/8e2f6651c1080cf99ba1d3cab2735baffc0384d7))

# [0.238.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.237.1...0.238.0) (2026-12-23)


### Features

* **security:** étude de couverture des intrusions et alertes Vaultwarden (OpenSpec 1.1 à 1.4, 2.9) ([#751](https://github.com/AlbanAndrieu/nabla-compose/issues/751)) ([958781d](https://github.com/AlbanAndrieu/nabla-compose/commit/958781d52da7b31fa54d29ce30923334286df518))

## [0.237.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.237.0...0.237.1) (2026-12-23)


### Bug Fixes

* **litellm:** affinité du raisonnement chiffré, jetons et erreurs des passes OpenHands ([#749](https://github.com/AlbanAndrieu/nabla-compose/issues/749)) ([27dec4e](https://github.com/AlbanAndrieu/nabla-compose/commit/27dec4e79b9e1eb3375a53c43e84f1461cbe6f2c))

# [0.237.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.236.1...0.237.0) (2026-12-23)


### Features

* **openhands:** liste blanche réseau de la devbox, worker des passes x2, secret des passes ([#747](https://github.com/AlbanAndrieu/nabla-compose/issues/747)) ([c8a2f2d](https://github.com/AlbanAndrieu/nabla-compose/commit/c8a2f2d76e07de6e48973dec8feb2b8da9fba413))

## [0.236.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.236.0...0.236.1) (2026-12-23)


### Bug Fixes

* **ci:** donner un /tmp en mémoire aux tests de règles Prometheus ([#748](https://github.com/AlbanAndrieu/nabla-compose/issues/748)) ([be09050](https://github.com/AlbanAndrieu/nabla-compose/commit/be090501d05a0310004ceb734431cdf272c4f707))

# [0.236.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.235.0...0.236.0) (2026-12-23)


### Features

* **security:** libellés obligatoires des alertes d'intrusion (OpenSpec 2.1), réception H05 ([#746](https://github.com/AlbanAndrieu/nabla-compose/issues/746)) ([fd41626](https://github.com/AlbanAndrieu/nabla-compose/commit/fd41626df5d9422f2639b967f8d8114facb90272))

# [0.235.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.234.1...0.235.0) (2026-12-23)


### Features

* **security:** contrat, règles et signal de vie des alertes d'intrusion ([#745](https://github.com/AlbanAndrieu/nabla-compose/issues/745)) ([3f6b3e8](https://github.com/AlbanAndrieu/nabla-compose/commit/3f6b3e8c3f51e809d51e5313e42dd2adc0ee84ea))

## [0.234.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.234.0...0.234.1) (2026-12-23)


### Bug Fixes

* **diagnostics:** drop the dead OpenClaw Workstation probe ([#744](https://github.com/AlbanAndrieu/nabla-compose/issues/744)) ([8d7d115](https://github.com/AlbanAndrieu/nabla-compose/commit/8d7d11589df3d5f32a0304b52c9dddea34150917))

# [0.234.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.233.0...0.234.0) (2026-12-23)


### Features

* **agent-pass:** moteur Codex par défaut, items de roadmap de tout dépôt en code ([#741](https://github.com/AlbanAndrieu/nabla-compose/issues/741)) ([83de4ae](https://github.com/AlbanAndrieu/nabla-compose/commit/83de4ae42c9fa4e8097545aabd9960891467c732))
* **agent-pass:** passes sans Claude qui livrent hors ligne, alertes Alertmanager complètes ([#742](https://github.com/AlbanAndrieu/nabla-compose/issues/742)) ([f015926](https://github.com/AlbanAndrieu/nabla-compose/commit/f0159269f3331c5da6e83a94f0055ac2d2835c47))

# [0.233.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.232.1...0.233.0) (2026-12-23)


### Features

* **agent-pass:** passes roadmap confiées à OpenHands sur Talos, sans jeton Claude ([#740](https://github.com/AlbanAndrieu/nabla-compose/issues/740)) ([8eb7fbf](https://github.com/AlbanAndrieu/nabla-compose/commit/8eb7fbfae78a5b2521ce5a1669344adf2dd4cefd))

## [0.232.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.232.0...0.232.1) (2026-12-23)


### Bug Fixes

* **truenas:** garde de profil, arrêt par vagues sans course et étude des alertes d'intrusion ([#739](https://github.com/AlbanAndrieu/nabla-compose/issues/739)) ([13a9369](https://github.com/AlbanAndrieu/nabla-compose/commit/13a9369f8edb1b69f7de389de1b2db0df0838ef6))

# [0.232.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.5...0.232.0) (2026-12-23)


### Features

* **truenas:** garde de profil sur tous les déployeurs et writer transactionnel (TP-03) ([#738](https://github.com/AlbanAndrieu/nabla-compose/issues/738)) ([ad5c702](https://github.com/AlbanAndrieu/nabla-compose/commit/ad5c7026f0b77ebe75f1b1b2251e6356478f61b3))

## [0.231.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.4...0.231.5) (2026-12-23)


### Bug Fixes

* **cron:** reporter le build de FastAPI Sample pendant la chaîne de nuit du coder ([#737](https://github.com/AlbanAndrieu/nabla-compose/issues/737)) ([2dc966a](https://github.com/AlbanAndrieu/nabla-compose/commit/2dc966adf2e4600defe44f7fd9b0e411de82afaf))

## [0.231.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.3...0.231.4) (2026-12-23)


### Bug Fixes

* **security:** runner ZAP sans suivi de liens, passes sans tour à vide ([#735](https://github.com/AlbanAndrieu/nabla-compose/issues/735)) ([58c3eff](https://github.com/AlbanAndrieu/nabla-compose/commit/58c3eff252e23bc93df843a0a59350c110840eb2))

## [0.231.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.2...0.231.3) (2026-12-23)


### Performance Improvements

* **agents:** attente de porte sans relance et contexte racine réduit ([#734](https://github.com/AlbanAndrieu/nabla-compose/issues/734)) ([51e3fe5](https://github.com/AlbanAndrieu/nabla-compose/commit/51e3fe5803767198f29bd2c551fa7c14dda38822))

## [0.231.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.1...0.231.2) (2026-12-23)


### Bug Fixes

* **agent-pass:** branche de passe, jeton du cron, lignes bornées, état vu rendu en échec ([#733](https://github.com/AlbanAndrieu/nabla-compose/issues/733)) ([f85e21b](https://github.com/AlbanAndrieu/nabla-compose/commit/f85e21b6f330de302bc3f26d3aca87d0dcee941f))

## [0.231.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.231.0...0.231.1) (2026-12-22)


### Bug Fixes

* **litellm:** chaînes de code sans repli vers un modèle local ([#732](https://github.com/AlbanAndrieu/nabla-compose/issues/732)) ([4d26dde](https://github.com/AlbanAndrieu/nabla-compose/commit/4d26dde5d603156179ad37046676354d8f4c5897))

# [0.231.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.230.0...0.231.0) (2026-12-22)


### Features

* **agent-pass:** porte shell avant passe, réservations entre sessions ([#731](https://github.com/AlbanAndrieu/nabla-compose/issues/731)) ([3d4fd9b](https://github.com/AlbanAndrieu/nabla-compose/commit/3d4fd9b84bcf83d7b073e1590c77a34e22bbe5dd)), closes [nabla-openclaw#118](https://github.com/nabla-openclaw/issues/118)

# [0.230.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.229.0...0.230.0) (2026-12-22)


### Features

* **agent:** scripted rebase and PR publication, promtool umask fix ([#730](https://github.com/AlbanAndrieu/nabla-compose/issues/730)) ([4243f75](https://github.com/AlbanAndrieu/nabla-compose/commit/4243f751700769d4f2e2acc49b52b53b1631c463))

# [0.229.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.228.0...0.229.0) (2026-12-22)


### Features

* **defectdojo:** importeur workstation tous dépôts + porte pre-push en cache ([#729](https://github.com/AlbanAndrieu/nabla-compose/issues/729)) ([801badd](https://github.com/AlbanAndrieu/nabla-compose/commit/801baddc0bd0990ac9825b1be12d85a831dd0ae9))

# [0.228.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.227.1...0.228.0) (2026-12-22)


### Features

* passes roadmap 22/12 (NetBox IoT, CI sur mise, flux RSS [#422](https://github.com/AlbanAndrieu/nabla-compose/issues/422)) ([#723](https://github.com/AlbanAndrieu/nabla-compose/issues/723)) ([d6e8048](https://github.com/AlbanAndrieu/nabla-compose/commit/d6e8048d3ed389fd1a3ee792310ab95e23c04a1a)), closes [#721](https://github.com/AlbanAndrieu/nabla-compose/issues/721) [#718](https://github.com/AlbanAndrieu/nabla-compose/issues/718) [#719](https://github.com/AlbanAndrieu/nabla-compose/issues/719) [#690](https://github.com/AlbanAndrieu/nabla-compose/issues/690) [#725](https://github.com/AlbanAndrieu/nabla-compose/issues/725) [#690](https://github.com/AlbanAndrieu/nabla-compose/issues/690) [#725](https://github.com/AlbanAndrieu/nabla-compose/issues/725)

## [0.227.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.227.0...0.227.1) (2026-12-22)


### Bug Fixes

* **defectdojo:** inbox et staging privés sous ACL NFSv4, route ZAP FastAPI ([#726](https://github.com/AlbanAndrieu/nabla-compose/issues/726)) ([85f6082](https://github.com/AlbanAndrieu/nabla-compose/commit/85f6082989c6965013e915b3fb7134669f0db99c)), closes [#689](https://github.com/AlbanAndrieu/nabla-compose/issues/689) [fastapi-sample#590](https://github.com/fastapi-sample/issues/590)

# [0.227.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.226.3...0.227.0) (2026-12-22)


### Features

* **vercel,catalog:** exempt homelab egress IP from the Vercel challenge, retire reactive-albandrieu ([#728](https://github.com/AlbanAndrieu/nabla-compose/issues/728)) ([fd82373](https://github.com/AlbanAndrieu/nabla-compose/commit/fd8237379caa989de6c08da4103e1b3722e3ca57))

## [0.226.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.226.2...0.226.3) (2026-12-22)


### Bug Fixes

* **catalog:** ignore the BIA profile of retired entities ([#727](https://github.com/AlbanAndrieu/nabla-compose/issues/727)) ([13166c1](https://github.com/AlbanAndrieu/nabla-compose/commit/13166c1c05e5584b0e8dd45149b6d22e8c70d9bb))

## [0.226.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.226.1...0.226.2) (2026-12-22)


### Bug Fixes

* **defectdojo:** rapport préparé en 0600 malgré l'ACL ZFS et noms produit/engagement transmis ([#725](https://github.com/AlbanAndrieu/nabla-compose/issues/725)) ([543bbbb](https://github.com/AlbanAndrieu/nabla-compose/commit/543bbbb867d24cd5912bb8dd4149c4b441a56da2))

## [0.226.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.226.0...0.226.1) (2026-12-22)


### Bug Fixes

* **observabilité:** reprise des passes roadmap du 21/12 (audit H05, fiches de recette) et ripgrep verrouillé par mise ([#724](https://github.com/AlbanAndrieu/nabla-compose/issues/724)) ([8661bf0](https://github.com/AlbanAndrieu/nabla-compose/commit/8661bf009f0fa6c0a580801b6aa43df36239aae7)), closes [#721](https://github.com/AlbanAndrieu/nabla-compose/issues/721) [#718](https://github.com/AlbanAndrieu/nabla-compose/issues/718) [#719](https://github.com/AlbanAndrieu/nabla-compose/issues/719)

# [0.226.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.225.1...0.226.0) (2026-12-22)


### Features

* **opensearch:** start opensearch-security by default; mcpentra RSA 4096; astra budget alert ([#722](https://github.com/AlbanAndrieu/nabla-compose/issues/722)) ([bfc76c5](https://github.com/AlbanAndrieu/nabla-compose/commit/bfc76c5e14a2b27735c5ab2938de410eb9a395f3)), closes [#720](https://github.com/AlbanAndrieu/nabla-compose/issues/720) [#721](https://github.com/AlbanAndrieu/nabla-compose/issues/721)

## [0.225.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.225.0...0.225.1) (2026-12-22)


### Bug Fixes

* **litellm:** plafond gpt-6-astra à 120 USD par semaine ([#720](https://github.com/AlbanAndrieu/nabla-compose/issues/720)) ([a5fad9c](https://github.com/AlbanAndrieu/nabla-compose/commit/a5fad9cb7eee2ba3d288e12680ef9e4e5a19ea17))

# [0.225.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.224.0...0.225.0) (2026-12-22)


### Features

* **opensearch:** read-only metrics account and active OpenSearch exporters ([#716](https://github.com/AlbanAndrieu/nabla-compose/issues/716)) ([62759e8](https://github.com/AlbanAndrieu/nabla-compose/commit/62759e8950d5db60318006bc1e8614eaef471b19))

# [0.224.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.223.0...0.224.0) (2026-12-21)


### Features

* **catalog:** declare Keycloak as a Kubernetes runtime ([#717](https://github.com/AlbanAndrieu/nabla-compose/issues/717)) ([45c7d85](https://github.com/AlbanAndrieu/nabla-compose/commit/45c7d85ec36f2aaf9cd5b3fbf2df64f2bd786baf)), closes [fastapi-sample#606](https://github.com/fastapi-sample/issues/606)

# [0.223.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.222.0...0.223.0) (2026-12-21)


### Features

* **observability:** probe the unknown services through Gatus ([#715](https://github.com/AlbanAndrieu/nabla-compose/issues/715)) ([7fa1a20](https://github.com/AlbanAndrieu/nabla-compose/commit/7fa1a2038a4284a280345a3c8f5070cdd89d500f))

# [0.222.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.221.1...0.222.0) (2026-12-21)


### Features

* **security:** validate and import private Strix DAST findings ([#714](https://github.com/AlbanAndrieu/nabla-compose/issues/714)) ([439c7df](https://github.com/AlbanAndrieu/nabla-compose/commit/439c7df063198db710dae5c73617180145ca3212))

## [0.221.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.221.0...0.221.1) (2026-12-21)


### Bug Fixes

* **truenas:** release scheduled jobs once a rebooted transaction has accepted deferred debt ([#710](https://github.com/AlbanAndrieu/nabla-compose/issues/710)) ([9740a43](https://github.com/AlbanAndrieu/nabla-compose/commit/9740a4348acdfb0a2e3ef4e19a1ccb63672d53e4))

# [0.221.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.220.0...0.221.0) (2026-12-21)


### Features

* **security:** add opt-in Strix pentest model route ([#709](https://github.com/AlbanAndrieu/nabla-compose/issues/709)) ([be1cbc7](https://github.com/AlbanAndrieu/nabla-compose/commit/be1cbc72ee1c9c7b6a7b9c795a4c37d25327e074))

# [0.220.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.219.1...0.220.0) (2026-12-20)


### Features

* **catalog:** declare endoflife.date LTS products for 16 more services ([#707](https://github.com/AlbanAndrieu/nabla-compose/issues/707)) ([d93db30](https://github.com/AlbanAndrieu/nabla-compose/commit/d93db30d2e2fe08042955252fc93790219e0185f))

## [0.219.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.219.0...0.219.1) (2026-12-20)


### Bug Fixes

* **cloudflare:** clé globale et HTTP 201 pour le provisionnement Strix ([#706](https://github.com/AlbanAndrieu/nabla-compose/issues/706)) ([7d62e95](https://github.com/AlbanAndrieu/nabla-compose/commit/7d62e954e9a239734d32f916f8b6820c65974458))

# [0.219.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.218.2...0.219.0) (2026-12-20)


### Features

* **security:** accès Cloudflare Access et Keycloak pour le pentest Strix ([#705](https://github.com/AlbanAndrieu/nabla-compose/issues/705)) ([1bc8d05](https://github.com/AlbanAndrieu/nabla-compose/commit/1bc8d05b49f89e7a2702d5cad0303cd91f449679))

## [0.218.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.218.1...0.218.2) (2026-12-20)


### Bug Fixes

* **catalog:** declare Heimdall disabled, replaced by Homarr ([#703](https://github.com/AlbanAndrieu/nabla-compose/issues/703)) ([bc95c05](https://github.com/AlbanAndrieu/nabla-compose/commit/bc95c05f4bbb5791d72e52d8656fe3a2c5435767))

## [0.218.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.218.0...0.218.1) (2026-12-20)


### Bug Fixes

* **litellm:** le provisionnement élargit le périmètre des clés de poste existantes ([#701](https://github.com/AlbanAndrieu/nabla-compose/issues/701)) ([1849586](https://github.com/AlbanAndrieu/nabla-compose/commit/184958648080871ed1760cf63d10b883b3eed1fc))

# [0.218.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.217.1...0.218.0) (2026-12-20)


### Features

* **h05:** l'audit distingue les cibles arrêtées sur décision des pannes ([#700](https://github.com/AlbanAndrieu/nabla-compose/issues/700)) ([9aca52e](https://github.com/AlbanAndrieu/nabla-compose/commit/9aca52e9e508a235dfe7fdb55a3ee8d41e30c0f9))

## [0.217.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.217.0...0.217.1) (2026-12-20)


### Bug Fixes

* **ctem:** keep Amass names found before an enumeration timeout ([#699](https://github.com/AlbanAndrieu/nabla-compose/issues/699)) ([07ed2af](https://github.com/AlbanAndrieu/nabla-compose/commit/07ed2af0909545c641371e984340113096d196e3)), closes [#698](https://github.com/AlbanAndrieu/nabla-compose/issues/698)

# [0.217.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.216.1...0.217.0) (2026-12-20)


### Features

* **litellm:** un seul périmètre pour les clés du groupe IDE, Astra compris ([#697](https://github.com/AlbanAndrieu/nabla-compose/issues/697)) ([20fd579](https://github.com/AlbanAndrieu/nabla-compose/commit/20fd579e1ffe21d4e59da3a1b6b9d2b20992f8c1))

## [0.216.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.216.0...0.216.1) (2026-12-20)


### Bug Fixes

* **ctem:** Amass active scan no longer killed at its own timeout ([#698](https://github.com/AlbanAndrieu/nabla-compose/issues/698)) ([6e64bf9](https://github.com/AlbanAndrieu/nabla-compose/commit/6e64bf9248e77e8f81fcab9bb53718b34595783c))

# [0.216.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.215.0...0.216.0) (2026-12-20)


### Features

* **litellm:** v1.114.2 comme la Workstation, délai de premier jeton et registre SpendLogs ([#696](https://github.com/AlbanAndrieu/nabla-compose/issues/696)) ([3eb3ba0](https://github.com/AlbanAndrieu/nabla-compose/commit/3eb3ba0c386eaaef4562655ff8fd382874eea646)), closes [#55735](https://github.com/AlbanAndrieu/nabla-compose/issues/55735) [#58604](https://github.com/AlbanAndrieu/nabla-compose/issues/58604)

# [0.215.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.214.0...0.215.0) (2026-12-20)


### Features

* **netbox:** MAC d'interface depuis les couples revus (H18) ([#695](https://github.com/AlbanAndrieu/nabla-compose/issues/695)) ([fb357d9](https://github.com/AlbanAndrieu/nabla-compose/commit/fb357d919c07ed0fa18b89f87d7e6871b67bffa0))

# [0.214.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.213.0...0.214.0) (2026-12-20)


### Features

* **litellm:** gpt-5.3-codex remplace Claude, sans crédit Anthropic ([#694](https://github.com/AlbanAndrieu/nabla-compose/issues/694)) ([8cd32e8](https://github.com/AlbanAndrieu/nabla-compose/commit/8cd32e815cba6ae597f1899d342b564ee9e3596e))

# [0.213.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.212.0...0.213.0) (2026-12-20)


### Features

* **openhands:** lancer une tâche par l'API avec GITHUB_TOKEN en LookupSecret ([#688](https://github.com/AlbanAndrieu/nabla-compose/issues/688)) ([ec3fcaf](https://github.com/AlbanAndrieu/nabla-compose/commit/ec3fcafc63a075db857bedab99a7671874177799)), closes [#685](https://github.com/AlbanAndrieu/nabla-compose/issues/685)

# [0.212.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.211.0...0.212.0) (2026-12-20)


### Features

* **catalog:** adresse LAN et modèle de la Freebox dans le catalogue et NetBox (H18) ([#692](https://github.com/AlbanAndrieu/nabla-compose/issues/692)) ([2f4d552](https://github.com/AlbanAndrieu/nabla-compose/commit/2f4d5522661078dbb7d4154d2a998423e5235e69))

# [0.211.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.210.0...0.211.0) (2026-12-20)


### Features

* **talos:** External Secrets Operator option B — poussée opérateur depuis Vaultwarden (H16) ([#686](https://github.com/AlbanAndrieu/nabla-compose/issues/686)) ([2460393](https://github.com/AlbanAndrieu/nabla-compose/commit/2460393112d28803d1834fcb4bf65ca285ae7d81))

# [0.210.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.209.2...0.210.0) (2026-12-20)


### Features

* **defectdojo:** id d'engagement Bababou déclaré en IaC, avec garde de dérive ([#690](https://github.com/AlbanAndrieu/nabla-compose/issues/690)) ([08291f7](https://github.com/AlbanAndrieu/nabla-compose/commit/08291f701d41c5d5e9e864863364531b20246b54))

## [0.209.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.209.1...0.209.2) (2026-12-20)


### Bug Fixes

* **cloudflare:** lecture du jeton de la devbox sans préfixes Terragrunt ([#687](https://github.com/AlbanAndrieu/nabla-compose/issues/687)) ([1f80729](https://github.com/AlbanAndrieu/nabla-compose/commit/1f80729f6d610210184b48add5f2cb60a875fdde))

## [0.209.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.209.0...0.209.1) (2026-12-20)


### Bug Fixes

* **ctem:** fichiers privés sous ACL NFSv4 héritées de TrueNAS ([#689](https://github.com/AlbanAndrieu/nabla-compose/issues/689)) ([9194798](https://github.com/AlbanAndrieu/nabla-compose/commit/91947980b5e87e05422b8b72eb8a0313cda4f03d))

# [0.209.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.208.0...0.209.0) (2026-12-20)


### Features

* **security:** cron TrueNAS quotidien OpenGrep SAST sur les quatre dépôts ([#683](https://github.com/AlbanAndrieu/nabla-compose/issues/683)) ([600a4a3](https://github.com/AlbanAndrieu/nabla-compose/commit/600a4a389b5268cc6ee6ff0479c01cfc93f0d8fe))

# [0.208.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.207.1...0.208.0) (2026-12-20)


### Features

* **cloudflare:** jeton en lecture seule de la devbox OpenClaw en OpenTofu ([#685](https://github.com/AlbanAndrieu/nabla-compose/issues/685)) ([952de11](https://github.com/AlbanAndrieu/nabla-compose/commit/952de11b4e0fd4cf28aaa26761831084fac592df)), closes [nabla-openclaw#88](https://github.com/nabla-openclaw/issues/88)

## [0.207.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.207.0...0.207.1) (2026-12-20)


### Bug Fixes

* **h19:** route Home Assistant to the HAOS VM (catalog, tunnel, Gatus) ([#675](https://github.com/AlbanAndrieu/nabla-compose/issues/675)) ([9ea3cb7](https://github.com/AlbanAndrieu/nabla-compose/commit/9ea3cb7ba4730c7a5e8bd9b89a4fa82b28218de5))

# [0.207.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.206.0...0.207.0) (2026-12-20)


### Features

* **litellm:** plafond Astra à 100 USD / 7 j ([#684](https://github.com/AlbanAndrieu/nabla-compose/issues/684)) ([8247c51](https://github.com/AlbanAndrieu/nabla-compose/commit/8247c5121e7a31acef4e9063e9236c92a1d16390))

# [0.206.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.205.0...0.206.0) (2026-12-20)


### Features

* **sentry-clickhouse,vercel-waf:** retrait de l'instance dédiée (H05), exception catalogue (H17) ([#682](https://github.com/AlbanAndrieu/nabla-compose/issues/682)) ([f4b5afa](https://github.com/AlbanAndrieu/nabla-compose/commit/f4b5afadabfbf7036334b5d1c83aa47fd21ab816)), closes [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667) [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667)

# [0.205.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.204.1...0.205.0) (2026-12-20)


### Features

* **security:** Nuclei externe sur tous les domaines, ZAP FastAPI et cadence normalisée ([#681](https://github.com/AlbanAndrieu/nabla-compose/issues/681)) ([b716db7](https://github.com/AlbanAndrieu/nabla-compose/commit/b716db765235140b62a912fafa2571108dc2737b))

## [0.204.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.204.0...0.204.1) (2026-12-19)


### Bug Fixes

* **catalog:** retire pfSense, Freebox primary router, R7000 active (architecture) ([#680](https://github.com/AlbanAndrieu/nabla-compose/issues/680)) ([8e0f76b](https://github.com/AlbanAndrieu/nabla-compose/commit/8e0f76b8df168e5f979ea68de17ae877e9fd1989))

# [0.204.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.203.1...0.204.0) (2026-12-19)


### Features

* **truenas:** collect the redacted audit snapshot for the daily FastAPI audit (H05) ([#677](https://github.com/AlbanAndrieu/nabla-compose/issues/677)) ([48e7d29](https://github.com/AlbanAndrieu/nabla-compose/commit/48e7d297e4f9a42cb48600fa66629f4ba67c8c54))

## [0.203.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.203.0...0.203.1) (2026-12-19)


### Bug Fixes

* **defectdojo:** collecte isolée par scan, artefacts expirés et import automatique approuvé ([#679](https://github.com/AlbanAndrieu/nabla-compose/issues/679)) ([faaccc6](https://github.com/AlbanAndrieu/nabla-compose/commit/faaccc670caf7e8cabf99e906982fdd2295cbf34))

# [0.203.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.202.0...0.203.0) (2026-12-19)


### Features

* **h13:** Dependency-Track FPF import, GitLab Renovate quarantine, ADR 0007 option B ([#676](https://github.com/AlbanAndrieu/nabla-compose/issues/676)) ([76230ed](https://github.com/AlbanAndrieu/nabla-compose/commit/76230edddabee24bf69e3d34d54c44912d7e0d6e))

# [0.202.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.201.0...0.202.0) (2026-12-19)


### Features

* **sentry:** ClickHouse partagé, instance dédiée retirée (H05) ([#673](https://github.com/AlbanAndrieu/nabla-compose/issues/673)) ([c65c8b6](https://github.com/AlbanAndrieu/nabla-compose/commit/c65c8b674e34a59307bb13fa981f82079ffecb46)), closes [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667) [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667)

# [0.201.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.200.1...0.201.0) (2026-12-19)


### Features

* **litellm:** relais GPT-5.4 et clés d'évaluation GPT-5.4/Astra (suite de [#670](https://github.com/AlbanAndrieu/nabla-compose/issues/670)) ([#674](https://github.com/AlbanAndrieu/nabla-compose/issues/674)) ([77baec8](https://github.com/AlbanAndrieu/nabla-compose/commit/77baec8e69d5eae56ae855b13f61864c40b02877)), closes [#668](https://github.com/AlbanAndrieu/nabla-compose/issues/668) [#672](https://github.com/AlbanAndrieu/nabla-compose/issues/672)

## [0.200.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.200.0...0.200.1) (2026-12-19)


### Bug Fixes

* **catalog:** H17 bind every TrueNAS App by its exact appId ([#672](https://github.com/AlbanAndrieu/nabla-compose/issues/672)) ([05ad27e](https://github.com/AlbanAndrieu/nabla-compose/commit/05ad27e38f83803284c0262cc62bcd5096dd58ee))

# [0.200.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.199.3...0.200.0) (2026-12-19)


### Features

* **litellm:** Astra avant gpt-4.1 dans les chaînes code du relais ([#670](https://github.com/AlbanAndrieu/nabla-compose/issues/670)) ([cf58ad8](https://github.com/AlbanAndrieu/nabla-compose/commit/cf58ad8d95175aa5de0b5a6fb658ffab7a07b911)), closes [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667) [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667)

## [0.199.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.199.2...0.199.3) (2026-12-19)


### Bug Fixes

* **truenas,cloudflare:** inotify pour Traefik, rate limit Cloudflare sur login (H04) ([#671](https://github.com/AlbanAndrieu/nabla-compose/issues/671)) ([48308b8](https://github.com/AlbanAndrieu/nabla-compose/commit/48308b89a9d1a9c58ffae46be499d3dcfe8b7d3c)), closes [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667) [#667](https://github.com/AlbanAndrieu/nabla-compose/issues/667)

## [0.199.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.199.1...0.199.2) (2026-12-19)


### Bug Fixes

* **keycloak:** H16 — sélecteur de compte Microsoft et tenant Entra explicite ([#669](https://github.com/AlbanAndrieu/nabla-compose/issues/669)) ([7ba07c4](https://github.com/AlbanAndrieu/nabla-compose/commit/7ba07c457cf5c625c4dee6da19e7c4937d82612c))

## [0.199.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.199.0...0.199.1) (2026-12-19)


### Bug Fixes

* **vercel-waf:** règle de débit Bababou appliquée sans bloc OWASP (Hobby) + clé LiteLLM BB-10 ([#665](https://github.com/AlbanAndrieu/nabla-compose/issues/665)) ([8193c7a](https://github.com/AlbanAndrieu/nabla-compose/commit/8193c7aaaf3ec9481a26f45e00051710015c1845))

# [0.199.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.198.0...0.199.0) (2026-12-19)


### Features

* **honeypot,bichon:** login via Traefik avec rate limit, route LAN bichon, roadmap du 19/12 ([#664](https://github.com/AlbanAndrieu/nabla-compose/issues/664)) ([5abf27c](https://github.com/AlbanAndrieu/nabla-compose/commit/5abf27cdf31bbab58d2d4723705a3f99835fd9c3))

# [0.198.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.197.1...0.198.0) (2026-12-19)


### Features

* **netbox,h05:** import NetBox du catalogue V2, Langfuse/ClickHouse arrêtés, preuves du 19/12 ([#663](https://github.com/AlbanAndrieu/nabla-compose/issues/663)) ([0ec8698](https://github.com/AlbanAndrieu/nabla-compose/commit/0ec86983cf02338f1751fd2dbe8de93ae8649a1f))

## [0.197.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.197.0...0.197.1) (2026-12-18)


### Bug Fixes

* **triage:** faux PR_RED sur relance annulée, test umask et H19 du 18/12 ([#662](https://github.com/AlbanAndrieu/nabla-compose/issues/662)) ([19be72f](https://github.com/AlbanAndrieu/nabla-compose/commit/19be72f0ff617c61643c75958d24d95d2d467faa))

# [0.197.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.196.0...0.197.0) (2026-12-18)


### Features

* **security:** rate SSH, TLS and PQC scans against BSI, RFC 9142 and the ANSSI 2026-12 notice ([#661](https://github.com/AlbanAndrieu/nabla-compose/issues/661)) ([ae3c3ee](https://github.com/AlbanAndrieu/nabla-compose/commit/ae3c3ee78cc2a62323dd4d706ad719a69fc63d58))

# [0.196.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.195.0...0.196.0) (2026-12-18)


### Features

* **defectdojo:** produits et engagements déclarés en code, engagement Bababou créé (check puis apply) ([#657](https://github.com/AlbanAndrieu/nabla-compose/issues/657)) ([6b70187](https://github.com/AlbanAndrieu/nabla-compose/commit/6b701872c2cc0df6fc79d15bc84ccd73b777976e))

# [0.195.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.194.1...0.195.0) (2026-12-18)


### Features

* **truenas:** enregistreur en lecture seule des rafales d'écriture de cpool (H05) ([#660](https://github.com/AlbanAndrieu/nabla-compose/issues/660)) ([a9c8acc](https://github.com/AlbanAndrieu/nabla-compose/commit/a9c8acc269e9098b016fafbd6a2ea020dcc02d53))

## [0.194.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.194.0...0.194.1) (2026-12-18)


### Bug Fixes

* **catalog:** VMs observées le 18/12 (talos, kubernetes, etcd actifs, HA sur haos) ([#658](https://github.com/AlbanAndrieu/nabla-compose/issues/658)) ([4515d85](https://github.com/AlbanAndrieu/nabla-compose/commit/4515d858addf549d952db2158cfdd37149daf1f0))

# [0.194.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.193.1...0.194.0) (2026-12-18)


### Features

* **keycloak:** clients publics nabla-site-alban et nabla-site-bababou (code + PKCE) ([#652](https://github.com/AlbanAndrieu/nabla-compose/issues/652)) ([e67a6e5](https://github.com/AlbanAndrieu/nabla-compose/commit/e67a6e5e5bc9d87e26317e217db0bc8bf338dc6d))

## [0.193.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.193.0...0.193.1) (2026-12-18)


### Bug Fixes

* **dependency-track:** OSV activé, 23 findings sur le SBOM de labo (H13) ([#656](https://github.com/AlbanAndrieu/nabla-compose/issues/656)) ([a4f67a0](https://github.com/AlbanAndrieu/nabla-compose/commit/a4f67a0a1f1be18ea5d06608e842a41f0c496777))

# [0.193.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.192.0...0.193.0) (2026-12-18)


### Features

* **openhands:** LLM gpt-4.1 et accès GitHub pour créer des PR (SF-05) ([#655](https://github.com/AlbanAndrieu/nabla-compose/issues/655)) ([b0f1071](https://github.com/AlbanAndrieu/nabla-compose/commit/b0f1071171bd842ba1954617c5a714f8667623a5))

# [0.192.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.191.0...0.192.0) (2026-12-18)


### Features

* **ctem,catalog:** clé DT limitée (H13), VMs au catalogue et HA :8123 (H19), H04/H05 du 17/12 ([#653](https://github.com/AlbanAndrieu/nabla-compose/issues/653)) ([ce576e4](https://github.com/AlbanAndrieu/nabla-compose/commit/ce576e46d189d9df2ef21ae8190ef7cca3ac1d52))

# [0.191.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.190.0...0.191.0) (2026-12-17)


### Features

* **sample:** enable Keycloak OWNER verification on TrueNAS ([#651](https://github.com/AlbanAndrieu/nabla-compose/issues/651)) ([98b8419](https://github.com/AlbanAndrieu/nabla-compose/commit/98b84191c5a49cd05d0a7cf74b94cf4e6b2c475c))

# [0.190.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.189.0...0.190.0) (2026-12-17)


### Features

* **defectdojo:** collecter Trivy et Nuclei SARIF de Bababou, retirer le bypass WAF (BB-02) ([#650](https://github.com/AlbanAndrieu/nabla-compose/issues/650)) ([7b4d3c1](https://github.com/AlbanAndrieu/nabla-compose/commit/7b4d3c192b0da1569925f236abedf73f5ffea290)), closes [#632](https://github.com/AlbanAndrieu/nabla-compose/issues/632) [#330](https://github.com/AlbanAndrieu/nabla-compose/issues/330)

# [0.189.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.188.2...0.189.0) (2026-12-17)


### Features

* **agent-pass:** jusqu'à 5 éléments par passe (AGENT_PASS_MAX_ITEMS) ([#646](https://github.com/AlbanAndrieu/nabla-compose/issues/646)) ([ee2e5ca](https://github.com/AlbanAndrieu/nabla-compose/commit/ee2e5ca7c87936bbaf5f9a9c4814c64f26c97bbe)), closes [#645](https://github.com/AlbanAndrieu/nabla-compose/issues/645) [#647](https://github.com/AlbanAndrieu/nabla-compose/issues/647) [#647](https://github.com/AlbanAndrieu/nabla-compose/issues/647)

## [0.188.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.188.1...0.188.2) (2026-12-17)


### Bug Fixes

* **keycloak:** épingler le pod sur taloscp01, cible du tunnel ([#645](https://github.com/AlbanAndrieu/nabla-compose/issues/645)) ([5c6f4d1](https://github.com/AlbanAndrieu/nabla-compose/commit/5c6f4d1a7a683fb3520b1d4664f5f67161ff2be9))

## [0.188.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.188.0...0.188.1) (2026-12-16)


### Bug Fixes

* **agent-pass:** ignorer les runs GitHub « dynamic » dans la CI master ([#644](https://github.com/AlbanAndrieu/nabla-compose/issues/644)) ([9e85eaf](https://github.com/AlbanAndrieu/nabla-compose/commit/9e85eaff55b3e131f1cd5a702ec16f1c3a0ab025))

# [0.188.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.187.1...0.188.0) (2026-12-16)


### Features

* **H17:** preuve des arrêts attendus et réconciliation du portefeuille ([#643](https://github.com/AlbanAndrieu/nabla-compose/issues/643)) ([bd9c4c1](https://github.com/AlbanAndrieu/nabla-compose/commit/bd9c4c140cd699550ddfe1a877f51c819b58390e))

## [0.187.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.187.0...0.187.1) (2026-12-16)


### Bug Fixes

* **ingress:** l'audit ignore squid, opensearch et les origines en double ([#642](https://github.com/AlbanAndrieu/nabla-compose/issues/642)) ([6997863](https://github.com/AlbanAndrieu/nabla-compose/commit/699786327d841b2979e97847b6ca0aababf01da5))

# [0.187.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.186.0...0.187.0) (2026-12-16)


### Features

* **ci:** auto-merge par défaut Renovate et sécurité Dependabot (hors Docker et majeures) ([#641](https://github.com/AlbanAndrieu/nabla-compose/issues/641)) ([80c0ad8](https://github.com/AlbanAndrieu/nabla-compose/commit/80c0ad8af9a41463b5f73a3c57fa3d64bbc0a84a))

# [0.186.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.185.2...0.186.0) (2026-12-16)


### Features

* **litellm:** couper Anthropic en retirant ANTHROPIC_API_KEY du runtime ([#638](https://github.com/AlbanAndrieu/nabla-compose/issues/638)) ([14c3046](https://github.com/AlbanAndrieu/nabla-compose/commit/14c30463bfd96c354afecb67acc0fd4077d2eca8))

## [0.185.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.185.1...0.185.2) (2026-12-16)


### Bug Fixes

* **deps:** forcer node-forge, multer, semver et tmp corrigés via overrides ([#639](https://github.com/AlbanAndrieu/nabla-compose/issues/639)) ([9b83312](https://github.com/AlbanAndrieu/nabla-compose/commit/9b83312b39d1e739c0ecb5de3b2bc60efa277441))

## [0.185.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.185.0...0.185.1) (2026-12-16)


### Bug Fixes

* **dns:** retirer l'id gitlab des imports adopt, supprimé par API ([#637](https://github.com/AlbanAndrieu/nabla-compose/issues/637)) ([8a4b20b](https://github.com/AlbanAndrieu/nabla-compose/commit/8a4b20bec6e8b3f126f1d08ff636e810772b6c53)), closes [#631](https://github.com/AlbanAndrieu/nabla-compose/issues/631)

# [0.185.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.184.0...0.185.0) (2026-12-16)


### Features

* **defectdojo:** importer les runs security-audit de la devbox comme non vérifiés ([#633](https://github.com/AlbanAndrieu/nabla-compose/issues/633)) ([915e23a](https://github.com/AlbanAndrieu/nabla-compose/commit/915e23a50aa1850ecf81f0a8539f6d3003e7ef85))

# [0.184.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.183.2...0.184.0) (2026-12-16)


### Features

* **vercel-waf:** règle bypass du scan Nuclei par en-tête secret (BB-02) ([#632](https://github.com/AlbanAndrieu/nabla-compose/issues/632)) ([814a669](https://github.com/AlbanAndrieu/nabla-compose/commit/814a669f6ac3abc832e8e476401d73fbe8145926))

## [0.183.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.183.1...0.183.2) (2026-12-15)


### Bug Fixes

* **dns:** github déjà supprimé par API, seul gitlab reste à adopter ([#631](https://github.com/AlbanAndrieu/nabla-compose/issues/631)) ([e092c2e](https://github.com/AlbanAndrieu/nabla-compose/commit/e092c2ec03c14ffe850487132a6a264c05dcf4e7))

## [0.183.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.183.0...0.183.1) (2026-12-15)


### Bug Fixes

* **dns:** retire github et gitlab, signalés par le scan de takeover ([#626](https://github.com/AlbanAndrieu/nabla-compose/issues/626)) ([2e8da74](https://github.com/AlbanAndrieu/nabla-compose/commit/2e8da748ccf560140fd5ec352c58c4bfb14b24a4))

# [0.183.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.182.4...0.183.0) (2026-12-14)


### Features

* **sample:** relay inactive service states to FastAPI Cloud (H05) ([#627](https://github.com/AlbanAndrieu/nabla-compose/issues/627)) ([ed0798d](https://github.com/AlbanAndrieu/nabla-compose/commit/ed0798dd976559aac897b9ca4d4e17f015782101))

## [0.182.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.182.3...0.182.4) (2026-12-14)


### Bug Fixes

* **pyroscope:** relever mem_limit à 768m, tué en boucle à 320m ([#624](https://github.com/AlbanAndrieu/nabla-compose/issues/624)) ([603d5b5](https://github.com/AlbanAndrieu/nabla-compose/commit/603d5b5586a8cd32db814b248d34f475b3b50b25))

## [0.182.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.182.2...0.182.3) (2026-12-14)


### Bug Fixes

* **ingress:** réintègre l'audit des routes Traefik internes sur le catalogue V2 ([#625](https://github.com/AlbanAndrieu/nabla-compose/issues/625)) ([aace25d](https://github.com/AlbanAndrieu/nabla-compose/commit/aace25d22d10b961bcde78d61f88c3fed817f0cc))

## [0.182.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.182.1...0.182.2) (2026-12-14)


### Bug Fixes

* **reboot:** délais versionnés, redémarrage borné des unhealthy, chaîne de hotfix ([#623](https://github.com/AlbanAndrieu/nabla-compose/issues/623)) ([416ff4e](https://github.com/AlbanAndrieu/nabla-compose/commit/416ff4e4ed3b2b1a7fdfeb9c3860c17848ec527f))

## [0.182.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.182.0...0.182.1) (2026-12-14)


### Bug Fixes

* **truenas:** enseignements de l'upgrade TrueNAS 27.0.0 (reboot, reprise, santé, gardes) ([#621](https://github.com/AlbanAndrieu/nabla-compose/issues/621)) ([21c2368](https://github.com/AlbanAndrieu/nabla-compose/commit/21c23687354f6699437d4726c2b357f58288de70)), closes [#617](https://github.com/AlbanAndrieu/nabla-compose/issues/617) [#617](https://github.com/AlbanAndrieu/nabla-compose/issues/617)

# [0.182.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.181.0...0.182.0) (2026-12-14)


### Features

* **sast:** derive private finding mapping from reconciled import evidence ([#619](https://github.com/AlbanAndrieu/nabla-compose/issues/619)) ([84999c6](https://github.com/AlbanAndrieu/nabla-compose/commit/84999c64d4b9fa0810ece0171d412b65d121aff0))

# [0.181.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.180.4...0.181.0) (2026-12-14)


### Features

* **security:** immediate crypto hardening and PQC readiness (H13) ([#617](https://github.com/AlbanAndrieu/nabla-compose/issues/617)) ([9329066](https://github.com/AlbanAndrieu/nabla-compose/commit/932906635b0dd020b73a49bee65c7844efd699ae))

## [0.180.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.180.3...0.180.4) (2026-12-13)


### Bug Fixes

* **reboot:** preflight disque/réseau et topologie complète avant l'upgrade TrueNAS 27 ([#614](https://github.com/AlbanAndrieu/nabla-compose/issues/614)) ([1b28119](https://github.com/AlbanAndrieu/nabla-compose/commit/1b28119055c4e568572cd866a7393c49c824330e))

## [0.180.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.180.2...0.180.3) (2026-12-13)


### Bug Fixes

* **ctem:** share SARIF run validation and document CodeQL admission gates ([#609](https://github.com/AlbanAndrieu/nabla-compose/issues/609)) ([7220946](https://github.com/AlbanAndrieu/nabla-compose/commit/72209463109db8a6ab388d63fc2f48bc98033987))

## [0.180.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.180.1...0.180.2) (2026-12-13)


### Bug Fixes

* **renovate:** preset de vulnérabilité valide et Renovate 45 ([#613](https://github.com/AlbanAndrieu/nabla-compose/issues/613)) ([d931b8c](https://github.com/AlbanAndrieu/nabla-compose/commit/d931b8c98147e5f023b2b49fdda2b30febd9bb1f)), closes [#605](https://github.com/AlbanAndrieu/nabla-compose/issues/605) [#611](https://github.com/AlbanAndrieu/nabla-compose/issues/611)

## [0.180.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.180.0...0.180.1) (2026-12-13)


### Bug Fixes

* **renovate:** run with a short-lived GitHub App token instead of a missing PAT ([#605](https://github.com/AlbanAndrieu/nabla-compose/issues/605)) ([58d3037](https://github.com/AlbanAndrieu/nabla-compose/commit/58d30371ddd14cd8b759324c467c133d11e4578c))

# [0.180.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.179.1...0.180.0) (2026-12-13)


### Features

* **H13:** CLI commune offline, SARIF, HTTP et import DefectDojo ([#603](https://github.com/AlbanAndrieu/nabla-compose/issues/603)) ([6086275](https://github.com/AlbanAndrieu/nabla-compose/commit/60862754a5ffa5050e20cabc88151a323df199f6))

## [0.179.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.179.0...0.179.1) (2026-12-13)


### Bug Fixes

* **ctem:** share native image validation and reconcile Bababou workflow ([#600](https://github.com/AlbanAndrieu/nabla-compose/issues/600)) ([8187e79](https://github.com/AlbanAndrieu/nabla-compose/commit/8187e791cce6af40ce3651928db355023ff025eb))

# [0.179.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.178.0...0.179.0) (2026-12-13)


### Features

* **keycloak:** add the fastapi-sample browser client to the nabla realm ([#601](https://github.com/AlbanAndrieu/nabla-compose/issues/601)) ([e715c77](https://github.com/AlbanAndrieu/nabla-compose/commit/e715c7736d3e7080a92eaaa9824920177b185c26)), closes [fastapi-sample#538](https://github.com/fastapi-sample/issues/538)

# [0.178.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.177.2...0.178.0) (2026-12-13)


### Features

* **catalog:** project Compose images and proven LTS products into catalog V2 ([#598](https://github.com/AlbanAndrieu/nabla-compose/issues/598)) ([f528d84](https://github.com/AlbanAndrieu/nabla-compose/commit/f528d844c8e49175f61bf393500f9e5d80c34213))

## [0.177.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.177.1...0.177.2) (2026-12-13)


### Bug Fixes

* **cloudflare:** drop the shared monitor token from the /api Access app ([#596](https://github.com/AlbanAndrieu/nabla-compose/issues/596)) ([f20e601](https://github.com/AlbanAndrieu/nabla-compose/commit/f20e6018577f84c4681f6d31b919539cacf58999))

## [0.177.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.177.0...0.177.1) (2026-12-13)


### Bug Fixes

* **catalog:** declare owner-stopped TrueNAS Apps as disabled ([#597](https://github.com/AlbanAndrieu/nabla-compose/issues/597)) ([b223cc9](https://github.com/AlbanAndrieu/nabla-compose/commit/b223cc90e94ed2f2889e6fe2227d48351b5fc2ee)), closes [#498](https://github.com/AlbanAndrieu/nabla-compose/issues/498) [#501](https://github.com/AlbanAndrieu/nabla-compose/issues/501)

# [0.177.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.176.2...0.177.0) (2026-12-13)


### Features

* **ntopng:** alertes via syslog → Loki → Apprise, provenance H17 ([#595](https://github.com/AlbanAndrieu/nabla-compose/issues/595)) ([a1659fe](https://github.com/AlbanAndrieu/nabla-compose/commit/a1659fed5a2c79c880e3809777e77494a75b8216))

## [0.176.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.176.1...0.176.2) (2026-12-13)


### Bug Fixes

* **agents:** ramener AGENTS.md sous la limite de 110 lignes ([#592](https://github.com/AlbanAndrieu/nabla-compose/issues/592)) ([49c1126](https://github.com/AlbanAndrieu/nabla-compose/commit/49c11262a05b41daca5d2750ac64039c3d1f7b68))

## [0.176.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.176.0...0.176.1) (2026-12-13)


### Bug Fixes

* **ctem:** validate PQC target coverage and TLS evidence bundles ([#591](https://github.com/AlbanAndrieu/nabla-compose/issues/591)) ([ea53855](https://github.com/AlbanAndrieu/nabla-compose/commit/ea53855ae693b4d89035f0d69e546463e40c586a))

# [0.176.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.175.1...0.176.0) (2026-12-12)


### Features

* **catalog:** monitor taloswkws and attach it to the workstation ([#587](https://github.com/AlbanAndrieu/nabla-compose/issues/587)) ([7dae2a2](https://github.com/AlbanAndrieu/nabla-compose/commit/7dae2a259e1d67853ed89ff3fd871fbbe7dbce8e))

## [0.175.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.175.0...0.175.1) (2026-12-12)


### Bug Fixes

* **litellm:** v1.112.2 entrypoint and pinned digest before redeploy ([#586](https://github.com/AlbanAndrieu/nabla-compose/issues/586)) ([274364b](https://github.com/AlbanAndrieu/nabla-compose/commit/274364bc35954c4b8fdbeefa8a3f4bf020819929)), closes [#576](https://github.com/AlbanAndrieu/nabla-compose/issues/576)

# [0.175.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.174.1...0.175.0) (2026-12-12)


### Features

* **github:** let repository admins bypass Protect master on PR merge ([#588](https://github.com/AlbanAndrieu/nabla-compose/issues/588)) ([04d9d8d](https://github.com/AlbanAndrieu/nabla-compose/commit/04d9d8d15483beddcf47b28996e67e564a5a93c3))

## [0.174.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.174.0...0.174.1) (2026-12-12)


### Bug Fixes

* **agent-pass:** let a fresh branch without diff reach the roadmap ([#585](https://github.com/AlbanAndrieu/nabla-compose/issues/585)) ([6fb277f](https://github.com/AlbanAndrieu/nabla-compose/commit/6fb277fdcbb1e7ff239cfe5b19a5848cb9359e53))

# [0.174.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.173.0...0.174.0) (2026-12-12)


### Features

* **h05:** single notification path contract and common-goals OSS review ([#584](https://github.com/AlbanAndrieu/nabla-compose/issues/584)) ([ef55a44](https://github.com/AlbanAndrieu/nabla-compose/commit/ef55a441a878b6c634d4a155838c4ba7aff1e5fa))

# [0.173.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.172.4...0.173.0) (2026-12-11)


### Features

* **ctem:** establish shared HTTP preflight vectors and guard Access redirects ([#583](https://github.com/AlbanAndrieu/nabla-compose/issues/583)) ([edf9ec8](https://github.com/AlbanAndrieu/nabla-compose/commit/edf9ec8d340b10b8bf478a752b2997796ed29204))

## [0.172.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.172.3...0.172.4) (2026-12-11)


### Bug Fixes

* **sast:** bind native fix receipts to individual findings ([#580](https://github.com/AlbanAndrieu/nabla-compose/issues/580)) ([15a8924](https://github.com/AlbanAndrieu/nabla-compose/commit/15a8924b67cec33aaece2626f5fd7c6e2c1d4e13))

## [0.172.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.172.2...0.172.3) (2026-12-11)


### Bug Fixes

* **r7000:** say how to fix a group-readable reservation inventory ([#578](https://github.com/AlbanAndrieu/nabla-compose/issues/578)) ([78325e9](https://github.com/AlbanAndrieu/nabla-compose/commit/78325e99e86190ac16868b32b605bf36d5426b87))

## [0.172.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.172.1...0.172.2) (2026-12-11)


### Bug Fixes

* **ctem:** keep testssl reports that end with ambiguous results ([#579](https://github.com/AlbanAndrieu/nabla-compose/issues/579)) ([10a3d29](https://github.com/AlbanAndrieu/nabla-compose/commit/10a3d2947912883c86f8245e367854e07cffc289))

## [0.172.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.172.0...0.172.1) (2026-12-11)


### Bug Fixes

* **ctem:** report every TLS target and treat Access-gated origins as closed ([#577](https://github.com/AlbanAndrieu/nabla-compose/issues/577)) ([bde928d](https://github.com/AlbanAndrieu/nabla-compose/commit/bde928da2afa9438857a1a991dcb6645dd6c565d))

# [0.172.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.171.1...0.172.0) (2026-12-11)


### Features

* **litellm:** external-LLM kill switch and alerts on every budget ([#576](https://github.com/AlbanAndrieu/nabla-compose/issues/576)) ([33e9ccb](https://github.com/AlbanAndrieu/nabla-compose/commit/33e9ccb4b3d19161edfdff5870c063009c9694d8))

## [0.171.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.171.0...0.171.1) (2026-12-11)


### Bug Fixes

* **defectdojo:** force 0600 on staged reports under inherited NFSv4 ACLs ([#575](https://github.com/AlbanAndrieu/nabla-compose/issues/575)) ([3961eb1](https://github.com/AlbanAndrieu/nabla-compose/commit/3961eb1359b7dd86c4882f14b30e972548db95d2))

# [0.171.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.170.0...0.171.0) (2026-12-11)


### Features

* **network:** check private LAN DHCP reservations alongside Talos ([#574](https://github.com/AlbanAndrieu/nabla-compose/issues/574)) ([200301b](https://github.com/AlbanAndrieu/nabla-compose/commit/200301bb8a283ca6052124b4f66544e57f0b1d20))

# [0.170.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.169.2...0.170.0) (2026-12-11)


### Features

* **ctem:** WAN port sweep, retire.js, dangling CNAMEs and pqcscan ([#571](https://github.com/AlbanAndrieu/nabla-compose/issues/571)) ([62489d4](https://github.com/AlbanAndrieu/nabla-compose/commit/62489d4186e10138d281bc8de63785f3c4c68c45))

## [0.169.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.169.1...0.169.2) (2026-12-11)


### Bug Fixes

* **hourly-sync:** Nexus drift reader can read RBAC/realms, clearer emoji reports ([#569](https://github.com/AlbanAndrieu/nabla-compose/issues/569)) ([464ca2e](https://github.com/AlbanAndrieu/nabla-compose/commit/464ca2eb5ff3aafc7f555f1f0c90cbb921e27e21))

## [0.169.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.169.0...0.169.1) (2026-12-11)


### Bug Fixes

* **agent-pass-triage:** keep full gh output so large PR lists parse ([#570](https://github.com/AlbanAndrieu/nabla-compose/issues/570)) ([3e591b7](https://github.com/AlbanAndrieu/nabla-compose/commit/3e591b7dd060c6ece7773d09205d3fe0600ead8b))

# [0.169.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.168.0...0.169.0) (2026-12-11)


### Features

* **access:** shared ZAP DAST service token and dast-truenas environment ([#568](https://github.com/AlbanAndrieu/nabla-compose/issues/568)) ([becc96e](https://github.com/AlbanAndrieu/nabla-compose/commit/becc96e45f30dcd82207f01605de95162b7f54e6))

# [0.168.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.167.1...0.168.0) (2026-12-11)


### Features

* **openhands:** Agent Canvas 1.51.0 and agent-server 1.67.0, H11 survey of 10/12 ([#567](https://github.com/AlbanAndrieu/nabla-compose/issues/567)) ([e2d48eb](https://github.com/AlbanAndrieu/nabla-compose/commit/e2d48ebc5d551c34ffedbb82d731ed065aeeb3a5))

## [0.167.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.167.0...0.167.1) (2026-12-11)


### Bug Fixes

* **h17:** capture the Site receipt from an owner browser file ([#566](https://github.com/AlbanAndrieu/nabla-compose/issues/566)) ([69af571](https://github.com/AlbanAndrieu/nabla-compose/commit/69af57163210ad432d857dca5bc4948140efc61f))

# [0.167.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.166.0...0.167.0) (2026-12-11)


### Features

* **ctem:** prepare private Traefik scan evidence projection ([#565](https://github.com/AlbanAndrieu/nabla-compose/issues/565)) ([4903811](https://github.com/AlbanAndrieu/nabla-compose/commit/490381154c944e069d188285bd5641c298445428))

# [0.166.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.165.0...0.166.0) (2026-12-10)


### Features

* **ctem:** offline private Traefik scan-log projection ([#564](https://github.com/AlbanAndrieu/nabla-compose/issues/564)) ([6be33a4](https://github.com/AlbanAndrieu/nabla-compose/commit/6be33a40082662f3ad8bc6a436b086d30a43654d))

# [0.165.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.164.0...0.165.0) (2026-12-10)


### Features

* **ctem:** offline WAF log correlation for attributable external scans ([#562](https://github.com/AlbanAndrieu/nabla-compose/issues/562)) ([af4d325](https://github.com/AlbanAndrieu/nabla-compose/commit/af4d3254014ab43a6b2122ac2edbec17904dd21e))

# [0.164.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.163.0...0.164.0) (2026-12-10)


### Features

* **security:** prepare OASM capacity from existing Prometheus exports ([#563](https://github.com/AlbanAndrieu/nabla-compose/issues/563)) ([2f40974](https://github.com/AlbanAndrieu/nabla-compose/commit/2f40974685a8ac7ff424716dce382e95fc18edda))

# [0.163.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.162.0...0.163.0) (2026-12-09)


### Bug Fixes

* **talos:** read-only node network check, no secret-bearing diff ([#561](https://github.com/AlbanAndrieu/nabla-compose/issues/561)) ([9d59f03](https://github.com/AlbanAndrieu/nabla-compose/commit/9d59f03eaad5330cbd5a61388ad0bc671bb3f6d7))


### Features

* **security:** H13 private SAST / SARIF and resource-aware CTEM pilots ([#559](https://github.com/AlbanAndrieu/nabla-compose/issues/559)) ([6ff6004](https://github.com/AlbanAndrieu/nabla-compose/commit/6ff6004378c19538f54d8831346c42fdf409412a)), closes [#307](https://github.com/AlbanAndrieu/nabla-compose/issues/307)

# [0.162.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.7...0.162.0) (2026-12-09)


### Features

* **observability:** Loki alerts, Grafana datasources and taloswkws as a regular worker ([#560](https://github.com/AlbanAndrieu/nabla-compose/issues/560)) ([cb5af96](https://github.com/AlbanAndrieu/nabla-compose/commit/cb5af96656ec739a2575a0c9d2e1bf80a662b18b))

## [0.161.7](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.6...0.161.7) (2026-12-08)


### Bug Fixes

* **security:** retry transient DNS in the public mail audit (fixes flaky External attack surface INCOMPLETE) ([#558](https://github.com/AlbanAndrieu/nabla-compose/issues/558)) ([18666f6](https://github.com/AlbanAndrieu/nabla-compose/commit/18666f61150c76fc34b92122e43c33036b077eea))

## [0.161.6](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.5...0.161.6) (2026-12-08)


### Bug Fixes

* **n8n:** correct the secret manifest and compose runtime contract ([#552](https://github.com/AlbanAndrieu/nabla-compose/issues/552)) ([912165e](https://github.com/AlbanAndrieu/nabla-compose/commit/912165ed2ad27bd54ce4771864789bfa03263934))

## [0.161.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.4...0.161.5) (2026-12-08)


### Bug Fixes

* **cron:** move the submodules a TrueNAS pull changed ([#556](https://github.com/AlbanAndrieu/nabla-compose/issues/556)) ([8df1317](https://github.com/AlbanAndrieu/nabla-compose/commit/8df1317152ef96b4926a495555119a0124961a67))

## [0.161.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.3...0.161.4) (2026-12-08)


### Bug Fixes

* **freshrss:** report permanently redirected feeds instead of re-importing them ([#555](https://github.com/AlbanAndrieu/nabla-compose/issues/555)) ([28d2e48](https://github.com/AlbanAndrieu/nabla-compose/commit/28d2e4834fa99f0fa171e1f4d63e27039044418e))

## [0.161.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.2...0.161.3) (2026-12-07)


### Bug Fixes

* **talos:** R7000 DHCP reservation check and Traefik login in Vaultwarden ([#554](https://github.com/AlbanAndrieu/nabla-compose/issues/554)) ([002b511](https://github.com/AlbanAndrieu/nabla-compose/commit/002b5111c01a998646e5a1a40e00d8af19ba3179))

## [0.161.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.1...0.161.2) (2026-12-07)


### Bug Fixes

* **agent-pass-triage:** resolve mise-shim gate PATH (+ scope PR-coordination check to cloud) ([#557](https://github.com/AlbanAndrieu/nabla-compose/issues/557)) ([66f5254](https://github.com/AlbanAndrieu/nabla-compose/commit/66f5254032858560e9ef242a658a791fa08cca8b))

## [0.161.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.161.0...0.161.1) (2026-12-07)


### Bug Fixes

* **cloudflare:** give the fastapi-sample /api Access app the host app policies ([#553](https://github.com/AlbanAndrieu/nabla-compose/issues/553)) ([dc921fb](https://github.com/AlbanAndrieu/nabla-compose/commit/dc921fbdb595a841b6174ce84b1f4292003642ff))

# [0.161.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.160.1...0.161.0) (2026-12-07)


### Features

* **kubara:** enable Loki/Alloy and metrics-server in the Talos candidate ([#551](https://github.com/AlbanAndrieu/nabla-compose/issues/551)) ([8c24b78](https://github.com/AlbanAndrieu/nabla-compose/commit/8c24b787ca1433f4d37ea88164ac85a323fd657c))

## [0.160.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.160.0...0.160.1) (2026-12-07)


### Bug Fixes

* **security:** MTA-STS follow-ups missed by the [#546](https://github.com/AlbanAndrieu/nabla-compose/issues/546) squash (token, encrypted state backup, DKIM selectors) ([#550](https://github.com/AlbanAndrieu/nabla-compose/issues/550)) ([378a514](https://github.com/AlbanAndrieu/nabla-compose/commit/378a5145eea6022104985a6b4370407994a2bf77))

# [0.160.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.159.0...0.160.0) (2026-12-07)


### Features

* **openhands:** accès openhands.int, clé LiteLLM et worker Workstation taloswkws ([#548](https://github.com/AlbanAndrieu/nabla-compose/issues/548)) ([64e4516](https://github.com/AlbanAndrieu/nabla-compose/commit/64e4516baf45de06cb51b357f80119743f815bce))

# [0.159.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.158.2...0.159.0) (2026-12-07)


### Features

* **openhands:** pilote OpenHands sur Talos, workers TrueNAS, worker Workstation nocloud (H11/SF-05) ([#545](https://github.com/AlbanAndrieu/nabla-compose/issues/545)) ([70ddeaa](https://github.com/AlbanAndrieu/nabla-compose/commit/70ddeaa71638c367688917b25add0055a54cf236)), closes [64/#65](https://github.com/AlbanAndrieu/nabla-compose/issues/65) [nabla-openclaw#64](https://github.com/nabla-openclaw/issues/64) [#65](https://github.com/AlbanAndrieu/nabla-compose/issues/65) [#65](https://github.com/AlbanAndrieu/nabla-compose/issues/65) [#541](https://github.com/AlbanAndrieu/nabla-compose/issues/541) [#541](https://github.com/AlbanAndrieu/nabla-compose/issues/541)

## [0.158.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.158.1...0.158.2) (2026-12-07)


### Bug Fixes

* **freshrss:** declare the final URLs of three permanently redirected feeds ([#547](https://github.com/AlbanAndrieu/nabla-compose/issues/547)) ([b7f44da](https://github.com/AlbanAndrieu/nabla-compose/commit/b7f44dac63bcd64da7babb26d8e67b3687009e87))

## [0.158.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.158.0...0.158.1) (2026-12-07)


### Bug Fixes

* **cloudflare:** serve the MTA-STS policy past Access Default-Deny and Browser Integrity Check ([#546](https://github.com/AlbanAndrieu/nabla-compose/issues/546)) ([fef991b](https://github.com/AlbanAndrieu/nabla-compose/commit/fef991b1f89537d0a37cceabfe96785aa94d83de))

# [0.158.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.157.1...0.158.0) (2026-12-07)


### Features

* **security:** CRYPTO-02 consolidate private CI, LAN and WAN assurance ([#544](https://github.com/AlbanAndrieu/nabla-compose/issues/544)) ([108c22e](https://github.com/AlbanAndrieu/nabla-compose/commit/108c22ea428bb6b6089a3235c95f4d878d84c22c))

## [0.157.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.157.0...0.157.1) (2026-12-07)


### Bug Fixes

* **deps:** unblock Dependabot security updates (drop unused vercel and grapher, bump bw/ansible-core/filelock) ([#541](https://github.com/AlbanAndrieu/nabla-compose/issues/541)) ([939b84a](https://github.com/AlbanAndrieu/nabla-compose/commit/939b84a280d686cb6e8de027fed81c66980e1970))

# [0.157.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.156.2...0.157.0) (2026-12-07)


### Features

* **security:** extend crypto inventory and opt-in enforcement profiles ([#542](https://github.com/AlbanAndrieu/nabla-compose/issues/542)) ([14f9b5b](https://github.com/AlbanAndrieu/nabla-compose/commit/14f9b5b340eca2b503d58a6e1eee4daaf12ef860))

## [0.156.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.156.1...0.156.2) (2026-12-07)


### Bug Fixes

* **freshrss:** keep digests only, disable the per-article Slack webhook ([#539](https://github.com/AlbanAndrieu/nabla-compose/issues/539)) ([9d55ef9](https://github.com/AlbanAndrieu/nabla-compose/commit/9d55ef97068749e678f5da1f049c2e3832f70284))

## [0.156.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.156.0...0.156.1) (2026-12-06)


### Bug Fixes

* **defectdojo:** accept Trivy multi-branch FixedVersion in the compose handoff ([#538](https://github.com/AlbanAndrieu/nabla-compose/issues/538)) ([f44e02a](https://github.com/AlbanAndrieu/nabla-compose/commit/f44e02a4f08a4738d81523cb32f35f15c0a5c126))

# [0.156.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.155.0...0.156.0) (2026-12-06)


### Features

* **azure:** Sentinel rules for the Keycloak Entra broker ([#536](https://github.com/AlbanAndrieu/nabla-compose/issues/536)) ([df07268](https://github.com/AlbanAndrieu/nabla-compose/commit/df07268482b2c5684fc468f6bc1819f50202fecf))

# [0.155.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.154.3...0.155.0) (2026-12-06)


### Features

* **azure:** Sentinel pilot with Entra log export and budget alerts ([#535](https://github.com/AlbanAndrieu/nabla-compose/issues/535)) ([bb0b718](https://github.com/AlbanAndrieu/nabla-compose/commit/bb0b7183346076303e39148611eb664139fe2715))

## [0.154.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.154.2...0.154.3) (2026-12-05)


### Bug Fixes

* **keycloak:** declare the owner's Entra federated identity ([#534](https://github.com/AlbanAndrieu/nabla-compose/issues/534)) ([db1888a](https://github.com/AlbanAndrieu/nabla-compose/commit/db1888adcfbbc99102852d7393c57564837b8d11))

## [0.154.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.154.1...0.154.2) (2026-12-05)


### Bug Fixes

* **litellm:** widen app keys even when they hold an undeclared model ([#533](https://github.com/AlbanAndrieu/nabla-compose/issues/533)) ([a2869f8](https://github.com/AlbanAndrieu/nabla-compose/commit/a2869f8d69327e510edf0de64040680edc2e3531)), closes [#487](https://github.com/AlbanAndrieu/nabla-compose/issues/487) [#487](https://github.com/AlbanAndrieu/nabla-compose/issues/487)

## [0.154.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.154.0...0.154.1) (2026-12-05)


### Bug Fixes

* **gatus:** stop ports and addresses being read as HTTP 401/403 denials ([#531](https://github.com/AlbanAndrieu/nabla-compose/issues/531)) ([2a74911](https://github.com/AlbanAndrieu/nabla-compose/commit/2a749118f43a6f8882dd2f7c219dc804379db1d4))

# [0.154.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.153.0...0.154.0) (2026-12-05)


### Features

* **factory:** vérifier le chart OpenHands et préparer son stockage local ([#529](https://github.com/AlbanAndrieu/nabla-compose/issues/529)) ([005cba4](https://github.com/AlbanAndrieu/nabla-compose/commit/005cba482afc1da641eecc4ce91603c02109f511))

# [0.153.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.152.0...0.153.0) (2026-12-05)


### Features

* **agent:** deterministic roadmap pass triage across GPT, Codex and Claude ([#516](https://github.com/AlbanAndrieu/nabla-compose/issues/516)) ([7346944](https://github.com/AlbanAndrieu/nabla-compose/commit/7346944b80dc24342d87faf029fc2ed3a04e97a5))

# [0.152.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.151.0...0.152.0) (2026-12-05)


### Features

* **litellm:** per-use-case routing — chatbot moderation, legal group, fastapi skills ([#520](https://github.com/AlbanAndrieu/nabla-compose/issues/520)) ([6b54319](https://github.com/AlbanAndrieu/nabla-compose/commit/6b543191b77b8a4589dc4db2d8306a84c92261b6))

# [0.151.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.150.1...0.151.0) (2026-12-05)


### Features

* **model-eval:** budgeted eval keys for gpt-5.3-codex and Claude Opus 5.5 ([#519](https://github.com/AlbanAndrieu/nabla-compose/issues/519)) ([67856d1](https://github.com/AlbanAndrieu/nabla-compose/commit/67856d1dac29d4550b33342c38f47ffac6aa3490))

## [0.150.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.150.0...0.150.1) (2026-12-05)


### Bug Fixes

* **keycloak:** GitHub IdP end to end — OAuth Apps inventory and egress to the IdPs ([#517](https://github.com/AlbanAndrieu/nabla-compose/issues/517)) ([c9e86fd](https://github.com/AlbanAndrieu/nabla-compose/commit/c9e86fd2eb36dc8578cfb377ae3d8a6db92eaa00)), closes [hi#entropy](https://github.com/hi/issues/entropy)

# [0.150.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.149.0...0.150.0) (2026-12-05)


### Features

* **prometheus:** catalogue-driven metric and alert relevance ([#518](https://github.com/AlbanAndrieu/nabla-compose/issues/518)) ([61e2e94](https://github.com/AlbanAndrieu/nabla-compose/commit/61e2e94d929ce38856970e002a30bf2584e98ffe))

# [0.149.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.148.2...0.149.0) (2026-12-05)


### Features

* **litellm:** name the Bonsai routes bonsai and price Claude ([#514](https://github.com/AlbanAndrieu/nabla-compose/issues/514)) ([9d63c8b](https://github.com/AlbanAndrieu/nabla-compose/commit/9d63c8b3d6e79668a6f0b172ae44e4037852bd3b))

## [0.148.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.148.1...0.148.2) (2026-12-05)


### Bug Fixes

* **litellm:** points de cache Anthropic pour claude-sonnet-5-5 ([#515](https://github.com/AlbanAndrieu/nabla-compose/issues/515)) ([9643567](https://github.com/AlbanAndrieu/nabla-compose/commit/964356703c10b3dbbc9f85cdd73fdb80f3b0dbb0))

## [0.148.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.148.0...0.148.1) (2026-12-05)


### Bug Fixes

* **deps:** unblock dependabot ansible resolution ([#513](https://github.com/AlbanAndrieu/nabla-compose/issues/513)) ([bdcd47c](https://github.com/AlbanAndrieu/nabla-compose/commit/bdcd47cc3e31d504ff3f1cd0b1e36ac6bb2ef3e0))

# [0.148.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.147.2...0.148.0) (2026-12-05)


### Features

* **keycloak:** realm nabla as code on Talos + Entra broker app ([#509](https://github.com/AlbanAndrieu/nabla-compose/issues/509)) ([bb862c6](https://github.com/AlbanAndrieu/nabla-compose/commit/bb862c6b8e664bb4310785716a49fceb3ce64b74))

## [0.147.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.147.1...0.147.2) (2026-12-05)


### Bug Fixes

* **litellm:** plafond hebdo de claude-sonnet-5-5 porté à 50 USD ([#511](https://github.com/AlbanAndrieu/nabla-compose/issues/511)) ([0ce3fc8](https://github.com/AlbanAndrieu/nabla-compose/commit/0ce3fc88323abdd81dd97843667b2d25caa72104))

## [0.147.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.147.0...0.147.1) (2026-12-05)


### Bug Fixes

* **site-support:** keep only the pre_call judge on the support chat ([#510](https://github.com/AlbanAndrieu/nabla-compose/issues/510)) ([537cc28](https://github.com/AlbanAndrieu/nabla-compose/commit/537cc282fcf5913e105adf2aea5d1f4795b5e349))

# [0.147.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.146.0...0.147.0) (2026-12-05)


### Features

* **litellm:** GPT-4.1 judge guardrails for model evaluation ([#508](https://github.com/AlbanAndrieu/nabla-compose/issues/508)) ([d5cb6ac](https://github.com/AlbanAndrieu/nabla-compose/commit/d5cb6aca7c31f0444cf8d1b0e10c4140c4bfd460))

# [0.146.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.145.0...0.146.0) (2026-12-05)


### Features

* **catalog:** FreshRSS 24/7 for the RSS chain + roadmap pass-1 acceptance ([#507](https://github.com/AlbanAndrieu/nabla-compose/issues/507)) ([8557f48](https://github.com/AlbanAndrieu/nabla-compose/commit/8557f48ba55120348149621e1e831444ec5c6289)), closes [#503](https://github.com/AlbanAndrieu/nabla-compose/issues/503)

# [0.145.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.144.1...0.145.0) (2026-12-05)


### Features

* **litellm:** provision the unpaid AISEC-02/03 evaluation keys ([#506](https://github.com/AlbanAndrieu/nabla-compose/issues/506)) ([ea55cce](https://github.com/AlbanAndrieu/nabla-compose/commit/ea55cce7837c221084ecc7077b18c75ab05746f5)), closes [fastapi-sample#492](https://github.com/fastapi-sample/issues/492)

## [0.144.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.144.0...0.144.1) (2026-12-05)


### Bug Fixes

* **litellm:** plafonds hebdo des routes de code et alertes de budget des clés ([#504](https://github.com/AlbanAndrieu/nabla-compose/issues/504)) ([46fbf12](https://github.com/AlbanAndrieu/nabla-compose/commit/46fbf125d1e6a7f4e0e128b595ba37c6c43b1527))

# [0.144.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.143.1...0.144.0) (2026-12-04)


### Features

* **mcp:** read-only Entra ID / Microsoft Graph MCP (Lokka) as App mcpentra ([#497](https://github.com/AlbanAndrieu/nabla-compose/issues/497)) ([181f152](https://github.com/AlbanAndrieu/nabla-compose/commit/181f152ae9423b3ea8b5e38a37ff5599d544bf0d))

## [0.143.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.143.0...0.143.1) (2026-12-04)


### Bug Fixes

* **litellm:** coding models on the Nabla OpenAI keys for the OpenClaw devbox ([#500](https://github.com/AlbanAndrieu/nabla-compose/issues/500)) ([e356284](https://github.com/AlbanAndrieu/nabla-compose/commit/e356284965f7842830b70f4ae293ccc5325f7f3e))

# [0.143.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.142.0...0.143.0) (2026-12-04)


### Features

* **ai:** shared Open WebUI private presets and isolated model evaluator ([#496](https://github.com/AlbanAndrieu/nabla-compose/issues/496)) ([e0f1a51](https://github.com/AlbanAndrieu/nabla-compose/commit/e0f1a51627d3d7ea88e38caeeae5844c5458873f))

# [0.142.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.141.2...0.142.0) (2026-12-02)


### Features

* **keycloak:** run the pre-optimized image from GHCR ([#494](https://github.com/AlbanAndrieu/nabla-compose/issues/494)) ([0ee1751](https://github.com/AlbanAndrieu/nabla-compose/commit/0ee175123f7663bec14a7db1f2bb9e0cfd29d535))

## [0.141.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.141.1...0.141.2) (2026-12-02)


### Bug Fixes

* **gatus:** résoudre par Pi-hole, pas par le relais R7000 ([#493](https://github.com/AlbanAndrieu/nabla-compose/issues/493)) ([ae64725](https://github.com/AlbanAndrieu/nabla-compose/commit/ae6472547fb8e5f6cc6afff3861bf82f82fa3f96))

## [0.141.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.141.0...0.141.1) (2026-12-02)


### Bug Fixes

* **truenas:** space night-window App starts; record H21 RSS state ([#492](https://github.com/AlbanAndrieu/nabla-compose/issues/492)) ([4426f6d](https://github.com/AlbanAndrieu/nabla-compose/commit/4426f6db291b236022eacb2f245984fcd1ec816c))

# [0.141.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.140.1...0.141.0) (2026-11-30)


### Features

* **h13:** bind private cryptographic scan receipts to Backstage V2 ([#491](https://github.com/AlbanAndrieu/nabla-compose/issues/491)) ([b3e864b](https://github.com/AlbanAndrieu/nabla-compose/commit/b3e864b6b16ec4d4c785acb3131376df5af6c92a))

## [0.140.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.140.0...0.140.1) (2026-11-30)


### Bug Fixes

* **gatus:** resolve through the LAN relay only ([#490](https://github.com/AlbanAndrieu/nabla-compose/issues/490)) ([da87217](https://github.com/AlbanAndrieu/nabla-compose/commit/da87217d607642c4bb1febacf2cedccd97bd90e7))

# [0.140.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.139.0...0.140.0) (2026-11-30)


### Features

* **talos:** workstation libvirt worker module (disabled by default) ([#489](https://github.com/AlbanAndrieu/nabla-compose/issues/489)) ([30f22cd](https://github.com/AlbanAndrieu/nabla-compose/commit/30f22cd034e3ca0aa0a221681fad8358c4535c59))

# [0.139.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.138.1...0.139.0) (2026-11-30)


### Features

* **truenas:** move Ollama inference to workstation and plan Devbox offload ([#487](https://github.com/AlbanAndrieu/nabla-compose/issues/487)) ([1be5808](https://github.com/AlbanAndrieu/nabla-compose/commit/1be58087f0e238804fd0842971b135f02b04e457))

## [0.138.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.138.0...0.138.1) (2026-11-30)


### Bug Fixes

* **cron:** publish RSS only inside the FreshRSS night window ([#488](https://github.com/AlbanAndrieu/nabla-compose/issues/488)) ([2869c67](https://github.com/AlbanAndrieu/nabla-compose/commit/2869c67cc5e40c5744d334fcbb64cad349b02d95))

# [0.138.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.137.0...0.138.0) (2026-11-30)


### Features

* **security:** start H13 cryptographic inventory and PQC audit ([#485](https://github.com/AlbanAndrieu/nabla-compose/issues/485)) ([bd4f79e](https://github.com/AlbanAndrieu/nabla-compose/commit/bd4f79efa7e71d6b7c99d95b37d0a42e420ce53e))

# [0.137.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.136.2...0.137.0) (2026-11-30)


### Features

* **truenas:** preserve idle RAM and budget workstation offloads ([#483](https://github.com/AlbanAndrieu/nabla-compose/issues/483)) ([4f98469](https://github.com/AlbanAndrieu/nabla-compose/commit/4f98469f2aa10e021b257dfb6bee809d1eb4709d))

## [0.136.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.136.1...0.136.2) (2026-11-29)


### Bug Fixes

* **h05:** make Gatus evidence freshness and denial fail closed ([#482](https://github.com/AlbanAndrieu/nabla-compose/issues/482)) ([2f7a2dc](https://github.com/AlbanAndrieu/nabla-compose/commit/2f7a2dc4d1e3a90d7bbfec2c2e3743f147023fe7))

## [0.136.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.136.0...0.136.1) (2026-11-29)


### Bug Fixes

* **h13:** require DefectDojo Test receipts for FastAPI Trivy imports ([#481](https://github.com/AlbanAndrieu/nabla-compose/issues/481)) ([e5a25a9](https://github.com/AlbanAndrieu/nabla-compose/commit/e5a25a99179240a5aa08c701f75310629cdd524c))

# [0.136.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.135.2...0.136.0) (2026-11-29)


### Features

* **catalog:** migrer Keycloak vers Talos/k8s, dimensionner cp01, prévoir un nœud workstation ([#479](https://github.com/AlbanAndrieu/nabla-compose/issues/479)) ([ae7de27](https://github.com/AlbanAndrieu/nabla-compose/commit/ae7de27a881f2c28b3f18f9d2a05d4b3dd92a1a2))

## [0.135.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.135.1...0.135.2) (2026-11-29)


### Bug Fixes

* **catalog:** mark the eleven stopped TrueNAS Apps disabled ([#478](https://github.com/AlbanAndrieu/nabla-compose/issues/478)) ([ff87f5c](https://github.com/AlbanAndrieu/nabla-compose/commit/ff87f5cb6d3e866db346ea820bc5eadb25814e30))

## [0.135.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.135.0...0.135.1) (2026-11-29)


### Bug Fixes

* **ntopng:** InfluxDB bootstrap 404 and keyed abuse.ch lists ([#477](https://github.com/AlbanAndrieu/nabla-compose/issues/477)) ([36c3e5a](https://github.com/AlbanAndrieu/nabla-compose/commit/36c3e5a6be1689721a527f6cc79960d615e26b02))

# [0.135.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.134.0...0.135.0) (2026-11-29)


### Features

* **freshrss:** configuration utilisateur déclarative (extensions, abonnements) ([#475](https://github.com/AlbanAndrieu/nabla-compose/issues/475)) ([20909f9](https://github.com/AlbanAndrieu/nabla-compose/commit/20909f91adc2f6ba133d291a952ec0771afe76f2))

# [0.134.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.133.0...0.134.0) (2026-11-29)


### Features

* **killswitch:** disarm par signature FIDO2 (clés SSH-sk), sans toucher à l'OTP slot 2 ([#473](https://github.com/AlbanAndrieu/nabla-compose/issues/473)) ([7f82b6e](https://github.com/AlbanAndrieu/nabla-compose/commit/7f82b6ea4bffcd5ebc377ba973f7329f3bff4df2)), closes [#472](https://github.com/AlbanAndrieu/nabla-compose/issues/472)

# [0.133.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.132.0...0.133.0) (2026-11-29)


### Features

* **ntopng:** InfluxDB history, Slack alerts and R7000 DHCP range ([#474](https://github.com/AlbanAndrieu/nabla-compose/issues/474)) ([d99ed03](https://github.com/AlbanAndrieu/nabla-compose/commit/d99ed03fb35521b3b40c8d3e80960debe51e8f14))

# [0.132.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.131.0...0.132.0) (2026-11-29)


### Features

* **observability:** Suricata rotation, dashboard, Loki alerts, ntopng exporter ([#471](https://github.com/AlbanAndrieu/nabla-compose/issues/471)) ([7f61240](https://github.com/AlbanAndrieu/nabla-compose/commit/7f61240a39572b3eeae46c913cd17684e30e117d))

# [0.131.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.130.1...0.131.0) (2026-11-29)


### Features

* **killswitch:** wire live _execute dispatch with mocked tests ([#472](https://github.com/AlbanAndrieu/nabla-compose/issues/472)) ([7a7f4bc](https://github.com/AlbanAndrieu/nabla-compose/commit/7a7f4bc4315571010bbd90f5bc5e50b560f0f86b))

## [0.130.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.130.0...0.130.1) (2026-11-29)


### Bug Fixes

* **freshrss:** renvoyer tout le bloc de valeurs de l'App avec TRUSTED_PROXY ([#467](https://github.com/AlbanAndrieu/nabla-compose/issues/467)) ([4bdd725](https://github.com/AlbanAndrieu/nabla-compose/commit/4bdd72546ab39b7bfea0661a9d9bc46bc99cba28))

# [0.130.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.129.0...0.130.0) (2026-11-29)


### Features

* **talos:** single control-plane node with memory ballooning ([#469](https://github.com/AlbanAndrieu/nabla-compose/issues/469)) ([d604b34](https://github.com/AlbanAndrieu/nabla-compose/commit/d604b349262f51251ecdaf8da3055b53ac2bb245))

# [0.129.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.128.0...0.129.0) (2026-11-29)


### Features

* **killswitch:** rebase dry-run panic plan onto current master ([#468](https://github.com/AlbanAndrieu/nabla-compose/issues/468)) ([4c24964](https://github.com/AlbanAndrieu/nabla-compose/commit/4c24964bb04370aaba0fb184c6b1e7e868ff7a15))

# [0.128.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.127.0...0.128.0) (2026-11-29)


### Features

* **defectdojo:** workstation-host producer and Nexus DockerToken realm ([#470](https://github.com/AlbanAndrieu/nabla-compose/issues/470)) ([c715df5](https://github.com/AlbanAndrieu/nabla-compose/commit/c715df542d195c77fefb1d72cdc771b569401397))

# [0.127.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.126.2...0.127.0) (2026-11-29)


### Features

* **apprise:** wire private FastAPI Slack notifications and unattended refresh ([#466](https://github.com/AlbanAndrieu/nabla-compose/issues/466)) ([24480ad](https://github.com/AlbanAndrieu/nabla-compose/commit/24480adccca325e819afb3007a7d18ff159c3c95)), closes [#463](https://github.com/AlbanAndrieu/nabla-compose/issues/463) [#461](https://github.com/AlbanAndrieu/nabla-compose/issues/461)

## [0.126.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.126.1...0.126.2) (2026-11-29)


### Bug Fixes

* **catalog:** publication RSS horaire et sonde ou lifecycle pour les services non confirmés ([#465](https://github.com/AlbanAndrieu/nabla-compose/issues/465)) ([9adbed4](https://github.com/AlbanAndrieu/nabla-compose/commit/9adbed4c04473194bccfca2b5312faf676bc4ff6)), closes [#464](https://github.com/AlbanAndrieu/nabla-compose/issues/464) [nabla-site-alban#221](https://github.com/nabla-site-alban/issues/221)

## [0.126.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.126.0...0.126.1) (2026-11-29)


### Bug Fixes

* **catalog:** honeypot label, OpenArchiver retired and Speedtest/Apprise guide ([#464](https://github.com/AlbanAndrieu/nabla-compose/issues/464)) ([75ffe0d](https://github.com/AlbanAndrieu/nabla-compose/commit/75ffe0dba37c8fa7d1635dbbe0104c82e68e57ec))

# [0.126.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.125.1...0.126.0) (2026-11-29)


### Features

* **ctem:** consolider les preuves de scans GitHub, TrueNAS et DefectDojo ([#463](https://github.com/AlbanAndrieu/nabla-compose/issues/463)) ([4301b88](https://github.com/AlbanAndrieu/nabla-compose/commit/4301b88eb087572cab7823e16656aa54f7279a41))

## [0.125.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.125.0...0.125.1) (2026-11-29)


### Bug Fixes

* **support:** restaurer les citations du prompt site-support (v8) ([#461](https://github.com/AlbanAndrieu/nabla-compose/issues/461)) ([264185d](https://github.com/AlbanAndrieu/nabla-compose/commit/264185d33ee81099c6af8e0b86ed8f512de2071b)), closes [#455](https://github.com/AlbanAndrieu/nabla-compose/issues/455) [#341](https://github.com/AlbanAndrieu/nabla-compose/issues/341)

# [0.125.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.124.1...0.125.0) (2026-11-28)


### Features

* **ntopng,talos:** ntopng piloté par code, Talos à l'arrêt par défaut ([#462](https://github.com/AlbanAndrieu/nabla-compose/issues/462)) ([fb86d0a](https://github.com/AlbanAndrieu/nabla-compose/commit/fb86d0a9d7dfb91f3f4b9690dfafa84405538035)), closes [#450](https://github.com/AlbanAndrieu/nabla-compose/issues/450) [#455](https://github.com/AlbanAndrieu/nabla-compose/issues/455)

## [0.124.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.124.0...0.124.1) (2026-11-28)


### Bug Fixes

* **truenas:** réconcilier les plafonds mémoire à partir des pics cgroup ([#459](https://github.com/AlbanAndrieu/nabla-compose/issues/459)) ([bdedae8](https://github.com/AlbanAndrieu/nabla-compose/commit/bdedae8b9f221c2d03a62cfbec3f76659449c6b7))

# [0.124.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.123.0...0.124.0) (2026-11-28)


### Features

* **ctem:** DefectDojo per-run import receipts and opt-in live Test verification ([#458](https://github.com/AlbanAndrieu/nabla-compose/issues/458)) ([09d83b9](https://github.com/AlbanAndrieu/nabla-compose/commit/09d83b91063065f09a1f518e19c529e0a950c922))

# [0.123.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.122.1...0.123.0) (2026-11-28)


### Features

* **talos:** Kubara MetalLB L2 pilot, dual Traefik verified TLS and Cilium review ([#456](https://github.com/AlbanAndrieu/nabla-compose/issues/456)) ([af4b1e0](https://github.com/AlbanAndrieu/nabla-compose/commit/af4b1e0845e9e62e4a2e39df85492177c2658348))

## [0.122.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.122.0...0.122.1) (2026-11-28)


### Bug Fixes

* **homelab:** memory right-sizing and support bot budget/WAF controls ([#455](https://github.com/AlbanAndrieu/nabla-compose/issues/455)) ([47c36f1](https://github.com/AlbanAndrieu/nabla-compose/commit/47c36f164979f2dd21297bdb8f891ff5c46c2934))

# [0.122.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.121.2...0.122.0) (2026-11-28)


### Features

* **ctem:** reconcile private DefectDojo import evidence and retire stale WAN scan target ([#457](https://github.com/AlbanAndrieu/nabla-compose/issues/457)) ([e17ec84](https://github.com/AlbanAndrieu/nabla-compose/commit/e17ec84ed5fd3fc8a2a7343d904874915486aaab))

## [0.121.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.121.1...0.121.2) (2026-11-28)


### Bug Fixes

* **nexus,snapshots:** pin Nexus formats, report doubled snapshot classes, roadmap pass 28/11 ([#454](https://github.com/AlbanAndrieu/nabla-compose/issues/454)) ([221d1a2](https://github.com/AlbanAndrieu/nabla-compose/commit/221d1a2ef8b81b9edfd44e9450e48a03850252bd)), closes [#450](https://github.com/AlbanAndrieu/nabla-compose/issues/450)

## [0.121.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.121.0...0.121.1) (2026-11-28)


### Bug Fixes

* **vercel-waf:** Hobby-safe rate limit, OWASP entitlement gate and read-only preflight ([#450](https://github.com/AlbanAndrieu/nabla-compose/issues/450)) ([b0b2c79](https://github.com/AlbanAndrieu/nabla-compose/commit/b0b2c7935a0ab7589e299f68b0defd771f8aec9f))

# [0.121.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.120.0...0.121.0) (2026-11-27)


### Features

* **security:** consolidated read-only GitHub control evidence report ([#452](https://github.com/AlbanAndrieu/nabla-compose/issues/452)) ([c87f2d7](https://github.com/AlbanAndrieu/nabla-compose/commit/c87f2d7af50e602d8fa6fdb00155c89b0429bf5f))

# [0.120.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.119.0...0.120.0) (2026-11-27)


### Features

* OpenClaw coder budget, site-support model, disk temperature guard, Dependency-Track probes ([#453](https://github.com/AlbanAndrieu/nabla-compose/issues/453)) ([04ce655](https://github.com/AlbanAndrieu/nabla-compose/commit/04ce65509157c927b05a4aa258325547fc453323)), closes [#339](https://github.com/AlbanAndrieu/nabla-compose/issues/339)

# [0.119.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.118.0...0.119.0) (2026-11-27)


### Features

* **defectdojo:** opt-in private native ZAP XML with endpoint evidence ([#451](https://github.com/AlbanAndrieu/nabla-compose/issues/451)) ([d66e313](https://github.com/AlbanAndrieu/nabla-compose/commit/d66e313ae35a7a64ce1ccea6f8da3cd88b9071fb)), closes [#446](https://github.com/AlbanAndrieu/nabla-compose/issues/446)

# [0.118.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.117.0...0.118.0) (2026-11-23)


### Features

* **honeypot:** robots.txt for the Suspicious signal, plan the cloudflaretokens lockdown ([#448](https://github.com/AlbanAndrieu/nabla-compose/issues/448)) ([1ee5926](https://github.com/AlbanAndrieu/nabla-compose/commit/1ee592691d2c4a71844504b63231be4a3f3920f1))

# [0.117.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.116.0...0.117.0) (2026-11-23)


### Features

* **litellm:** passerelle MCP Homarr et Grafana, App grafana-observability ([#444](https://github.com/AlbanAndrieu/nabla-compose/issues/444)) ([05c4c3a](https://github.com/AlbanAndrieu/nabla-compose/commit/05c4c3a037368e17cdd14a2665feb667d621140b))

# [0.116.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.115.2...0.116.0) (2026-11-23)


### Features

* **azure:** Defender Foundational CSPM Free guard and subscription audit ([#445](https://github.com/AlbanAndrieu/nabla-compose/issues/445)) ([69eddf2](https://github.com/AlbanAndrieu/nabla-compose/commit/69eddf203a8c6ace3bcb44b806fe93c8e8c1c41f))

## [0.115.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.115.1...0.115.2) (2026-11-23)


### Bug Fixes

* **cloudflare:** Managed headers Write, DMARC en quarantaine, SPF -all et DKIM de bababou.com ([#447](https://github.com/AlbanAndrieu/nabla-compose/issues/447)) ([6f0c2bf](https://github.com/AlbanAndrieu/nabla-compose/commit/6f0c2bfa47a5fa41a94ac0b70d5313b0b5cfdfb2))

## [0.115.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.115.0...0.115.1) (2026-11-22)


### Bug Fixes

* **sample:** APP_DOMAIN is fastapi-sample.albandrieu.com ([#443](https://github.com/AlbanAndrieu/nabla-compose/issues/443)) ([0ae657d](https://github.com/AlbanAndrieu/nabla-compose/commit/0ae657d001262de9e05b1ba4dc18a59561d1885c))

# [0.115.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.114.0...0.115.0) (2026-11-22)


### Features

* **skills:** add Azure compliance and Entra skills ([#442](https://github.com/AlbanAndrieu/nabla-compose/issues/442)) ([8da3617](https://github.com/AlbanAndrieu/nabla-compose/commit/8da3617690ed321967245572439bd8d3ce6a87a4))

# [0.114.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.113.0...0.114.0) (2026-11-22)


### Features

* **secrets:** declare the FastAPI Sample CrowdSec observer bouncer key ([#441](https://github.com/AlbanAndrieu/nabla-compose/issues/441)) ([a70f4b9](https://github.com/AlbanAndrieu/nabla-compose/commit/a70f4b9d546cc03275babfa4bea6e9b42cad0d65))

# [0.113.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.112.1...0.113.0) (2026-11-22)


### Features

* **h16:** Entra Nabla OIDC Terraform bootstrap, YubiKey, and PostgreSQL POC ([#439](https://github.com/AlbanAndrieu/nabla-compose/issues/439)) ([8010c01](https://github.com/AlbanAndrieu/nabla-compose/commit/8010c01f7c58c1a86053c82448e0596278226885))

## [0.112.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.112.0...0.112.1) (2026-11-22)


### Bug Fixes

* **nexus:** keep the CI route on Traefik, shield tunnel DNS ([#440](https://github.com/AlbanAndrieu/nabla-compose/issues/440)) ([22e037c](https://github.com/AlbanAndrieu/nabla-compose/commit/22e037cf48fd9663d2fefe04f5cf1600eea5f794))

# [0.112.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.111.0...0.112.0) (2026-11-22)


### Features

* **nexus:** APT security proxy, nexus.int on the LAN and CI route through Traefik + CrowdSec ([#438](https://github.com/AlbanAndrieu/nabla-compose/issues/438)) ([06be263](https://github.com/AlbanAndrieu/nabla-compose/commit/06be263b07ad97e4096a639ea334addd2892c5c2)), closes [#432](https://github.com/AlbanAndrieu/nabla-compose/issues/432) [#436](https://github.com/AlbanAndrieu/nabla-compose/issues/436) [#436](https://github.com/AlbanAndrieu/nabla-compose/issues/436) [#436](https://github.com/AlbanAndrieu/nabla-compose/issues/436) [#437](https://github.com/AlbanAndrieu/nabla-compose/issues/437) [#437](https://github.com/AlbanAndrieu/nabla-compose/issues/437)

# [0.111.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.110.0...0.111.0) (2026-11-22)


### Features

* **ctem:** compare active vantages and export redacted web summaries ([#436](https://github.com/AlbanAndrieu/nabla-compose/issues/436)) ([fefeea1](https://github.com/AlbanAndrieu/nabla-compose/commit/fefeea1b9a2fb7d87d7535cb5b3283a7f260d636))

# [0.110.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.109.0...0.110.0) (2026-11-21)


### Features

* **edge:** prepare FastAPI TrueNAS Traefik/CrowdSec canary with reversible Tunnel switch ([#432](https://github.com/AlbanAndrieu/nabla-compose/issues/432)) ([c3877e1](https://github.com/AlbanAndrieu/nabla-compose/commit/c3877e1160e11bdc8b7841ac917d0fad02306e13)), closes [#431](https://github.com/AlbanAndrieu/nabla-compose/issues/431)

# [0.109.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.108.0...0.109.0) (2026-11-21)


### Features

* **vercel-waf:** enforce SQLi/XSS/RCE and public rate limiting via Terraform ([#433](https://github.com/AlbanAndrieu/nabla-compose/issues/433)) ([a5e5f99](https://github.com/AlbanAndrieu/nabla-compose/commit/a5e5f99f906ec8315de2e103c187f6fa2d001fe0))

# [0.108.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.5...0.108.0) (2026-11-21)


### Features

* **ctem:** active Amass with shared PostgreSQL, existing TrueNAS Cron and private findings ([#431](https://github.com/AlbanAndrieu/nabla-compose/issues/431)) ([130bf81](https://github.com/AlbanAndrieu/nabla-compose/commit/130bf81787ffd0dfded8ceb36e7cab0d085f9d35))

## [0.107.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.4...0.107.5) (2026-11-21)


### Bug Fixes

* **cron:** gate the FastAPI Sample update on public FastAPI Cloud routes ([#430](https://github.com/AlbanAndrieu/nabla-compose/issues/430)) ([5b34ef8](https://github.com/AlbanAndrieu/nabla-compose/commit/5b34ef8ffffe82630838717f8bc4edbab28f9978)), closes [#447](https://github.com/AlbanAndrieu/nabla-compose/issues/447) [#447](https://github.com/AlbanAndrieu/nabla-compose/issues/447) [#38](https://github.com/AlbanAndrieu/nabla-compose/issues/38) [#452](https://github.com/AlbanAndrieu/nabla-compose/issues/452) [#336](https://github.com/AlbanAndrieu/nabla-compose/issues/336)

## [0.107.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.3...0.107.4) (2026-11-20)


### Bug Fixes

* **infra:** force path-style S3 in the state backup guard ([#429](https://github.com/AlbanAndrieu/nabla-compose/issues/429)) ([0e20c96](https://github.com/AlbanAndrieu/nabla-compose/commit/0e20c966a9af6b8a551173ae71c84b2d915adfe7))

## [0.107.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.2...0.107.3) (2026-11-20)


### Bug Fixes

* **network:** syslog workstation, Freebox Pop, IPv6 du homelab et garde IPv6 TrueNAS ([#428](https://github.com/AlbanAndrieu/nabla-compose/issues/428)) ([4763257](https://github.com/AlbanAndrieu/nabla-compose/commit/4763257a6155176074ff98e969d18430855abdcd))

## [0.107.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.1...0.107.2) (2026-11-20)


### Bug Fixes

* **cloudflare:** retire dead A records to the Free IPv4 ([#426](https://github.com/AlbanAndrieu/nabla-compose/issues/426)) ([9d12fd9](https://github.com/AlbanAndrieu/nabla-compose/commit/9d12fd9cb581299282a448d06f13ff1ec41428c5)), closes [#425](https://github.com/AlbanAndrieu/nabla-compose/issues/425) [#425](https://github.com/AlbanAndrieu/nabla-compose/issues/425) [#422](https://github.com/AlbanAndrieu/nabla-compose/issues/422) [#423](https://github.com/AlbanAndrieu/nabla-compose/issues/423) [#425](https://github.com/AlbanAndrieu/nabla-compose/issues/425) [#423](https://github.com/AlbanAndrieu/nabla-compose/issues/423) [#423](https://github.com/AlbanAndrieu/nabla-compose/issues/423) [#423](https://github.com/AlbanAndrieu/nabla-compose/issues/423)

## [0.107.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.107.0...0.107.1) (2026-11-20)


### Bug Fixes

* **defectdojo:** complete approved FastAPI image scan ingestion ([#423](https://github.com/AlbanAndrieu/nabla-compose/issues/423)) ([53271ae](https://github.com/AlbanAndrieu/nabla-compose/commit/53271ae438444bbc5b7d5bfec9d88fa664925565))

# [0.107.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.106.0...0.107.0) (2026-11-20)


### Features

* **ctem:** reconcile passive inventory with Backstage V2 exposure intent [skip ci] ([#422](https://github.com/AlbanAndrieu/nabla-compose/issues/422)) ([bb6801a](https://github.com/AlbanAndrieu/nabla-compose/commit/bb6801a2776be83f8727e4df23e2c00ba0ca9db9))
* **github:** release App client ID as code, App auth option and hcl fmt fix ([#424](https://github.com/AlbanAndrieu/nabla-compose/issues/424)) ([405df81](https://github.com/AlbanAndrieu/nabla-compose/commit/405df8149211c2c569c7ea5fdd308108f20e7267))

# [0.106.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.105.1...0.106.0) (2026-11-20)


### Features

* **ctem:** add isolated passive Amass asset discovery and private inventory [skip ci] ([#421](https://github.com/AlbanAndrieu/nabla-compose/issues/421)) ([37f35e4](https://github.com/AlbanAndrieu/nabla-compose/commit/37f35e46adf6f4771ecf5adbca6d3bfb22903175))

## [0.105.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.105.0...0.105.1) (2026-11-19)


### Bug Fixes

* **pfsense:** disable pfSense monitoring after the Netgate 1100 loss ([#419](https://github.com/AlbanAndrieu/nabla-compose/issues/419)) ([f2fb3e1](https://github.com/AlbanAndrieu/nabla-compose/commit/f2fb3e183312d5d2e163f79fe3054b438878b77f))

# [0.105.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.104.0...0.105.0) (2026-11-19)


### Features

* **github:** manage the converged "Protect master" rulesets with OpenTofu ([#420](https://github.com/AlbanAndrieu/nabla-compose/issues/420)) ([71f1476](https://github.com/AlbanAndrieu/nabla-compose/commit/71f147607b688ceb928f835f71d355d3e0de1522))

# [0.104.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.103.0...0.104.0) (2026-11-19)


### Features

* **security:** CTEM architecture, external TLS, mail and LAN-only model gateways ([#418](https://github.com/AlbanAndrieu/nabla-compose/issues/418)) ([63d4350](https://github.com/AlbanAndrieu/nabla-compose/commit/63d43509a3b23e0b84b15733fcc15c512b823e51))

# [0.103.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.102.0...0.103.0) (2026-11-18)


### Features

* **edge:** move Dozzle behind the socket proxy, Redis env_file, opt-in CrowdSec bouncer ([9e409f2](https://github.com/AlbanAndrieu/nabla-compose/commit/9e409f2a96a5d52542f672dae552e33ef9ccd2a0))
* **freebox:** add set-lan-ip and document the R7000 router ([4ba0c3a](https://github.com/AlbanAndrieu/nabla-compose/commit/4ba0c3a769206beeae3ecb4611d2f0cecce69cfc))


### Performance Improvements

* **compose:** cap memory of 30 services from the 18/11 memory.peak (1/2) ([734c61a](https://github.com/AlbanAndrieu/nabla-compose/commit/734c61a10a1a37caf9bb58d5ab8c69de678028fc))
* **compose:** cap memory of 41 more services and ratchet 132 -> 59 (2/2) ([cf87b82](https://github.com/AlbanAndrieu/nabla-compose/commit/cf87b8245f510e56454584a170a4ba7b4e7c5316))

# [0.102.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.101.0...0.102.0) (2026-11-18)


### Bug Fixes

* **security:** scope manual external scan dispatch to one workload [skip ci] ([14cdc4b](https://github.com/AlbanAndrieu/nabla-compose/commit/14cdc4b5b19a1105c03b7a5c22c3c479c1dfc23e))


### Features

* **security:** add non-reading exposed-path probes and tests [skip ci] ([1f8ae1f](https://github.com/AlbanAndrieu/nabla-compose/commit/1f8ae1f636f15f81791425dd0dc00bbd80d07a50))
* **security:** bounded HEAD-only public disclosure and admin-path checks [skip ci] ([85a00bc](https://github.com/AlbanAndrieu/nabla-compose/commit/85a00bc873bb1c18eeba349783509f6c6a6b99a3))
* **security:** public mail DNS, safe Nuclei artifacts and manual TCP/TLS evidence [skip ci] ([114f737](https://github.com/AlbanAndrieu/nabla-compose/commit/114f73769c8e7195c7d6936d07955d9317299254))

# [0.101.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.100.0...0.101.0) (2026-11-18)


### Features

* **pfsense:** prepare the Freebox router-mode switch and study decommissioning ([b980db4](https://github.com/AlbanAndrieu/nabla-compose/commit/b980db4a7043c29b3b0ce80e42641f56816811d1))

# [0.100.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.99.0...0.100.0) (2026-11-17)


### Bug Fixes

* **h16:** tighten FIDO signer binding and document HCP-only state [skip ci] ([ab068e1](https://github.com/AlbanAndrieu/nabla-compose/commit/ab068e191fa87c0da70e197ac815598637c9f760))


### Features

* **h16:** add explicit YubiKey workstation sign-only helper [skip ci] ([592e622](https://github.com/AlbanAndrieu/nabla-compose/commit/592e62284b6918c40a500ff9d3415d01cec7cdf9))
* **h16:** add tamper-evident YubiKey SSHSIG approval manifest [skip ci] ([937fb5b](https://github.com/AlbanAndrieu/nabla-compose/commit/937fb5b740340cd29a7cf3c1dc02858bb6ba3ea0))

# [0.99.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.98.0...0.99.0) (2026-11-17)


### Bug Fixes

* **pfsense:** load shaper.inc before stopping the RRD collector ([d234e4f](https://github.com/AlbanAndrieu/nabla-compose/commit/d234e4f31a0f9ce048f115cc4e57998151077b41))
* **pfsense:** report exhausted eMMC life and critical BKOPS ([d034e21](https://github.com/AlbanAndrieu/nabla-compose/commit/d034e215c42e3361277daa3c484cfdfc5783e517))


### Features

* **pfsense:** eMMC write diet, boot-window tools, docs/pfsense split ([8983b94](https://github.com/AlbanAndrieu/nabla-compose/commit/8983b9409dab5cb4cadfae105afbba433a7eab42))

# [0.98.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.97.3...0.98.0) (2026-11-17)


### Bug Fixes

* **edge:** retire four LAN-only tunnel routes, keep immich and nexus public ([e6b65c3](https://github.com/AlbanAndrieu/nabla-compose/commit/e6b65c35696e275002b11fd4d7dbbf1e9f09d39c))


### Features

* **ai:** TrueNAS CPU fallback and task-based LiteLLM routing ([6e0b2de](https://github.com/AlbanAndrieu/nabla-compose/commit/6e0b2de8dc910bc41201642cb5232001ff94f095))

## [0.97.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.97.2...0.97.3) (2026-11-16)


### Bug Fixes

* **edge:** keep Sentry and LiteLLM LAN-only ([10855df](https://github.com/AlbanAndrieu/nabla-compose/commit/10855df38280f335f5a218c3a9ead947f6f85ac9))

## [0.97.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.97.1...0.97.2) (2026-11-16)


### Bug Fixes

* **pfsense:** preserve unused CA cleanup and Netgate cold-boot incident on current master ([e5dacdf](https://github.com/AlbanAndrieu/nabla-compose/commit/e5dacdfc9a46baa969df82d133a149f778c4ce3c))
* **pfsense:** reconcile HAProxy leftovers with latest master and roadmap ([cda088f](https://github.com/AlbanAndrieu/nabla-compose/commit/cda088f7c945f34862ede9bb75f3ebc95426ae2c))

## [0.97.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.97.0...0.97.1) (2026-11-16)


### Bug Fixes

* **catalog:** plan the undeployed monitors and drop routes nothing serves ([fe9a2c2](https://github.com/AlbanAndrieu/nabla-compose/commit/fe9a2c24518692d93833126af86464cf1f2c76ad))
* **netbox:** drop the housekeeping service removed in NetBox 4.7 ([fe117e0](https://github.com/AlbanAndrieu/nabla-compose/commit/fe117e0fd75ca2b14b1355f608a000e0cc471e06))
* **quality:** restore the executable bit of check-agent-skill-precedence.py ([ee6bb1d](https://github.com/AlbanAndrieu/nabla-compose/commit/ee6bb1df3cd590f94bd1201088c4e04855d9f4e9))


### Performance Improvements

* **compose:** rotate the honeypot logs merged in [#401](https://github.com/AlbanAndrieu/nabla-compose/issues/401) ([1210426](https://github.com/AlbanAndrieu/nabla-compose/commit/121042622afa225618f968c59423b9dfb40cd200))
* **compose:** rotate the json-file logs of every service ([e88b8c6](https://github.com/AlbanAndrieu/nabla-compose/commit/e88b8c610e7fb117ddcfebdbd65c7122416d4d94))
* **truenas:** rewrite ntopng files once to pick up the 16K recordsize ([1dae62e](https://github.com/AlbanAndrieu/nabla-compose/commit/1dae62ee2e4e4a17a613032b30464062170e74f9))

# [0.97.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.96.0...0.97.0) (2026-11-16)


### Bug Fixes

* **honeypot:** cap memory and rotate logs for the master ratchet ([c30b135](https://github.com/AlbanAndrieu/nabla-compose/commit/c30b1358e975454ff58bbc7b51b34679e14f384b))
* **quality:** restore the executable bit of check-agent-skill-precedence.py ([8231466](https://github.com/AlbanAndrieu/nabla-compose/commit/8231466f83a9849d3d29192b302f6788e7a87b06)), closes [#402](https://github.com/AlbanAndrieu/nabla-compose/issues/402)


### Features

* **pfsense:** make the honeypot the default HAProxy backend ([1966bba](https://github.com/AlbanAndrieu/nabla-compose/commit/1966bba992fd0e7b932ed5a6ad455bd8f78e639d))

# [0.96.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.95.0...0.96.0) (2026-11-16)


### Bug Fixes

* **redis-diag:** expose sanitized FastAPI failure reason and use bounded direct LAN request ([d063970](https://github.com/AlbanAndrieu/nabla-compose/commit/d063970d001e8fcb0ed2f53707b5f52ba98db0df))
* **redis:** bind published TCP 30059 only to TrueNAS LAN 172.17.0.24 ([9e398c8](https://github.com/AlbanAndrieu/nabla-compose/commit/9e398c8f79544b0c227b708b51854ea8fc6cad37))


### Features

* **redis-diag:** check exact published IPv4 LAN bind and detect policy drift ([c784ae7](https://github.com/AlbanAndrieu/nabla-compose/commit/c784ae7fca7548546426bbbc04ac52888cbb5018))

# [0.95.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.94.0...0.95.0) (2026-11-16)


### Bug Fixes

* **agents:** reject indirect OpenCode policy reloads in instruction globs [skip ci] ([9869a40](https://github.com/AlbanAndrieu/nabla-compose/commit/9869a40abb3851e296012e15ba206b66a98b8530))
* **catalog:** present the honeypot as support tooling ([f36306f](https://github.com/AlbanAndrieu/nabla-compose/commit/f36306fee717d877829c7ed1ab65fa3f3f9ad759))
* **catalog:** recompute revision after honeypot rebase ([2508e17](https://github.com/AlbanAndrieu/nabla-compose/commit/2508e173955863205d43dd7b9ec1353d8dea7a21))
* **quality:** keep Biome off the Claude Code settings.local.json ([7d3031d](https://github.com/AlbanAndrieu/nabla-compose/commit/7d3031d7bcdaee905fe59be9b131052613ac9a72))


### Features

* **pfsense:** prune dead HAProxy routes and check that nothing reaches the workstation ([636dd77](https://github.com/AlbanAndrieu/nabla-compose/commit/636dd7742a2ef1ff388cae935d0a778954c34de1))
* **pfsense:** publish the workstation Apache only through the tunnel and add a Homarr fallback ([86e27d2](https://github.com/AlbanAndrieu/nabla-compose/commit/86e27d26c84ca9ca1a42352e51d64ec4efdab892))
* **truenas:** move the Project Honey Pot script to a TrueNAS App ([5ef1155](https://github.com/AlbanAndrieu/nabla-compose/commit/5ef115569d1b9565fb6e6d385110bccd2ee4a2e7))

# [0.94.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.93.0...0.94.0) (2026-11-16)


### Bug Fixes

* **catalog:** bind TrueNAS runtimes by App id and probe LanguageTool cheaply ([a57906b](https://github.com/AlbanAndrieu/nabla-compose/commit/a57906b414632993ee3712c3f1acb566c5c340a2))
* **catalog:** drop the retired *-albandrieu public names ([6688fcc](https://github.com/AlbanAndrieu/nabla-compose/commit/6688fccb309efd936df4f7e0e927ed893f7e6b9c))
* **catalog:** keep the Home Assistant and lidarr runtime contracts ([0fb133e](https://github.com/AlbanAndrieu/nabla-compose/commit/0fb133e67ec53d77eb58473beaa98c7a430f3272))
* **catalog:** mark nine undeployed TrueNAS entities as planned ([6520f1d](https://github.com/AlbanAndrieu/nabla-compose/commit/6520f1d85d11d446b702a2f4f2946f1523c7174f))
* **cloudflare:** refuse bypassed routes without a backend and retire workstation names ([425806e](https://github.com/AlbanAndrieu/nabla-compose/commit/425806e3d0b2f380dda534800888ed59a94fffe5))
* **compose:** reap zombies in scanopy, litellm and ntopng ([6586431](https://github.com/AlbanAndrieu/nabla-compose/commit/6586431e9b154cafb9c5f1870c6068977a5a0d32))
* **pfsense,ops:** accept an idle PHP-FPM pool and report cross-script consumers ([18cec99](https://github.com/AlbanAndrieu/nabla-compose/commit/18cec99ea7d67e100c805d03a8b0d7d32b921d22))
* **plumber:** allow the LAN frontend origin instead of the retired public name ([299393c](https://github.com/AlbanAndrieu/nabla-compose/commit/299393cee396e76ea8dc6e4b81d5924f2779cd9f))
* **prometheus:** reload rules after the hourly TrueNAS sync ([cba8016](https://github.com/AlbanAndrieu/nabla-compose/commit/cba8016bdb32c7c9b5134ee5f03e46749eb7c2e5))
* **quality:** restore the executable bit of diagnose-redis.py ([b7f9040](https://github.com/AlbanAndrieu/nabla-compose/commit/b7f9040c9f87aa790d5c4f34a195ac099cfe76e2)), closes [#398](https://github.com/AlbanAndrieu/nabla-compose/issues/398)
* **talos:** let the CSI resizer read Pods ([2ac2ffe](https://github.com/AlbanAndrieu/nabla-compose/commit/2ac2ffe36fa2b60658033fef306a6e923bada650))
* **talos:** make the CSI smoke wait for its writer's marker ([6189fe9](https://github.com/AlbanAndrieu/nabla-compose/commit/6189fe9c8c207dc1ca1b06f341b38342b5917619))
* **truenas:** call vm.stop with midclt --job ([64c9612](https://github.com/AlbanAndrieu/nabla-compose/commit/64c96123aa26d688c4f449fa13418e74eca65d46))
* **truenas:** declare the live Custom Apps and drop ghost catalog Apps ([49654d9](https://github.com/AlbanAndrieu/nabla-compose/commit/49654d9a230a789d4b48544c00ef027cdd6da72a))
* **truenas:** run the FastAPI integration check with sudo ([804e4ae](https://github.com/AlbanAndrieu/nabla-compose/commit/804e4aedc8ab9bb8fee8256dd776440957a931ea))


### Features

* **catalog:** add entities for five TrueNAS catalog Apps ([8dd2bfe](https://github.com/AlbanAndrieu/nabla-compose/commit/8dd2bfe1c2c4413ad3bfa144e916475dea670ed1))
* **talos:** pin each node's LAN address and hostname ([1eeb9f4](https://github.com/AlbanAndrieu/nabla-compose/commit/1eeb9f4d02999595f1eeaa365bbed2ac893adeb7))
* **truenas:** stop the Talos VMs through the versioned VM script ([89a1680](https://github.com/AlbanAndrieu/nabla-compose/commit/89a168090c4291b360d075a732eea89030a4531c))


### Performance Improvements

* **compose:** cap memory of the largest uncapped services and rotate the biggest log ([d7b14aa](https://github.com/AlbanAndrieu/nabla-compose/commit/d7b14aa381379fe0f7847af8a5323cbcafb6320b))
* **truenas:** declare a 16K recordsize for the ntopng dataset ([a1c4b86](https://github.com/AlbanAndrieu/nabla-compose/commit/a1c4b861b2af8f1045df5604e2677c9752436938))

# [0.93.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.92.0...0.93.0) (2026-11-16)


### Features

* **diagnostics:** add read-only Redis TrueNAS Docker FastAPI evidence report ([97a2922](https://github.com/AlbanAndrieu/nabla-compose/commit/97a2922d6f537a713a82c3e5702bd8db8efc9f12))

# [0.92.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.91.0...0.92.0) (2026-11-16)


### Bug Fixes

* **agents:** restore the never-invent rule in the OpenCode runbook ([4d5acc4](https://github.com/AlbanAndrieu/nabla-compose/commit/4d5acc4ab878a7ebb6c6432cd206aa291a759579))
* **pfsense:** compare only persist pf tables in the table load check ([a4e0744](https://github.com/AlbanAndrieu/nabla-compose/commit/a4e07448d9f1f097f790361f40ba715056fe14f7))
* **pfsense:** let diagnose-recover reuse a live SSH ControlMaster ([ff8a517](https://github.com/AlbanAndrieu/nabla-compose/commit/ff8a517822062c1dc4aada3702fb45d1fc57408c))
* **pfsense:** raise the pf table limit so 26.07 loads its ruleset ([43e8994](https://github.com/AlbanAndrieu/nabla-compose/commit/43e8994a3b5d138a6f2f8e23ec7d5537755a023b))
* **pfsense:** skip the DHCP map check when the October BE is running ([ee8367e](https://github.com/AlbanAndrieu/nabla-compose/commit/ee8367e4c30fd8e7218534e8e80ed0730d537d9b))
* **prometheus:** count reclaimable ZFS ARC in TrueNAS memory alerts ([5836606](https://github.com/AlbanAndrieu/nabla-compose/commit/5836606267417fea94484b001b15cd34d24209da))
* **prometheus:** repair Pi-hole gauge alerts, alert on TrueNAS IO and pool state ([3d4d837](https://github.com/AlbanAndrieu/nabla-compose/commit/3d4d837ac28d9caf95a2e0d6f4c690ec4e2714a5))
* **quality:** restore the executable bit of check-agent-skill-precedence.py ([f708956](https://github.com/AlbanAndrieu/nabla-compose/commit/f708956300809bcf0796734599fff950a2ed6d84))
* **quality:** restore the executable bit of two scripts lost on master ([4b4bcea](https://github.com/AlbanAndrieu/nabla-compose/commit/4b4bcea2fb8c6fb09d9535b6df64b4e8aefee983))
* **truenas:** keep operator-stopped Custom Apps stopped on reconcile ([ce0cf5a](https://github.com/AlbanAndrieu/nabla-compose/commit/ce0cf5a5b531b63036ca311bb62a9c5c87f1f6ec))


### Features

* **catalog:** schedule the night-window Apps in the catalog ([87dfad1](https://github.com/AlbanAndrieu/nabla-compose/commit/87dfad1f5126d7fd6afc650a5a4b665c749d7170))
* **pfsense:** keep the 26.07 boot environment out of the fallback ([6ef813d](https://github.com/AlbanAndrieu/nabla-compose/commit/6ef813da6ec3ec7b742dc9646bd098881b1f235d))
* **prometheus:** alert on TrueNAS OOM kills and workstation host health ([94e3147](https://github.com/AlbanAndrieu/nabla-compose/commit/94e314740951ec4e01b6425812b021a62c9af708))
* **truenas:** extend the night window to optional Apps ([b40efc2](https://github.com/AlbanAndrieu/nabla-compose/commit/b40efc23666e9d7300d76e2f45c7506079711d0a))
* **truenas:** run bitcoind in a night window only ([91d28c2](https://github.com/AlbanAndrieu/nabla-compose/commit/91d28c280b23c798c5e43d5ce115929481e67475))

# [0.91.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.90.1...0.91.0) (2026-11-15)


### Bug Fixes

* **claude:** claude local ([e8dac27](https://github.com/AlbanAndrieu/nabla-compose/commit/e8dac277781047b13e9b5cab3ca63a586130cf92))
* **pfsense:** align the Unbound watchdog audit with the 2026-11-13 decision ([238e107](https://github.com/AlbanAndrieu/nabla-compose/commit/238e107369520094ae259ea071276fd0064d77b5))
* **pfsense:** allow the PHP-FPM hardening on the 26.03 fallback boot environment ([41b6d1e](https://github.com/AlbanAndrieu/nabla-compose/commit/41b6d1eca1f8e370594e1f8c74741cdd1920e788))
* **pfsense:** close the console awk program broken by French apostrophes ([f22bb9f](https://github.com/AlbanAndrieu/nabla-compose/commit/f22bb9fd641e7e199b5bd5940e53578ec5ad5a07))
* **pfsense:** copy the running config.xml into the fallback boot environment ([bff5597](https://github.com/AlbanAndrieu/nabla-compose/commit/bff5597282b1054e8481270f796c87640dea73b8))
* **pfsense:** declare certificate bindings and guard pfBlockerNG self-block ([6e9e540](https://github.com/AlbanAndrieu/nabla-compose/commit/6e9e5402ea4e833a7c9a24a998d48cabb82f9bd4))
* **pfsense:** fail diagnosis while syslog still targets the retired workstation ([0f9b686](https://github.com/AlbanAndrieu/nabla-compose/commit/0f9b686fd8ed1c7dc6b7a56ab35fe1443dddad05))
* **pfsense:** keep pfBlockerNG GeoIP to IPv4 so every table loads ([3d6046d](https://github.com/AlbanAndrieu/nabla-compose/commit/3d6046d3d1ce7a9e42311aeee4d1d030bc3469ba))
* **pfsense:** keep the PHP-FPM generator executable so boot environments boot ([1031071](https://github.com/AlbanAndrieu/nabla-compose/commit/1031071a5bac36b5c95bfe23614680a6f9e67b3a))
* **pfsense:** mark live-only DNS drift and correct runbook formatting [skip ci] ([97f2059](https://github.com/AlbanAndrieu/nabla-compose/commit/97f2059342c8625f04ddae8a40bc747cf7d006c3))
* **pfsense:** omit TLS override flag for plain DNS to Pi-hole [skip ci] ([f3fa6f5](https://github.com/AlbanAndrieu/nabla-compose/commit/f3fa6f5762eabbe1c297af0385d14e8c7ba055ba))
* **pfsense:** satisfy ShellCheck in the split-DNS and drift scripts ([3c9d9ab](https://github.com/AlbanAndrieu/nabla-compose/commit/3c9d9ab6d456ae34d212037ef083f76faaa9f048))
* **pfsense:** version the DHCP static-map restore after a boot-environment fallback ([98b9d03](https://github.com/AlbanAndrieu/nabla-compose/commit/98b9d0370aa84a75fd5eb7510d81233165161820))


### Features

* **h16:** add a workstation-only Entra test user and the tenant guide ([c7888c0](https://github.com/AlbanAndrieu/nabla-compose/commit/c7888c0a399b03916140e8e7552e31e8abf2ff64))
* **pfsense:** aggregate scoped drift checks and document split DNS repair [skip ci] ([2a34186](https://github.com/AlbanAndrieu/nabla-compose/commit/2a34186e7bccf15201c8f05401a5197515d9d300))
* **pfsense:** check and restore split-DNS Domain Override idempotently [skip ci] ([b8d9ed2](https://github.com/AlbanAndrieu/nabla-compose/commit/b8d9ed23760369bf31895a4a469bdca1bce6d7e1))
* **pfsense:** colorize Unbound health, split-DNS drift and historic DNSBL warnings [skip ci] ([ac6d8cd](https://github.com/AlbanAndrieu/nabla-compose/commit/ac6d8cd07097e6b986ed44c065e899243bf87504))
* **pfsense:** delete the retired ntopng and graylog HAProxy pools ([69a4652](https://github.com/AlbanAndrieu/nabla-compose/commit/69a46524746a53caccc820126c88c788c898dd4d))
* **pfsense:** detect missing Unbound private forwarding and support color override [skip ci] ([e4bde44](https://github.com/AlbanAndrieu/nabla-compose/commit/e4bde44e29ed3f4b1a4139bda27d2730327d7c87))
* **pfsense:** diff the full config.xml in the drift check ([cb32e18](https://github.com/AlbanAndrieu/nabla-compose/commit/cb32e18458caeb78b0de2f343f00b7890b3e777f))
* **pfsense:** flag expiring ACME certificates in the posture check ([3d7c663](https://github.com/AlbanAndrieu/nabla-compose/commit/3d7c663b4e33ef4e4368eaa58cef6c26e79a35bf))
* **pfsense:** restore the native pflow export to Akvorado by script ([a09f40d](https://github.com/AlbanAndrieu/nabla-compose/commit/a09f40d73c275d7d45ea88bad47871bce8685360))
* **pfsense:** verify every scripted fix in the drift check ([e414053](https://github.com/AlbanAndrieu/nabla-compose/commit/e414053f8c07088a9613e304afa3bf11b877a19a))

## [0.90.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.90.0...0.90.1) (2026-11-15)


### Bug Fixes

* **h11:** fail closed on ambiguous Gateway systemd port [skip ci] ([891fbd5](https://github.com/AlbanAndrieu/nabla-compose/commit/891fbd5f0ffc2d23058dadcb83e0fa450fa23746))
* restore proper Python regex escapes in strict Gateway port check [skip ci] ([50194b0](https://github.com/AlbanAndrieu/nabla-compose/commit/50194b0219b922bd4509de85cd689f1f585507a6))

# [0.90.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.89.2...0.90.0) (2026-11-15)


### Bug Fixes

* **pfsense:** honor Unbound checkconf status without pipeline masking [skip ci] ([e18bd14](https://github.com/AlbanAndrieu/nabla-compose/commit/e18bd14f983eea12effd2a6868583789c33ffd25))


### Features

* **pfsense:** fast SSH-only UI and Unbound recovery helper [skip ci] ([fe63316](https://github.com/AlbanAndrieu/nabla-compose/commit/fe633160b5228409144e7569d90543caac75a52c))


### Performance Improvements

* **pfsense:** avoid slow recursive probes before emergency restarts [skip ci] ([f37af91](https://github.com/AlbanAndrieu/nabla-compose/commit/f37af91fc751cf396fb903384b2fe4021c929fe6))

## [0.89.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.89.1...0.89.2) (2026-11-15)


### Bug Fixes

* **h11:** audit argparse option semantics and fail on declared drift [skip ci] ([0a996f3](https://github.com/AlbanAndrieu/nabla-compose/commit/0a996f3d272dacb0981b5acbfcdcf7c584b8d43a))
* **h11:** make CLI fixture sources valid Python newlines [skip ci] ([8d07669](https://github.com/AlbanAndrieu/nabla-compose/commit/8d07669cc0d6bb73598c72c9984819be26c7ffbe))

## [0.89.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.89.0...0.89.1) (2026-11-15)


### Bug Fixes

* **pfsense:** default LAN SSH and retain diagnostics when HTTPS is down [skip ci] ([19fe7ed](https://github.com/AlbanAndrieu/nabla-compose/commit/19fe7ed4f95c849e5564533f395759e04d761de7))

# [0.89.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.88.0...0.89.0) (2026-11-15)


### Features

* **cloudflare:** stage import-first home A for Free reverse DNS [skip ci] ([10450cb](https://github.com/AlbanAndrieu/nabla-compose/commit/10450cbd835a94dc09b0ef8042342d544d07b3d6))

# [0.88.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.87.1...0.88.0) (2026-11-15)


### Bug Fixes

* **h11:** correct synthetic fixture newlines in CLI parity tests [skip ci] ([42981a1](https://github.com/AlbanAndrieu/nabla-compose/commit/42981a1bfc8e7c9bdb0e51ef0ee4c106c4bbb4cd))
* **h11:** reconcile roadmap gate and inventory OpenClaw consumers offline [skip ci] ([a352d6a](https://github.com/AlbanAndrieu/nabla-compose/commit/a352d6a2a15a7bd3fb19d0f1f70b3c55f186d05c))


### Features

* **h11:** compare OpenClaw CLI signatures offline without executing scripts [skip ci] ([8e44f63](https://github.com/AlbanAndrieu/nabla-compose/commit/8e44f6398a2b623617c439451a074a4036b4bf7c))
* **h16:** prepare Entra Free P0 identity lab in existing PR [skip ci] ([cb72cff](https://github.com/AlbanAndrieu/nabla-compose/commit/cb72cff197e7eb82295d8f83311a735fbd7925fc))

## [0.87.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.87.0...0.87.1) (2026-11-14)


### Bug Fixes

* **quality:** validate approved seven-item roadmap order ([2e5fd3c](https://github.com/AlbanAndrieu/nabla-compose/commit/2e5fd3c3957a217dd35f3a44a7d24624a032379a))

# [0.87.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.86.0...0.87.0) (2026-11-14)


### Features

* **quality:** add offline code hotspot measurement and regression tests ([4f40ab4](https://github.com/AlbanAndrieu/nabla-compose/commit/4f40ab43efb7b4af38de333ef632c7dd53d7976c))

# [0.86.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.85.1...0.86.0) (2026-11-14)


### Bug Fixes

* **diagnostics:** require FastAPI Cloud PaaS provenance before asserting outside-in [skip ci] ([c54a0a3](https://github.com/AlbanAndrieu/nabla-compose/commit/c54a0a3fffe22a14f073a0d3da5817935d1c233c))
* **docs:** keep H11 portfolio row valid after observer acceptance note [skip ci] ([15ffef5](https://github.com/AlbanAndrieu/nabla-compose/commit/15ffef54ae4fee2b22df03263e5732b3d95c52a0))


### Features

* **diagnostics:** implement read-only TrueNAS then Cloud outside-in evidence [skip ci] ([7fc4906](https://github.com/AlbanAndrieu/nabla-compose/commit/7fc49066493d564232c5d5f4432a4ff234241713))

## [0.85.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.85.0...0.85.1) (2026-11-14)


### Bug Fixes

* **pfsense:** extend posture check with readonly capacity and ASN evidence [skip ci] ([f906ce6](https://github.com/AlbanAndrieu/nabla-compose/commit/f906ce6d9b245693cfdd5ee11d8631890af0b0fc))

# [0.85.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.84.1...0.85.0) (2026-11-14)


### Bug Fixes

* **pfsense:** retire HAProxy and NAT targets aimed at the workstation [skip ci] ([af4c5c2](https://github.com/AlbanAndrieu/nabla-compose/commit/af4c5c253e4eecbfbc34f97e5cffb264fdbc77f7))


### Features

* **cloudflare:** adopt the nabla-albandrieu workstation tunnel import-first ([f9836d4](https://github.com/AlbanAndrieu/nabla-compose/commit/f9836d447c195855103619f3bef3f9dd4c352e5d))

## [0.84.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.84.0...0.84.1) (2026-11-14)


### Bug Fixes

* **g1:** reject ambiguous cron enabled status and date receipt after restore [skip ci] ([cd6ba9d](https://github.com/AlbanAndrieu/nabla-compose/commit/cd6ba9decac833ac7a2ecc5a4ff5982df99b2365))
* **postgresbackup:** require fresh restore receipt before cron activation; track pfSense gaps [skip ci] ([19b14e7](https://github.com/AlbanAndrieu/nabla-compose/commit/19b14e7bcd4729afddb9697d9b1f804ae6bc55eb))

# [0.84.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.83.0...0.84.0) (2026-11-14)


### Features

* **catalog:** project the Compose runtime binding into entities.json ([959dceb](https://github.com/AlbanAndrieu/nabla-compose/commit/959dceb68742769487262fb9f4a1f42ab1632d63))

# [0.83.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.82.0...0.83.0) (2026-11-14)


### Features

* **litellm:** one GPU model, add qwen-think, drop llama3.2 and gemma3 [skip ci] ([22ad3fe](https://github.com/AlbanAndrieu/nabla-compose/commit/22ad3fecc26f5502a474bbc7b2dbc7987a0b4092))
* **litellm:** serve rr-json with bonsai-2:9b, shared with qwen [skip ci] ([ae29fcf](https://github.com/AlbanAndrieu/nabla-compose/commit/ae29fcfac3be0139cc0730cfe2269ca09ee6e6ed))

# [0.82.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.81.0...0.82.0) (2026-11-13)


### Bug Fixes

* **pfsense:** flag Snort posture drift and CrowdSec Small reversal ([531d912](https://github.com/AlbanAndrieu/nabla-compose/commit/531d91288aa843c175c5f849fa134330f3315006))


### Features

* **pfsense:** check and apply the Netgate 1100 posture over SSH ([7810da6](https://github.com/AlbanAndrieu/nabla-compose/commit/7810da62dbd0c840e65886e4dc1577024ee81d9c))

# [0.81.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.80.0...0.81.0) (2026-11-13)


### Features

* **litellm:** serve qwen with bonsai-2:9b on the workstation GPU [skip ci] ([956f4b0](https://github.com/AlbanAndrieu/nabla-compose/commit/956f4b0062690665b71d87eaa4b01f2c4c7f8d12))

# [0.80.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.79.0...0.80.0) (2026-11-13)


### Bug Fixes

* **litellm:** drop the three TrueNAS routes whose models are gone ([18293fa](https://github.com/AlbanAndrieu/nabla-compose/commit/18293fab5ea340cc5ec510cd3c5b84d0bd8e3e54))
* **redis:** refuse to start the workstation Redis without REDIS_AUTH ([a5c58b1](https://github.com/AlbanAndrieu/nabla-compose/commit/a5c58b1a75fb40aee025243b4a64ccd12f72eb11))
* **scripts:** make the postgres restore proof executable ([8dbe4dc](https://github.com/AlbanAndrieu/nabla-compose/commit/8dbe4dcb99847093d2f93e6eee4db52e227c5216))


### Features

* **prometheus:** alert on worn or failing workstation disks ([034d1df](https://github.com/AlbanAndrieu/nabla-compose/commit/034d1dff8253dc0849b2f4fc44091095d958f73a))

# [0.79.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.78.1...0.79.0) (2026-11-13)


### Bug Fixes

* **homarr:** send a JSON body when setting the home board ([b35db22](https://github.com/AlbanAndrieu/nabla-compose/commit/b35db22a71000bd3699386a09945ff2f95b4b8a0))


### Features

* **g1:** rebase restore proof on compacted H01-H19 roadmap [skip ci] ([fae19f2](https://github.com/AlbanAndrieu/nabla-compose/commit/fae19f256bb9ecc2b039e5a49a516237b86a1f67))

## [0.78.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.78.0...0.78.1) (2026-11-13)


### Bug Fixes

* **csi:** fail closed on stale controller rollout evidence [skip ci] ([1b500ba](https://github.com/AlbanAndrieu/nabla-compose/commit/1b500ba63581e7b9de548f64b1da9612a7b69f6a))

# [0.78.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.77.0...0.78.0) (2026-11-13)


### Bug Fixes

* **truenas:** repair homarr-sync layouts, clamd OOM and bitcoind health ([2feee5f](https://github.com/AlbanAndrieu/nabla-compose/commit/2feee5f256a56c4da93418b7a756ed3fb9f728da))


### Features

* **catalog:** cut the service catalog over to V2 exposure intent ([13aa9dd](https://github.com/AlbanAndrieu/nabla-compose/commit/13aa9dd97a128a9f80260a6ae75dba32ef32366b))
* **cloudflare:** apply the 13/11 exposure decisions to the V2 intent ([0b9dc53](https://github.com/AlbanAndrieu/nabla-compose/commit/0b9dc53abe71e2176e88672b9bb8455f980213ef))

# [0.77.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.76.1...0.77.0) (2026-11-13)


### Features

* **pfsense:** prepare 26.07 upgrade preflight ([4ac24bb](https://github.com/AlbanAndrieu/nabla-compose/commit/4ac24bb6ae30a4b9fad4784c00db3f21189c7d43))

## [0.76.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.76.0...0.76.1) (2026-11-13)


### Bug Fixes

* **catalog:** mark CrowdSec, DSOMM, n8n and Akvorado active ([727745a](https://github.com/AlbanAndrieu/nabla-compose/commit/727745a3afac72b59d3a629e07bfaf1a1c7855c3))

# [0.76.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.75.0...0.76.0) (2026-11-13)


### Bug Fixes

* **catalog:** project Pyroscope into the homelab services catalog ([914b9f8](https://github.com/AlbanAndrieu/nabla-compose/commit/914b9f8e106f1f00d1740eca2a89d54057a468da))
* **cloudflare:** name the Access apps after the fastapi-sample host ([19d428d](https://github.com/AlbanAndrieu/nabla-compose/commit/19d428d7997a3651e6c7b3e568f9eef21b01f12e))
* **mcp:** start the Sentry MCP server when SENTRY_URL is exported ([997e0c9](https://github.com/AlbanAndrieu/nabla-compose/commit/997e0c982613985f80929519d5338fb5a603d750))
* **postgres-exporter:** read the rendered DSN without its quotes ([bda23dd](https://github.com/AlbanAndrieu/nabla-compose/commit/bda23ddb1c2f68af37d87577618081615cd80b77))
* **postgres:** refuse plaintext remote connections with hostssl ([9ed3ab7](https://github.com/AlbanAndrieu/nabla-compose/commit/9ed3ab74ad582b8d352252197ab38f15a80ff24b))
* **postgres:** silence SC2317 for report-invoked TLS checks ([869ba44](https://github.com/AlbanAndrieu/nabla-compose/commit/869ba4421cd510f63e39fb7e4fd7c4e5fa4dfd95))


### Features

* **clamav:** move ClamAV from the TrueNAS catalog to a Compose App ([6135f5f](https://github.com/AlbanAndrieu/nabla-compose/commit/6135f5f857896eb16071df820b299a3773bc37dc))
* **postgres-exporter:** activate the exporter App ([9707f1c](https://github.com/AlbanAndrieu/nabla-compose/commit/9707f1cfdf763f7f761c6296181256b3016c2b11))

# [0.75.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.74.0...0.75.0) (2026-11-13)


### Bug Fixes

* **catalog:** repoint wrong Sample probes and cover running TrueNAS services ([b692abb](https://github.com/AlbanAndrieu/nabla-compose/commit/b692abbf3308f8bc96b9516df7993e29f9e6eee5))
* **prometheus:** mark Keycloak, NetBox and Dependency-Track planned ([2693416](https://github.com/AlbanAndrieu/nabla-compose/commit/2693416d3a4378f1a2dc91d6e55f49d03d40e10e))


### Features

* **gatus:** monitor InfluxDB, MongoDB and the running planned Apps ([11b41e2](https://github.com/AlbanAndrieu/nabla-compose/commit/11b41e2e4102b3b809e02b93f6133c4219d502e3))

# [0.74.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.73.0...0.74.0) (2026-11-12)


### Bug Fixes

* **homarr:** stop crashing on boards Homarr v2.6 cannot list ([2108f06](https://github.com/AlbanAndrieu/nabla-compose/commit/2108f0657836873bb3feece51abd2451419c6a80))
* **postgres:** verify the server certificate from Plumber and Sample ([8a38c6f](https://github.com/AlbanAndrieu/nabla-compose/commit/8a38c6f20a30b22af73e64c00efa6b58a8c18ab9))
* **reboot:** reorder resume waves around display, CrowdSec and n8n ([64d9bb5](https://github.com/AlbanAndrieu/nabla-compose/commit/64d9bb5a6b4270c1f612093147b0f9a2acef0959))


### Features

* **homarr:** write code-managed boards in full with sections and status ([52aaf91](https://github.com/AlbanAndrieu/nabla-compose/commit/52aaf917f5f3f27ece97ed9de268cb15deebe4fc))

# [0.73.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.72.0...0.73.0) (2026-11-12)


### Features

* **secrets:** declare the runtime secrets missing from the Vaultwarden manifest ([170813f](https://github.com/AlbanAndrieu/nabla-compose/commit/170813f0afc854c2ccf0f20d0f922e37ee73306b))

# [0.72.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.71.0...0.72.0) (2026-11-12)


### Bug Fixes

* **homarr:** keep waiting when the API read times out ([9055166](https://github.com/AlbanAndrieu/nabla-compose/commit/9055166c7553bb253eb58c0aac961ff862c9bc22))
* **homarr:** send pingUrl, which Homarr v2.6 requires again ([8cb584a](https://github.com/AlbanAndrieu/nabla-compose/commit/8cb584ad929b0e36773858f9a4e9ba8563d09979))
* **reboot:** keep resuming later waves when Wazuh fails ([59188a2](https://github.com/AlbanAndrieu/nabla-compose/commit/59188a295305758552d489f383ee52c2578af80d))
* **reboot:** refuse to bundle a commit with an older materializer ([efa603e](https://github.com/AlbanAndrieu/nabla-compose/commit/efa603ec984ee19a18d9e742085f7e7668a225a5))
* **reboot:** start openclaw-gateway after the Docker socket proxy ([950984a](https://github.com/AlbanAndrieu/nabla-compose/commit/950984a7f0db1c3e64ed79224faf85aa3aaa72f7))
* **secrets:** let the Grafana item exist without an admin password ([b3e413b](https://github.com/AlbanAndrieu/nabla-compose/commit/b3e413b18e4232200713f7543519cd80c5b22be2))


### Features

* **github:** import 16 more repositories to enforce delete_branch_on_merge ([83648c8](https://github.com/AlbanAndrieu/nabla-compose/commit/83648c85a7307518b3a4579dfb82ffe8976031c0))
* **postgres:** enable TLS 1.3 with a small local CA ([1d4900f](https://github.com/AlbanAndrieu/nabla-compose/commit/1d4900f4098167c01bbbf86f19942123746e3eb0))

# [0.71.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.70.0...0.71.0) (2026-11-12)


### Bug Fixes

* **garage:** route the public hostname to the WebUI, keep the Admin API LAN-only ([709aa79](https://github.com/AlbanAndrieu/nabla-compose/commit/709aa79b01b4dbd02943cc2f5e3ab0c3beb9b4ab))
* **secrets:** read canonical runtime files and give postgres-exporter its own App ([1673f32](https://github.com/AlbanAndrieu/nabla-compose/commit/1673f329bd19d682ad9af04060274e36562bd354))


### Features

* **github:** import nabla-servers-bower-sample to enforce delete_branch_on_merge ([b1e3084](https://github.com/AlbanAndrieu/nabla-compose/commit/b1e30849fc2b1719bd505cdce8f2bc4dbcca02ac))

# [0.70.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.69.1...0.70.0) (2026-11-12)


### Bug Fixes

* **catalog:** declare the newly active Apps in the operator inventories ([366dcb4](https://github.com/AlbanAndrieu/nabla-compose/commit/366dcb46d00355e213c42779892b9fd33c35ec9d))
* **reboot:** start cloudflared and Vaultwarden before the data waves ([2dd4bd7](https://github.com/AlbanAndrieu/nabla-compose/commit/2dd4bd7420a4cac5e0fc15582859e7d070225c42))


### Features

* **catalog:** mark akvorado, crowdsec, dsomm and n8n active ([bd5fadf](https://github.com/AlbanAndrieu/nabla-compose/commit/bd5fadfc9e919478e92134b4c333bdf30f011c69))
* **uptime-kuma:** add repository-owned Uptime Kuma Custom App ([5b506cf](https://github.com/AlbanAndrieu/nabla-compose/commit/5b506cf80ed53b9c5cdb4072bd8293d257f3fafd))

## [0.69.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.69.0...0.69.1) (2026-11-12)


### Bug Fixes

* **homarr:** wait up to 3 minutes for the API before syncing apps ([80221d1](https://github.com/AlbanAndrieu/nabla-compose/commit/80221d12cb88c134b4c4d93377071b979ca12ba0))
* **reboot:** map the 14 runtime-only Apps into the lifecycle topology ([6f96acb](https://github.com/AlbanAndrieu/nabla-compose/commit/6f96acbb303627cce48e843352ccb1a227bd62c1))
* **reboot:** run App gates after resume and ship them in the bundle ([4f9c00b](https://github.com/AlbanAndrieu/nabla-compose/commit/4f9c00b65ccf852c8f7dbab6f46d64cef5076d27))

# [0.69.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.68.0...0.69.0) (2026-11-12)


### Bug Fixes

* **joplin:** pin the published 3.7.3 server image by digest ([62747d8](https://github.com/AlbanAndrieu/nabla-compose/commit/62747d8c1ee0c3d07767b215fd8ebd0581a3fd50))
* **netbox,dependency-track:** reach the shared PostgreSQL and Redis ([9401633](https://github.com/AlbanAndrieu/nabla-compose/commit/940163386c9abadb0651b38e75081514b32a47f0))
* **ntopng:** set the admin password from Vaultwarden before the UI starts ([b3c21e6](https://github.com/AlbanAndrieu/nabla-compose/commit/b3c21e6c40122af68940612b1462a7527fa1e358))
* **observability,sample:** bound noisy Docker logs and wait longer for Sample ([1e87f0b](https://github.com/AlbanAndrieu/nabla-compose/commit/1e87f0b4ba8c368a85df4020fd5325943aeb74c5))
* **observability:** silence Loki deletion errors, unmonitor stopped apps ([cf1da09](https://github.com/AlbanAndrieu/nabla-compose/commit/cf1da0946e641ea8b5dfd3e2943c1fbe8bf975f5))
* **openwebui:** use a dedicated LiteLLM virtual key, not the master key ([e3f2c15](https://github.com/AlbanAndrieu/nabla-compose/commit/e3f2c15c1649d564974d87bdde01b5ec6fc108eb))
* **plumber:** reach the shared PostgreSQL and Redis with the Sample shortcut ([d3b9b79](https://github.com/AlbanAndrieu/nabla-compose/commit/d3b9b79fac52e028f0eb78327a0ed7ef43a86a95))
* **prometheus:** wake the dead Traefik, ClickHouse and cAdvisor alerts ([f693f59](https://github.com/AlbanAndrieu/nabla-compose/commit/f693f596d2d2c059dffc4e724fbbdcd205c82b40))
* **scanopy:** stop exposing a privileged, claimable discovery daemon ([74aad3d](https://github.com/AlbanAndrieu/nabla-compose/commit/74aad3d31fec85686ede1d8d9f279d90e59d8a4b))
* **truenas:** make the FastAPI cron post-check explain itself ([1194f2e](https://github.com/AlbanAndrieu/nabla-compose/commit/1194f2e3a598a4d5465dec80c2afe9855dfd648a))


### Features

* **alertmanager:** notify Slack through an incoming webhook ([59e76a5](https://github.com/AlbanAndrieu/nabla-compose/commit/59e76a5c5478efb687d315b19041d40f72049df1))
* **grafana,langfuse:** provision Grafana's LLM plugin, close Langfuse SSRF ([ad27c0d](https://github.com/AlbanAndrieu/nabla-compose/commit/ad27c0dbd502c754fcefe0d112f0691c88b54fe2))
* **homarr,litellm:** connect the Homarr assistant to LiteLLM as code ([d3e7fb5](https://github.com/AlbanAndrieu/nabla-compose/commit/d3e7fb5d25a4310b0222f5e204c631a47a451e00))
* **langfuse:** route Ask AI and LLM connections through LiteLLM ([04672ea](https://github.com/AlbanAndrieu/nabla-compose/commit/04672ea5777e785a72283fb6d03cc8d154ccd5b1))
* **ntopng:** run the free Community edition from a reviewed config file ([df7ff66](https://github.com/AlbanAndrieu/nabla-compose/commit/df7ff66f634970224cd31f48257ee96d9ae12afd))
* **prometheus:** scrape Garage metrics ([c6f9ef8](https://github.com/AlbanAndrieu/nabla-compose/commit/c6f9ef8f67fad31527c8d960e900c82aff9a3c6d))
* **talos:** replace flannel with Cilium so NetworkPolicy is enforced ([5754a1f](https://github.com/AlbanAndrieu/nabla-compose/commit/5754a1f1c0fe2cd6b42bcb4d1186a8ac03a144f3))
* **wazuh:** prepare the rotation of the indexer bootstrap passwords ([e51b39c](https://github.com/AlbanAndrieu/nabla-compose/commit/e51b39cbda1ff782b8d00b6e7a71cdf9a3bc85de))

# [0.68.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.67.0...0.68.0) (2026-11-11)


### Bug Fixes

* **litellm:** give the healthcheck a start period longer than the startup ([7a8b27d](https://github.com/AlbanAndrieu/nabla-compose/commit/7a8b27dfb84828a8c373cc396f73c9865aa3ee4f))
* **openclaw:** let the coder key plan pass before the key exists ([54cadd7](https://github.com/AlbanAndrieu/nabla-compose/commit/54cadd7dcc9a7b489732127cb86b2c96f339dfbe))


### Features

* **prometheus:** scrape LiteLLM /metrics with a key limited to that route ([3409b15](https://github.com/AlbanAndrieu/nabla-compose/commit/3409b1565056ee7720e71999a9317ca4c191892e))

# [0.67.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.66.1...0.67.0) (2026-11-10)


### Bug Fixes

* **kafka:** reap zombies in the exporter container too ([92cdf9d](https://github.com/AlbanAndrieu/nabla-compose/commit/92cdf9d9c1acc3b5d77e8ca7d1e4278f468a0dee))
* **monitoring:** pause local Grafana alert evaluation ([5bc64b9](https://github.com/AlbanAndrieu/nabla-compose/commit/5bc64b99db622774d1052e324cbd1c624c48029d))
* **sample:** connect with sslmode=prefer while PostgreSQL TLS is off ([b773cc5](https://github.com/AlbanAndrieu/nabla-compose/commit/b773cc56cf49fdd2d32da84f1aaffc18661c733d))
* **scanopy:** pin server and daemon to v0.19.5 by digest ([4441992](https://github.com/AlbanAndrieu/nabla-compose/commit/44419922781a442e2d996e381d49590721cccc98))
* **secrets:** fail closed instead of public default passwords ([9fa9b79](https://github.com/AlbanAndrieu/nabla-compose/commit/9fa9b798b4cc56826b5a0e95ac89aa16755963bb))
* **truenas:** count only repository-owned Apps in the readiness report ([f4e3b05](https://github.com/AlbanAndrieu/nabla-compose/commit/f4e3b05233ab652c0e84a34caa392e30dede1e72))


### Features

* **cloudflare:** bypass Access for the Keycloak nabla realm and Joplin ([30474d5](https://github.com/AlbanAndrieu/nabla-compose/commit/30474d50603dff60726fea0f4a32636b62c81ee9))
* **cloudflare:** keep Vaultwarden /admin behind the nabla Access policy ([9bae623](https://github.com/AlbanAndrieu/nabla-compose/commit/9bae6237a211a0de92bff155712dca18e43e339a))
* **secrets:** declare ten legacy-path services in the manifest ([363b1eb](https://github.com/AlbanAndrieu/nabla-compose/commit/363b1ebc409167f53722e5d135bfc1625a1251f3))

## [0.66.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.66.0...0.66.1) (2026-11-10)


### Bug Fixes

* **cloudflare:** stop publishing postgres.albandrieu.com ([ebeeb0c](https://github.com/AlbanAndrieu/nabla-compose/commit/ebeeb0c589679a3ec40b71dc1f229503d7222e82))

# [0.66.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.65.2...0.66.0) (2026-11-10)


### Bug Fixes

* **catalog:** map the postgresbackup icon explicitly ([b5018a2](https://github.com/AlbanAndrieu/nabla-compose/commit/b5018a23eb73cc681486288fa2e87fb070c6bb73))
* **cloudflare:** encrypt the token unit state and plans client-side ([3753f1d](https://github.com/AlbanAndrieu/nabla-compose/commit/3753f1db79d3db6d819ac49c59f48513f8bd87b3))
* **cloudflare:** resolve token permission groups per scope ([7f65854](https://github.com/AlbanAndrieu/nabla-compose/commit/7f658549285cf6ca7f1d81bf7532b85bfd92ae0b))


### Features

* **cloudflare:** manage the OpenTofu apply token as code ([bcb9112](https://github.com/AlbanAndrieu/nabla-compose/commit/bcb911292e8b3a02108b9d54b0f32e9cb9454d9c))
* **sample:** connect FastAPI Sample to its dedicated fastapisample database over verified TLS ([fd98421](https://github.com/AlbanAndrieu/nabla-compose/commit/fd98421b814176c0ee586cc1e6cd286f220c8e63))

## [0.65.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.65.1...0.65.2) (2026-11-10)


### Bug Fixes

* **secrets:** read runtime dotenv values like Compose and stop needless quoting ([1514afa](https://github.com/AlbanAndrieu/nabla-compose/commit/1514afa66fadf784cad0a31d2f461aefac99c9b7))

## [0.65.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.65.0...0.65.1) (2026-11-10)


### Bug Fixes

* **cloudflare:** put the public PostgreSQL TCP route behind Access ([9d97520](https://github.com/AlbanAndrieu/nabla-compose/commit/9d975206033a406ffd24c9dfe8b311f619e18fd7))

# [0.65.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.64.1...0.65.0) (2026-11-10)


### Bug Fixes

* **ci:** address CodeQL and Biome findings on the media PR ([e77847a](https://github.com/AlbanAndrieu/nabla-compose/commit/e77847abf7b375dbb3d927b9866c97f857f07daa))


### Features

* **backup:** monthly/yearly Sentry archives and fastapisample database ([d250dae](https://github.com/AlbanAndrieu/nabla-compose/commit/d250daea1ecf6ade9bbbb7e75946f744457c9218))

## [0.64.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.64.0...0.64.1) (2026-11-10)


### Bug Fixes

* **mise:** relock Python on the 3.14.9 pin from mise.toml ([7e3efa1](https://github.com/AlbanAndrieu/nabla-compose/commit/7e3efa104834d1e848d6ee56fd613a5db683525b))
* **truenas:** stop homarr-sync crashing on a revoked key, give OpenRAG time to start, fix the volume plan exit code ([da2f76c](https://github.com/AlbanAndrieu/nabla-compose/commit/da2f76c26d314cde3765b3526b51d9a10c8409f8))

# [0.64.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.63.0...0.64.0) (2026-11-10)


### Bug Fixes

* **zfs,secrets:** light snapshot class for Nexus, Homarr vault import names ([36540b1](https://github.com/AlbanAndrieu/nabla-compose/commit/36540b1835dd1d0a76c06b96ec0ece15bbc3eb49)), closes [#335](https://github.com/AlbanAndrieu/nabla-compose/issues/335)
* **zfs:** rare snapshots for re-creatable data (Nexus monthly+yearly, bitcoind monthly) ([44ada56](https://github.com/AlbanAndrieu/nabla-compose/commit/44ada56fd6d2662fa87c91267265e6492bb6a4f8))


### Features

* **homeassistant:** migrate to Compose custom app and add read-only diagnostics ([a6f589f](https://github.com/AlbanAndrieu/nabla-compose/commit/a6f589f3b29eeeb33470adccd31ea15df27df816))

# [0.63.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.62.0...0.63.0) (2026-11-10)


### Bug Fixes

* **tests:** let the mocked dig answer for fastapi-sample.albandrieu.com ([9d803b0](https://github.com/AlbanAndrieu/nabla-compose/commit/9d803b0bd41530d859cfee571a04f8d9d0186e5c))


### Features

* **openclaw:** provision a scoped LiteLLM key for the coder agent ([10b3cca](https://github.com/AlbanAndrieu/nabla-compose/commit/10b3cca11ed13e2ad6f72f11b943ea477c1926b4))
* **openclaw:** ship the coder key at 10 EUR per week without restarts ([58db190](https://github.com/AlbanAndrieu/nabla-compose/commit/58db1909e218e10bbd9a396d778073ecf8735028))

# [0.62.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.61.0...0.62.0) (2026-11-10)


### Features

* **homelab:** publish Joplin via the tunnel, remove Elasticsearch/Kibana, fix Homarr sync, Keycloak on Talos, observability verifier ([7ad0173](https://github.com/AlbanAndrieu/nabla-compose/commit/7ad0173d165210f6608db1257d6c7c8e6c58948d))

# [0.61.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.60.2...0.61.0) (2026-11-10)


### Bug Fixes

* **catalog:** declare fastapi-sample.albandrieu.com as the FastAPI Sample staging hostname ([f3e9a2d](https://github.com/AlbanAndrieu/nabla-compose/commit/f3e9a2d681b1449f28c4b8648afef7f0f28ba9c9)), closes [#333](https://github.com/AlbanAndrieu/nabla-compose/issues/333)


### Features

* **homelab:** HA on bridge network, Keycloak as active Custom App, Databasus backup role ([14d12e2](https://github.com/AlbanAndrieu/nabla-compose/commit/14d12e240abb5b42d22568de01e564278f93a726))
* **keycloak:** nabla realm as code, master realm refused at the edge; HA and observability follow-ups ([b23e92e](https://github.com/AlbanAndrieu/nabla-compose/commit/b23e92e3366fea081629d7744f6502f7bcf43564)), closes [#380](https://github.com/AlbanAndrieu/nabla-compose/issues/380)
* **observability:** Prometheus jobs for Dependency-Track and NetBox, staged pg_dump databases, startup order for pending Apps ([d8ae22b](https://github.com/AlbanAndrieu/nabla-compose/commit/d8ae22b26ebf14bf1ebe5e38c7fc8f04366a5baa))
* **postgres-backup:** versioned pg_dump job replacing UI-only Databasus as the backup reference ([8bdadf4](https://github.com/AlbanAndrieu/nabla-compose/commit/8bdadf44f4cf2a3ba170dbe9be43cc46084da205))
* **secrets:** add value-blind Vaultwarden migration coverage and runtime parity receipt [skip ci] ([243b64a](https://github.com/AlbanAndrieu/nabla-compose/commit/243b64ad5c1d972fe0ab03f05705f5f9e7bbda4a))

## [0.60.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.60.1...0.60.2) (2026-11-10)


### Bug Fixes

* **compose:** retain existing DB endpoints with SAN verified TLS [skip ci] ([b0d73ab](https://github.com/AlbanAndrieu/nabla-compose/commit/b0d73ab1c29a57b9d89e7d978c8c1b88fd93098f))
* **compose:** retain existing DB endpoints with SAN verified TLS [skip ci] ([e639e65](https://github.com/AlbanAndrieu/nabla-compose/commit/e639e655033650319c65a21ccaaa3f5ef39b3d19))
* **security:** enforce verified PostgreSQL TLS for unused services [skip ci] ([17aa84a](https://github.com/AlbanAndrieu/nabla-compose/commit/17aa84a1f48eb125df14dcc4ae5a0ff706dfd3af))
* **security:** enforce verified PostgreSQL TLS for unused services [skip ci] ([e20b9fb](https://github.com/AlbanAndrieu/nabla-compose/commit/e20b9fbf40f1fc09f056fb03a3729932399be823))

## [0.60.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.60.0...0.60.1) (2026-11-09)


### Bug Fixes

* **truenas:** replay PR [#332](https://github.com/AlbanAndrieu/nabla-compose/issues/332) on current master and reconcile documentation ([8db35d3](https://github.com/AlbanAndrieu/nabla-compose/commit/8db35d355dd90e8b735007a94cb7e07a436647e2))

# [0.60.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.59.1...0.60.0) (2026-11-09)


### Bug Fixes

* **ci:** allow non-root promtool to read synthetic bearer-token fixtures ([5abc2bc](https://github.com/AlbanAndrieu/nabla-compose/commit/5abc2bc15512ba6635d73098290bd76bfc1d3957))
* **media:** reconcile Backstage, CycloneDX, Homarr and secret manifests ([e5e6c60](https://github.com/AlbanAndrieu/nabla-compose/commit/e5e6c60304254618efb01c40b9697e3624cfaf69))
* **media:** reconcile roadmap, Cloudflare, documentation and runtime contracts ([7bdc606](https://github.com/AlbanAndrieu/nabla-compose/commit/7bdc606302f9877c3fb00b7530170e94800278ad))
* **media:** restore canonical tuple ordering for topology relations ([d5f64a8](https://github.com/AlbanAndrieu/nabla-compose/commit/d5f64a833a1afc69acac7eb038734de02d18751e))
* **media:** structurally reconcile service catalogs and topology against master ([937dbb7](https://github.com/AlbanAndrieu/nabla-compose/commit/937dbb7203716cd28f1c05aefc4c6f4ad786b331))
* **media:** synchronize canonical catalog revision after rebase ([b4a7117](https://github.com/AlbanAndrieu/nabla-compose/commit/b4a7117e565119bb099889f2682904a51ad922f4))


### Features

* **iac:** manage tunnel DNS records and the media dataset profile as code ([e3a7373](https://github.com/AlbanAndrieu/nabla-compose/commit/e3a7373b22a3f92a9f06402336871771ff09c5f2))
* **media:** add telemetry and application configuration as code ([a0e1722](https://github.com/AlbanAndrieu/nabla-compose/commit/a0e1722d2459f5933538d6d4644b074aa311ce89))
* **truenas:** production-readiness matrix and per-App operations dispatcher ([8405845](https://github.com/AlbanAndrieu/nabla-compose/commit/8405845970834ba67b894ab0a97c67262125912d))

## [0.59.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.59.0...0.59.1) (2026-11-08)


### Bug Fixes

* **backups:** fail closed when every staged database is absent; preserve prior backups ([1674fec](https://github.com/AlbanAndrieu/nabla-compose/commit/1674fec6712d71d9a3d876b23ad24955123c22cb))
* **backups:** retain old recovery points when any database backup fails ([3830f6a](https://github.com/AlbanAndrieu/nabla-compose/commit/3830f6aed670236d886b3d944f0a04458638069c))
* **catalog:** order topology relations by canonical source,target,type tuple ([0f0448f](https://github.com/AlbanAndrieu/nabla-compose/commit/0f0448f2d6e52dd8ce52c05430e4f7169d76facf))
* **quality:** preserve executable mode on pending Apps rollout command ([b63281c](https://github.com/AlbanAndrieu/nabla-compose/commit/b63281c01da92aa20377167646d659c30669918a))
* **rebase:** reconcile PR [#330](https://github.com/AlbanAndrieu/nabla-compose/issues/330) with master monitoring, scripts and catalog ([96248bb](https://github.com/AlbanAndrieu/nabla-compose/commit/96248bba87a44a2a726cbdbc1ac9be65906dc532))

# [0.59.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.58.0...0.59.0) (2026-11-08)


### Bug Fixes

* **catalog:** start cloudflared before vaultwarden on reboot resume ([e31785e](https://github.com/AlbanAndrieu/nabla-compose/commit/e31785ee29ffe2dd15b0632bd677659f4ad2171b))
* **ci:** use ephemeral non-secret fixture for promtool credential file ([b95803f](https://github.com/AlbanAndrieu/nabla-compose/commit/b95803f5d445f3e572c03bb77ebf2594e3d76f57))
* **monitoring:** stop alerting on services never deployed on TrueNAS ([e5a4c16](https://github.com/AlbanAndrieu/nabla-compose/commit/e5a4c165bd8bf9becb5f95af383e25d26cfc798c))
* **rebase:** reconcile removed catalog Apps, regenerated observability artifacts and current runbooks ([9af9987](https://github.com/AlbanAndrieu/nabla-compose/commit/9af9987cf96b60c70a25077b730bc83d8d7c96f4))
* **submodules:** fetch apps/fastapi-sample over HTTPS ([512aad4](https://github.com/AlbanAndrieu/nabla-compose/commit/512aad42c2e7e24918c41a783757f9f64dcf4ba9)), closes [#300](https://github.com/AlbanAndrieu/nabla-compose/issues/300)


### Features

* **compose:** cap memory of every JVM service ([77e3d7c](https://github.com/AlbanAndrieu/nabla-compose/commit/77e3d7c6f0fcc4b416bcb25fee15bd0c346ba74c))
* **ddns-updater:** move DDNS updater to a dedicated Custom App ([1e2d110](https://github.com/AlbanAndrieu/nabla-compose/commit/1e2d110fe4574c2b56ef6b47de4374a37a64f86e))
* **dockhand:** prepare migration from catalog App to Custom App ([ffdfeaf](https://github.com/AlbanAndrieu/nabla-compose/commit/ffdfeafa71b084e324ee49fbc6549afecb5942ff)), closes [hi#risk](https://github.com/hi/issues/risk)
* **doco-cd:** disable Doco-CD and document its intended role ([d692200](https://github.com/AlbanAndrieu/nabla-compose/commit/d6922003a7822fd54d9db32600f74e1755f69df5))
* **prometheus:** scrape full workstation host metrics as workstation_node ([d8fb205](https://github.com/AlbanAndrieu/nabla-compose/commit/d8fb205ec5d9ae19fce040f186dc11416a3d3168))
* **truenas:** manifest-driven Custom App recreation and capture ([2424604](https://github.com/AlbanAndrieu/nabla-compose/commit/24246047b2fadb68262df795c7ed5c9ebd53d5c1))
* **truenas:** reconcile repository Compose Apps as TrueNAS Custom Apps ([dc618b7](https://github.com/AlbanAndrieu/nabla-compose/commit/dc618b7b3d57776fd0455f8e0d6dd0bf3553c7f8))

# [0.58.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.57.1...0.58.0) (2026-11-06)


### Bug Fixes

* **catalog:** bind stopped TrueNAS apps by appId and record owner decisions ([24018bc](https://github.com/AlbanAndrieu/nabla-compose/commit/24018bcefa0d49f7a0cd10d89aa2882566880cb5))
* **cloudflare:** address CodeQL findings in the Service Auth tooling ([faa93d6](https://github.com/AlbanAndrieu/nabla-compose/commit/faa93d67bcaef1ce18c1709ab0dbd9801d82fb0b))
* **truenas:** align deploy-ntopng.sh with deployer contracts ([e4403db](https://github.com/AlbanAndrieu/nabla-compose/commit/e4403dba743748fe320083858deb4e8deb5482da))


### Features

* **cloudflare:** restrict Keycloak to production paths, unpublish LiteLLM, add Service Auth tooling ([8e1ea2b](https://github.com/AlbanAndrieu/nabla-compose/commit/8e1ea2b6df8f8f1a2e75646376b97d5e8f8fb7fc))
* **truenas:** add gated ntopng custom app preflight and deployment contract [skip ci] ([ea81bf1](https://github.com/AlbanAndrieu/nabla-compose/commit/ea81bf143a8b91de8086cc38d6fa2bd3c3f4f0a4))

## [0.57.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.57.0...0.57.1) (2026-11-05)


### Bug Fixes

* **catalog:** align exposure catalog and tunnel routes with probe evidence ([fd9f08b](https://github.com/AlbanAndrieu/nabla-compose/commit/fd9f08b8d25c751bca256ae7879945ff2553b82f))

# [0.57.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.56.0...0.57.0) (2026-11-05)


### Features

* **openclaw:** pin nabla-openclaw to the TrueNAS cutover [skip ci] ([1f05d34](https://github.com/AlbanAndrieu/nabla-compose/commit/1f05d34eaed77c199aff395dc04e1d6c681fc44b)), closes [#9](https://github.com/AlbanAndrieu/nabla-compose/issues/9)


### Performance Improvements

* **fastapi:** borner la capture des processus enfants pendant leur exécution [skip ci] ([fbb4f93](https://github.com/AlbanAndrieu/nabla-compose/commit/fbb4f93de9c25e38b657bde701d59f0628175287))
* **truenas:** ajouter mode quick sans inventaires Docker/ZFS lourds [skip ci] ([9a4e290](https://github.com/AlbanAndrieu/nabla-compose/commit/9a4e290a879aa45ff732af84ddaa14f9dd3ac4f7))

# [0.56.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.55.0...0.56.0) (2026-11-03)


### Bug Fixes

* **compose:** keep postgres and doco-cd off the LAN ([ec2c239](https://github.com/AlbanAndrieu/nabla-compose/commit/ec2c239110a24e59ce2aa1c9dac7b7ca82aeb2f1))
* **compose:** publish workstation-only ports on loopback ([63197d5](https://github.com/AlbanAndrieu/nabla-compose/commit/63197d5ecdaaab8ecfb3a34efc9757e593c6a394))


### Features

* **truenas:** version the ZFS snapshot policy per dataset class ([3e502ba](https://github.com/AlbanAndrieu/nabla-compose/commit/3e502ba16ba2504719af543eade7e930be08e09b))
* **truenas:** versioned bitcoind and docker-socket-proxy Custom Apps ([e51726d](https://github.com/AlbanAndrieu/nabla-compose/commit/e51726d315aebb846a1a4bffd292252e2e76769d))

# [0.55.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.54.2...0.55.0) (2026-11-03)


### Bug Fixes

* **diagnostics:** aligner le corps du runner individuel pour Python [skip ci] ([9fe8df9](https://github.com/AlbanAndrieu/nabla-compose/commit/9fe8df936fe2c1889088ade41101037c104ad69c))
* **observability:** ne jamais compter PASS si l'état du contrôle le contredit [skip ci] ([4ae157d](https://github.com/AlbanAndrieu/nabla-compose/commit/4ae157da63b98f8cd3af41908c16beb16e630b23))
* **observability:** traiter sans exception les verdicts non hashables [skip ci] ([65d9fcd](https://github.com/AlbanAndrieu/nabla-compose/commit/65d9fcd42ee7350d4ad846308938d5d35bd6f3e7))


### Features

* **cloudflare:** import-first OpenTofu for the shared tunnel, DNS and Access [skip ci] ([bcce89c](https://github.com/AlbanAndrieu/nabla-compose/commit/bcce89c77988dfb6eb010dc3fe74cc8aa6c28b42))
* **cloudflare:** rename FastAPI Sample public hostname to fastapi-sample.albandrieu.com [skip ci] ([8c49bf6](https://github.com/AlbanAndrieu/nabla-compose/commit/8c49bf678fd8312484b8431f0290f8fce4b3c1c6))


### Performance Improvements

* **diagnostics:** exécution parallèle limitée à 2 sondes, opt-in et ordre stable [skip ci] ([63411da](https://github.com/AlbanAndrieu/nabla-compose/commit/63411dab1eb4f5e32d89e03d0a62a0bf6de28461))
* **truenas:** collecter app.query une seule fois et réutiliser le PID containerd [skip ci] ([1a3405b](https://github.com/AlbanAndrieu/nabla-compose/commit/1a3405b7cdff40b37d02d2f34577f322ac54c63e))

## [0.54.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.54.1...0.54.2) (2026-11-03)


### Bug Fixes

* **test:** pin the redacted roadmap archive blob ([c800c56](https://github.com/AlbanAndrieu/nabla-compose/commit/c800c560e9890f1dcf4d72187e56e1bbbc44f16e))
* **truenas:** bound docker system df in the performance diagnostic ([21e4fdb](https://github.com/AlbanAndrieu/nabla-compose/commit/21e4fdb6d4adbd843fef752c6e0a9f530a3b474c))
* **truenas:** flag container anomalies in the performance diagnostic ([cc3f9ca](https://github.com/AlbanAndrieu/nabla-compose/commit/cc3f9ca6f1eef2aa0b95f2288da5c431f0669773))

## [0.54.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.54.0...0.54.1) (2026-11-01)


### Bug Fixes

* **gatus:** deny-only responses cannot force outage exit status [skip ci] ([a97ec0e](https://github.com/AlbanAndrieu/nabla-compose/commit/a97ec0ec5db17ded85d201f891b3c0c78367db4d))
* **gatus:** expliciter les réexportations publiques pour les tests Ruff [skip ci] ([8a01e9d](https://github.com/AlbanAndrieu/nabla-compose/commit/8a01e9d965632fd766a9c1ad80f28be3548227d5))
* **triage:** aggregate ambiguous Gatus/Prometheus phase failures as unverified [skip ci] ([cb1a4a5](https://github.com/AlbanAndrieu/nabla-compose/commit/cb1a4a59648c729af5c3ba6def231c2b10f8bf9c))
* **triage:** avoid false outage when Gatus DOWN is only authentication denied [skip ci] ([d4a8724](https://github.com/AlbanAndrieu/nabla-compose/commit/d4a8724785498e7ba8acb51ee668301faa69ff39))


### Performance Improvements

* **gatus:** calculer les identifiants dupliqués une seule fois [skip ci] ([c827fe6](https://github.com/AlbanAndrieu/nabla-compose/commit/c827fe6db5f096de46a0bbf694f461820260ed41))

# [0.54.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.53.0...0.54.0) (2026-11-01)


### Features

* **backup:** alert on stale workstation Restic, snapshot cpool/backup [skip ci] ([899ec52](https://github.com/AlbanAndrieu/nabla-compose/commit/899ec527e26a029c6cc53e0375e2df4d6bb297af))

# [0.53.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.52.1...0.53.0) (2026-11-01)


### Bug Fixes

* **catalog:** ignore catalog descriptors owned by app submodules ([7d65743](https://github.com/AlbanAndrieu/nabla-compose/commit/7d65743bbaa1f0b4644fd7577ea57abb16f27645))


### Features

* **openclaw:** mount nabla-openclaw as the apps/openclaw submodule ([fb5fada](https://github.com/AlbanAndrieu/nabla-compose/commit/fb5fada2f9b6cd4a8b1b05ca03e57b9aae54c0b9))

## [0.52.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.52.0...0.52.1) (2026-11-01)


### Bug Fixes

* **scripts:** keep secrets out of argv and harden operator helpers ([#312](https://github.com/AlbanAndrieu/nabla-compose/issues/312)) ([fd009a2](https://github.com/AlbanAndrieu/nabla-compose/commit/fd009a2c22e9f1f88d0e317018450fd56564e9bd))

# [0.52.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.51.0...0.52.0) (2026-11-01)


### Features

* **secrets:** révocation d'urgence et audit de rétention ZFS ([#307](https://github.com/AlbanAndrieu/nabla-compose/issues/307)) ([69997f8](https://github.com/AlbanAndrieu/nabla-compose/commit/69997f875cd99d5c987a91396d3e428c4e182c84))

# [0.51.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.50.0...0.51.0) (2026-10-31)


### Bug Fixes

* **langfuse:** load secrets from /mnt/cpool/secrets/runtime/langfuse [skip ci] ([#302](https://github.com/AlbanAndrieu/nabla-compose/issues/302)) ([4704d1b](https://github.com/AlbanAndrieu/nabla-compose/commit/4704d1ba47fd26566c916e9153ddcfaff8df3367))
* **openclaw:** diagnostics fail-closed et alignement Node déclaratif ([#295](https://github.com/AlbanAndrieu/nabla-compose/issues/295)) ([c50806f](https://github.com/AlbanAndrieu/nabla-compose/commit/c50806f27535fd08c4668d948495c95089532ce9))
* **openclaw:** opt-in sudo LiteLLM logs and npm wrappers on TrueNAS ([#305](https://github.com/AlbanAndrieu/nabla-compose/issues/305)) ([73a86ae](https://github.com/AlbanAndrieu/nabla-compose/commit/73a86ae77a018f75822197618d90f135a0818894))
* **submodule:** remove fastapi-sample ./run-git-submodule.sh ([#301](https://github.com/AlbanAndrieu/nabla-compose/issues/301)) ([4aae658](https://github.com/AlbanAndrieu/nabla-compose/commit/4aae6582aee013437f9b67a8c70f2993171033bf)), closes [#295](https://github.com/AlbanAndrieu/nabla-compose/issues/295)
* **truenas:** recreate the missing sample App instead of failing app.update [skip ci] ([#304](https://github.com/AlbanAndrieu/nabla-compose/issues/304)) ([9705415](https://github.com/AlbanAndrieu/nabla-compose/commit/9705415da75ffc363a586c98722d04871f675a13))


### Features

* **langfuse:** declare runtime secrets in the Vaultwarden manifest [skip ci] ([#303](https://github.com/AlbanAndrieu/nabla-compose/issues/303)) ([16eba72](https://github.com/AlbanAndrieu/nabla-compose/commit/16eba722d95293bccd9f7ff09d38de566153d035))
* **litellm:** relay gpt-4.1/mini from TrueNAS to the Workstation proxy ([#306](https://github.com/AlbanAndrieu/nabla-compose/issues/306)) ([e8e4ef9](https://github.com/AlbanAndrieu/nabla-compose/commit/e8e4ef9ba5f1de2b0e93ba584dcc8b689f439369))

# [0.50.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.49.0...0.50.0) (2026-10-30)


### Bug Fixes

* **actions:** local-first budget inventory hardening ([#269](https://github.com/AlbanAndrieu/nabla-compose/issues/269)) ([420697d](https://github.com/AlbanAndrieu/nabla-compose/commit/420697dd86a49be1b36cad49457d786b478b3693))
* **diagnostics:** distinguer authentification attendue et santé Garage/LiteLLM ([#281](https://github.com/AlbanAndrieu/nabla-compose/issues/281)) ([5578c6b](https://github.com/AlbanAndrieu/nabla-compose/commit/5578c6b0d95a6cfc21baec40980a4c3b12104f44))
* **homelab:** diagnostics ciblés et reprise sécurisée des migrations ([#274](https://github.com/AlbanAndrieu/nabla-compose/issues/274)) ([eef5344](https://github.com/AlbanAndrieu/nabla-compose/commit/eef534487819a58f98dd73c865310a29dfd3c41e))
* **openclaw:** gates runtime, preuves 429 et réconciliation digest/cron ([#292](https://github.com/AlbanAndrieu/nabla-compose/issues/292)) ([4dcb67d](https://github.com/AlbanAndrieu/nabla-compose/commit/4dcb67dc80f85beb7d4b4307a60b374e55ab7264))
* **pfsense:** console regression and read-only Wi-Fi/DNS path triage ([#279](https://github.com/AlbanAndrieu/nabla-compose/issues/279)) ([4217df8](https://github.com/AlbanAndrieu/nabla-compose/commit/4217df8324be42dcdd8f21f6fa15cab0d6707a13))
* **pfsense:** diagnose recurring Unbound OOM, pfBlockerNG and Akvorado ([#275](https://github.com/AlbanAndrieu/nabla-compose/issues/275)) ([3c4c150](https://github.com/AlbanAndrieu/nabla-compose/commit/3c4c150d00d49d977dd2373f810d6f1fa47d26e8))
* **truenas:** fail-closed core dependency preflight from Catalog v2 ([#267](https://github.com/AlbanAndrieu/nabla-compose/issues/267)) ([2627a87](https://github.com/AlbanAndrieu/nabla-compose/commit/2627a87001f5a298e81a03f39226164e405c643f))
* **workstation:** align OpenClaw diagnostics and local gates [skip ci] ([#293](https://github.com/AlbanAndrieu/nabla-compose/issues/293)) ([aed7a61](https://github.com/AlbanAndrieu/nabla-compose/commit/aed7a61d5ed330d2192a130d6c6ebd0c534afd54))


### Features

* **apisix:** diagnostics post-migration et tests rapides Node 22/npm 10 ([#280](https://github.com/AlbanAndrieu/nabla-compose/issues/280)) ([b96a7c3](https://github.com/AlbanAndrieu/nabla-compose/commit/b96a7c33ca965a5225082d39adba9bf3a35d9c15)), closes [hi#memory](https://github.com/hi/issues/memory)
* **catalog:** autorité unique des icônes de services [skip ci] ([#272](https://github.com/AlbanAndrieu/nabla-compose/issues/272)) ([e9a962d](https://github.com/AlbanAndrieu/nabla-compose/commit/e9a962d80e920374ea8d209b836aad1be3fba73d))
* **hermes:** complete Opus priority and secure cloud-key activation gates ([#270](https://github.com/AlbanAndrieu/nabla-compose/issues/270)) ([bff84e6](https://github.com/AlbanAndrieu/nabla-compose/commit/bff84e6756d81f6fa086e4def167a784a50774e1))
* **hermes:** offline sandbox image pinned to mise.lock with smoke test [skip ci] ([#296](https://github.com/AlbanAndrieu/nabla-compose/issues/296)) ([ea25acc](https://github.com/AlbanAndrieu/nabla-compose/commit/ea25acc156f0c15308d5e752011f2ce1d786ad6c))
* **hermes:** offline sandbox image pinned to mise.lock with smoke test [skip ci] ([#297](https://github.com/AlbanAndrieu/nabla-compose/issues/297)) ([c8c0aea](https://github.com/AlbanAndrieu/nabla-compose/commit/c8c0aea6a363ec8d67a65db9a6196fb3122e6f5b))
* **homelab:** normaliser openwebui, ports LAN et migration contrôlée [skip ci] ([#273](https://github.com/AlbanAndrieu/nabla-compose/issues/273)) ([c3d1649](https://github.com/AlbanAndrieu/nabla-compose/commit/c3d16493ac85e270b0eb8cee1877197a43b178d5))
* **pfsense:** LAN Unbound diagnostics and Code secret-fixture repair ([#285](https://github.com/AlbanAndrieu/nabla-compose/issues/285)) ([08a739f](https://github.com/AlbanAndrieu/nabla-compose/commit/08a739f65eec9fe25f7ef4af098a0f0e075471db)), closes [hi#resource](https://github.com/hi/issues/resource)
* **platform:** fast concurrent Talos and bulk TrueNAS App refresh (operator gated) ([#271](https://github.com/AlbanAndrieu/nabla-compose/issues/271)) ([9905e12](https://github.com/AlbanAndrieu/nabla-compose/commit/9905e12c47b5a49e80778cf3527d0aa7216b342e))
* **truenas:** diagnose host and Docker pressure after Netdata stop [skip ci] ([#288](https://github.com/AlbanAndrieu/nabla-compose/issues/288)) ([e20b7e6](https://github.com/AlbanAndrieu/nabla-compose/commit/e20b7e63c82cbc8a8f406400eead658c3f911a23))


### Performance Improvements

* **quality:** réduire le coût de la boucle agent [skip ci] ([#294](https://github.com/AlbanAndrieu/nabla-compose/issues/294)) ([d718a01](https://github.com/AlbanAndrieu/nabla-compose/commit/d718a018cc7cbebdc027355a68631de77c2117c2))

# [0.49.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.48.0...0.49.0) (2026-10-22)


### Features

* **truenas:** redémarrage contrôlé Catalog v2, Gatus non bloquant et Apps facultatives en dernier ([#266](https://github.com/AlbanAndrieu/nabla-compose/issues/266)) ([a1effb5](https://github.com/AlbanAndrieu/nabla-compose/commit/a1effb5709564ec4f2ac7f88d44363efb1454c10))

# [0.48.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.47.1...0.48.0) (2026-10-21)


### Features

* **catalog:** cut over consumers to Backstage v2 and runtime secrets ([#265](https://github.com/AlbanAndrieu/nabla-compose/issues/265)) ([92c80d3](https://github.com/AlbanAndrieu/nabla-compose/commit/92c80d33bf518811faa9b235b90e03ec3ba5a057))
* **security:** préparer sept migrations GitOps et accès ops privé ([#263](https://github.com/AlbanAndrieu/nabla-compose/issues/263)) ([a99d344](https://github.com/AlbanAndrieu/nabla-compose/commit/a99d3444a422e76f53a34f18119315fa9e78e06f)), closes [hi#priority](https://github.com/hi/issues/priority)

## [0.47.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.47.0...0.47.1) (2026-10-18)


### Bug Fixes

* **quality,defectdojo:** approve merged deletions and align LAN importer ([#259](https://github.com/AlbanAndrieu/nabla-compose/issues/259)) ([ea6c9ff](https://github.com/AlbanAndrieu/nabla-compose/commit/ea6c9fff9fdf245da1935efda83bcf0ba3855c7c))

# [0.47.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.46.1...0.47.0) (2026-10-17)


### Bug Fixes

* **defectdojo:** close private Traefik/DNS acceptance after PR [#257](https://github.com/AlbanAndrieu/nabla-compose/issues/257) ([#258](https://github.com/AlbanAndrieu/nabla-compose/issues/258)) ([8b96e83](https://github.com/AlbanAndrieu/nabla-compose/commit/8b96e83e1319503b1e47c02e6921567051c73b6c))


### Features

* Watchtower read-only POC and deployment-unit catalog preview ([#257](https://github.com/AlbanAndrieu/nabla-compose/issues/257)) ([6f7ebb3](https://github.com/AlbanAndrieu/nabla-compose/commit/6f7ebb3faf3929c4319c579891e47cf871df4c27)), closes [#255](https://github.com/AlbanAndrieu/nabla-compose/issues/255) [#256](https://github.com/AlbanAndrieu/nabla-compose/issues/256) [#253](https://github.com/AlbanAndrieu/nabla-compose/issues/253) [#254](https://github.com/AlbanAndrieu/nabla-compose/issues/254)

## [0.46.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.46.0...0.46.1) (2026-10-17)


### Bug Fixes

* **mise:** Update mise lock on mac ([9c24290](https://github.com/AlbanAndrieu/nabla-compose/commit/9c242900f55479d078c9833e877e56160db2e626))

# [0.46.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.45.0...0.46.0) (2026-10-17)


### Bug Fixes

* **agent:** fiabiliser le scope Compose et Git offline ([#251](https://github.com/AlbanAndrieu/nabla-compose/issues/251)) ([6d98d16](https://github.com/AlbanAndrieu/nabla-compose/commit/6d98d16afddbd273f5a49dc18ddcce0146ba5ae6))
* **agent:** lever le blocage offline et borner les diagnostics ([#250](https://github.com/AlbanAndrieu/nabla-compose/issues/250)) ([d4cb4fd](https://github.com/AlbanAndrieu/nabla-compose/commit/d4cb4fd2e8f2a63ae8d719e9bfd239d337ca50db))
* **gatus:** réparer l'accès au YAML généré et reprendre la stabilisation runtime ([#253](https://github.com/AlbanAndrieu/nabla-compose/issues/253)) ([42e0521](https://github.com/AlbanAndrieu/nabla-compose/commit/42e0521d9653b381c2670d30da634ff98c1cf899))
* **gatus:** sécuriser la reprise et la validation du script de recovery ([#255](https://github.com/AlbanAndrieu/nabla-compose/issues/255)) ([74faf84](https://github.com/AlbanAndrieu/nabla-compose/commit/74faf841809baab92df2eac07bac742cb471b30f))
* **pfsense:** restaurer le bit exécutable du diagnostic [skip ci] ([#252](https://github.com/AlbanAndrieu/nabla-compose/issues/252)) ([38552ce](https://github.com/AlbanAndrieu/nabla-compose/commit/38552ce6a77189414470142b7c25e50c0f55518e))
* rendre le PoC Dagger reproductible avant benchmark ([#247](https://github.com/AlbanAndrieu/nabla-compose/issues/247)) ([704a145](https://github.com/AlbanAndrieu/nabla-compose/commit/704a145eb24d6544c7b83dbb054939454ba68e9b))
* **runtime:** finaliser Sentry, DSOMM et l’outillage TrueNAS ([#243](https://github.com/AlbanAndrieu/nabla-compose/issues/243)) ([d6a8238](https://github.com/AlbanAndrieu/nabla-compose/commit/d6a8238abf3b5bee7ccf3ca5188617e936e198d2))
* stabiliser DSOMM, Sentry et les migrations runtime TrueNAS ([#240](https://github.com/AlbanAndrieu/nabla-compose/issues/240)) ([1ffe637](https://github.com/AlbanAndrieu/nabla-compose/commit/1ffe637a7dae81ec11773f0b7bfeac05598e415d))
* **truenas:** diagnostiquer les Apps bloquées après reboot ([#239](https://github.com/AlbanAndrieu/nabla-compose/issues/239)) ([ca6792e](https://github.com/AlbanAndrieu/nabla-compose/commit/ca6792ee8bf3ecb9f462a8b9b376807a5901a7b0))
* **truenas:** stabiliser DSOMM et compacter les deployers ([#249](https://github.com/AlbanAndrieu/nabla-compose/issues/249)) ([64e7088](https://github.com/AlbanAndrieu/nabla-compose/commit/64e7088c20a9105d6a875da887278da5a6ba5d19))


### Features

* intégrer Context7 en mode free-first ([#244](https://github.com/AlbanAndrieu/nabla-compose/issues/244)) ([f93fbfd](https://github.com/AlbanAndrieu/nabla-compose/commit/f93fbfde7fbaaee67d7f0d6c6690f43fc26cf2aa))
* **observability:** generate outside-in SOS contracts [skip ci] ([#245](https://github.com/AlbanAndrieu/nabla-compose/issues/245)) ([c7fe16f](https://github.com/AlbanAndrieu/nabla-compose/commit/c7fe16faba4f1cc0615da56c398533b48ffbfef5))
* **pfsense:** durcir le diagnostic OOM et l’identité exporter ([#248](https://github.com/AlbanAndrieu/nabla-compose/issues/248)) ([8b03204](https://github.com/AlbanAndrieu/nabla-compose/commit/8b032048a5a10ec97d3f98b065f1628f79afbae4))
* préparer le PoC Dagger local-first ([#246](https://github.com/AlbanAndrieu/nabla-compose/issues/246)) ([74eadd2](https://github.com/AlbanAndrieu/nabla-compose/commit/74eadd295ca5663becda4430c33c75c8482f2eb7))
* **security:** préremplir DSOMM, déclarer OpenCRE et publier l’audit ([#238](https://github.com/AlbanAndrieu/nabla-compose/issues/238)) ([5e9516e](https://github.com/AlbanAndrieu/nabla-compose/commit/5e9516e54686e06c8f149c81689cbf0dbc14c80d))

# [0.45.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.44.0...0.45.0) (2026-10-03)


### Bug Fixes

* **pfsense:** harden automatic egress discovery ([9218e75](https://github.com/AlbanAndrieu/nabla-compose/commit/9218e75d2ee1b7fc817e5a0296ff55ae0707bca5))


### Features

* **pfsense:** auto-discover FastAPI Cloud egress sources ([477abcb](https://github.com/AlbanAndrieu/nabla-compose/commit/477abcb8f0b6fb149a9dd439984d799ba455af5b))

# [0.44.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.43.0...0.44.0) (2026-10-03)


### Features

* **security:** intégrer security-audit, cadrer DSOMM et planifier OpenCRE ([#233](https://github.com/AlbanAndrieu/nabla-compose/issues/233)) ([8b166d8](https://github.com/AlbanAndrieu/nabla-compose/commit/8b166d8f476f099d2be609ba9ee907e8dbef43ac))

# [0.43.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.42.0...0.43.0) (2026-09-28)


### Bug Fixes

* **health:** observer le runtime Talos via TrueNAS ([#225](https://github.com/AlbanAndrieu/nabla-compose/issues/225)) ([c6e8256](https://github.com/AlbanAndrieu/nabla-compose/commit/c6e825677783fe2fe3f9368b0a5f8366354e3951))


### Features

* **catalog:** complete priority Backstage materialization ([#218](https://github.com/AlbanAndrieu/nabla-compose/issues/218)) ([75ed3ea](https://github.com/AlbanAndrieu/nabla-compose/commit/75ed3ea9aea27181239b6250d4d82762bb142b76))
* **migration:** coupler P0.3 secrets, Backstage et OpenCode ([#224](https://github.com/AlbanAndrieu/nabla-compose/issues/224)) ([cf17647](https://github.com/AlbanAndrieu/nabla-compose/commit/cf1764738c52bfd1da14e53553c0ecab67ade413))
* **ops:** local-first control-plane and catalog follow-up [skip ci] ([#226](https://github.com/AlbanAndrieu/nabla-compose/issues/226)) ([983fe55](https://github.com/AlbanAndrieu/nabla-compose/commit/983fe55bebd7382efd01248ea7fa3c6782cfe535))

# [0.42.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.41.0...0.42.0) (2026-09-23)


### Bug Fixes

* **qg:** reconcile local contract drift and bound failure output ([#212](https://github.com/AlbanAndrieu/nabla-compose/issues/212)) ([d63acc5](https://github.com/AlbanAndrieu/nabla-compose/commit/d63acc5858dfa2cc0defc1f4c0c376a68626162e))


### Features

* **catalog:** continue v2 BIA and parity hardening ([#216](https://github.com/AlbanAndrieu/nabla-compose/issues/216)) ([6845cb4](https://github.com/AlbanAndrieu/nabla-compose/commit/6845cb4a740347d1812e4e8d33b37876ae5b6ca9))
* **catalog:** continue v2 medium-wave materialization ([#217](https://github.com/AlbanAndrieu/nabla-compose/issues/217)) ([7df2ae8](https://github.com/AlbanAndrieu/nabla-compose/commit/7df2ae807bf792faaed6f4f92fe503ca7eb304df))
* **catalog:** prepare Backstage v2 parity pilot ([#215](https://github.com/AlbanAndrieu/nabla-compose/issues/215)) ([2e7a718](https://github.com/AlbanAndrieu/nabla-compose/commit/2e7a718d6b8eca57b180bc5f6f8956472bcee02f))
* **secrets:** enforce Vaultwarden first-wave runtime acceptance ([#213](https://github.com/AlbanAndrieu/nabla-compose/issues/213)) ([61432ec](https://github.com/AlbanAndrieu/nabla-compose/commit/61432ecb8529542a7341702e28cf3ae9a9b14435))
* **secrets:** rebase initialization control plane on 0.41.0 [skip ci] ([#210](https://github.com/AlbanAndrieu/nabla-compose/issues/210)) ([49ee00f](https://github.com/AlbanAndrieu/nabla-compose/commit/49ee00f20aa0ae60ff60803d8b8b093a0532800f))

# [0.41.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.40.0...0.41.0) (2026-09-19)


### Features

* **runtime:** harden reboot lifecycle and P0.3 secret normalization ([#209](https://github.com/AlbanAndrieu/nabla-compose/issues/209)) ([f98c815](https://github.com/AlbanAndrieu/nabla-compose/commit/f98c815fcb7048639ebef273c81bc3a25a18113c))

# [0.40.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.39.0...0.40.0) (2026-09-19)


### Features

* **runtime:** bootstrap security tooling and harden reboot health ([#208](https://github.com/AlbanAndrieu/nabla-compose/issues/208)) ([74813a4](https://github.com/AlbanAndrieu/nabla-compose/commit/74813a4b5dd0b30130ade5db49bad72152d3d35e))

# [0.39.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.38.2...0.39.0) (2026-09-19)


### Features

* **security:** migrate Plumber and add security tooling Compose stacks ([#207](https://github.com/AlbanAndrieu/nabla-compose/issues/207)) ([533a382](https://github.com/AlbanAndrieu/nabla-compose/commit/533a382db1865f137aa065ecee231a25bbcdbb45))

## [0.38.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.38.1...0.38.2) (2026-09-13)


### Bug Fixes

* **traefik:** remove legacy Vaultwarden public int DNS owner ([#203](https://github.com/AlbanAndrieu/nabla-compose/issues/203)) ([2b74c30](https://github.com/AlbanAndrieu/nabla-compose/commit/2b74c30bb3f54d8a048757223e2f1d009dd8dc8f))

## [0.38.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.38.0...0.38.1) (2026-09-13)


### Bug Fixes

* **truenas:** surface lifecycle failures after app mutations ([#202](https://github.com/AlbanAndrieu/nabla-compose/issues/202)) ([5a9be57](https://github.com/AlbanAndrieu/nabla-compose/commit/5a9be576b23fae577fbb6d55078fef151449a84d))

# [0.38.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.37.0...0.38.0) (2026-09-13)


### Features

* **security:** add Cyberbro with MCP integration ([#199](https://github.com/AlbanAndrieu/nabla-compose/issues/199)) ([73aa3cc](https://github.com/AlbanAndrieu/nabla-compose/commit/73aa3cccb1868582631fb0429d62a2ef731479d6))

# [0.37.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.36.0...0.37.0) (2026-09-12)


### Bug Fixes

* **security:** close alert 19 and harden TrueNAS bootstrap ([#197](https://github.com/AlbanAndrieu/nabla-compose/issues/197)) ([47d47fb](https://github.com/AlbanAndrieu/nabla-compose/commit/47d47fbfffbbb42412b1b7a623f809b00c1911d5))


### Features

* **infra:** prepare GitHub governance with OpenTofu ([#198](https://github.com/AlbanAndrieu/nabla-compose/issues/198)) ([3c48ee9](https://github.com/AlbanAndrieu/nabla-compose/commit/3c48ee9d6298636becde7f00d478733d34753678))

# [0.36.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.35.0...0.36.0) (2026-09-12)


### Features

* **network:** add Scanopy topology discovery ([#196](https://github.com/AlbanAndrieu/nabla-compose/issues/196)) ([760e2bf](https://github.com/AlbanAndrieu/nabla-compose/commit/760e2bfb1087d86f30b14771fdb436de543111a6))

# [0.35.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.5...0.35.0) (2026-09-12)


### Features

* **homelab:** add Docling and Joplin services ([#195](https://github.com/AlbanAndrieu/nabla-compose/issues/195)) ([f3eceb8](https://github.com/AlbanAndrieu/nabla-compose/commit/f3eceb8e429eb51676a38a4695005b490d6d4d59))

## [0.34.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.4...0.34.5) (2026-09-12)


### Bug Fixes

* **observability:** reconcile topology and Prometheus targets ([#193](https://github.com/AlbanAndrieu/nabla-compose/issues/193)) ([bfe110b](https://github.com/AlbanAndrieu/nabla-compose/commit/bfe110b462d6dc4f8bc4d78b185255978e2d5655))

## [0.34.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.3...0.34.4) (2026-09-11)


### Bug Fixes

* **runtime:** stabilize Sentry Kafka and Suricata rule bootstrap ([#192](https://github.com/AlbanAndrieu/nabla-compose/issues/192)) ([6c147f1](https://github.com/AlbanAndrieu/nabla-compose/commit/6c147f19f49c9243860b1f2fd37be753e15edf5c))

## [0.34.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.2...0.34.3) (2026-09-11)


### Bug Fixes

* **truenas:** make reboot preparation resumable and diagnose CSI/runtime orphans ([#190](https://github.com/AlbanAndrieu/nabla-compose/issues/190)) ([7345685](https://github.com/AlbanAndrieu/nabla-compose/commit/73456852caf2ecac848ed836ef1aa3d13c1c60ba))

## [0.34.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.1...0.34.2) (2026-09-11)


### Bug Fixes

* **pfsense:** own recovery diagnostics in nabla-compose ([#188](https://github.com/AlbanAndrieu/nabla-compose/issues/188)) ([1bae89b](https://github.com/AlbanAndrieu/nabla-compose/commit/1bae89b9dac43aceda3eaaf0adf3003627a3229a))

## [0.34.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.34.0...0.34.1) (2026-09-11)


### Bug Fixes

* **csi:** restore TrueNAS publishContext attach path ([#187](https://github.com/AlbanAndrieu/nabla-compose/issues/187)) ([1e4fc2b](https://github.com/AlbanAndrieu/nabla-compose/commit/1e4fc2b54a0c5ddf144e196b5094276c2c3fc60d))

# [0.34.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.33.1...0.34.0) (2026-09-11)


### Features

* **kubernetes:** prepare Vault Falco and Kubara tooling ([#186](https://github.com/AlbanAndrieu/nabla-compose/issues/186)) ([e33f8b6](https://github.com/AlbanAndrieu/nabla-compose/commit/e33f8b64ea6677798faa5aa6d193107d6669302a))

## [0.33.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.33.0...0.33.1) (2026-09-11)


### Bug Fixes

* **ci:** enforce local-first gates and diagnose CSI provisioning ([#185](https://github.com/AlbanAndrieu/nabla-compose/issues/185)) ([d059e83](https://github.com/AlbanAndrieu/nabla-compose/commit/d059e83128813ce7d1ef1aeae2f0aef6199fc727))

# [0.33.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.32.3...0.33.0) (2026-09-10)


### Features

* **kubernetes:** harden Zero Trust posture and agent workflow ([#184](https://github.com/AlbanAndrieu/nabla-compose/issues/184)) ([3aa42f9](https://github.com/AlbanAndrieu/nabla-compose/commit/3aa42f95adbc25bfae2d387b01fb2541ef7bf3e0))

## [0.32.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.32.2...0.32.3) (2026-09-10)


### Bug Fixes

* **scrutiny:** harden final dual-host acceptance ([#183](https://github.com/AlbanAndrieu/nabla-compose/issues/183)) ([42e9fbe](https://github.com/AlbanAndrieu/nabla-compose/commit/42e9fbee9ca2fbadd9e4a64bdf933c0c26a7c409))

## [0.32.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.32.1...0.32.2) (2026-09-10)


### Bug Fixes

* **csi:** allow TrueNAS node plugin through Pod Security ([#182](https://github.com/AlbanAndrieu/nabla-compose/issues/182)) ([1d51223](https://github.com/AlbanAndrieu/nabla-compose/commit/1d5122388dc911a122a2567009a748ef210d42ea))

## [0.32.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.32.0...0.32.1) (2026-09-10)


### Bug Fixes

* **scrutiny:** restore workstation collector compose ownership ([#181](https://github.com/AlbanAndrieu/nabla-compose/issues/181)) ([fdcbdbd](https://github.com/AlbanAndrieu/nabla-compose/commit/fdcbdbd7e2e2a61e47c2f2a7cd9e10434bfa7762))

# [0.32.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.31.4...0.32.0) (2026-09-10)


### Features

* **catalog:** export canonical monitoring contract ([#179](https://github.com/AlbanAndrieu/nabla-compose/issues/179)) ([d2a1286](https://github.com/AlbanAndrieu/nabla-compose/commit/d2a1286400be507ee29bb1955abd5233a9464896))

## [0.31.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.31.3...0.31.4) (2026-09-10)


### Bug Fixes

* **scrutiny:** pin compatible workstation collector ([#177](https://github.com/AlbanAndrieu/nabla-compose/issues/177)) ([99b418e](https://github.com/AlbanAndrieu/nabla-compose/commit/99b418e4bf1bdaab3da0f3c8f1287407cba0eefb))

## [0.31.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.31.2...0.31.3) (2026-09-09)


### Bug Fixes

* **runtime:** harden TrueNAS operator CSI and Scrutiny acceptance ([#175](https://github.com/AlbanAndrieu/nabla-compose/issues/175)) ([c0cb371](https://github.com/AlbanAndrieu/nabla-compose/commit/c0cb371b8959fa27280d036b16c236e0092e7c20))

## [0.31.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.31.1...0.31.2) (2026-09-09)


### Bug Fixes

* **scrutiny:** allow InfluxDB migration buckets ([#176](https://github.com/AlbanAndrieu/nabla-compose/issues/176)) ([0c94fd5](https://github.com/AlbanAndrieu/nabla-compose/commit/0c94fd57e50753c0d67e862249a4a38cafae0a75))

## [0.31.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.31.0...0.31.1) (2026-09-09)


### Bug Fixes

* **runtime:** recover Sentry Wazuh and InfluxDB ([#173](https://github.com/AlbanAndrieu/nabla-compose/issues/173)) ([92676f7](https://github.com/AlbanAndrieu/nabla-compose/commit/92676f7b519a05d2b4b7856cefd3e8c1eaa81ccf))

# [0.31.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.30.0...0.31.0) (2026-09-09)


### Bug Fixes

* **catalog:** align PostgreSQL dependency identity ([#172](https://github.com/AlbanAndrieu/nabla-compose/issues/172)) ([b12d74f](https://github.com/AlbanAndrieu/nabla-compose/commit/b12d74fd9923626bad3281808dc64056d5d8dcfd))


### Features

* **truenas:** install persistent operator tools ([#174](https://github.com/AlbanAndrieu/nabla-compose/issues/174)) ([d994967](https://github.com/AlbanAndrieu/nabla-compose/commit/d99496773b209822ee5947bab63a4b6daa73d17a))

# [0.30.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.29.3...0.30.0) (2026-09-09)


### Bug Fixes

* **ops:** finish Scrutiny workstation and Wazuh lifecycle ([#170](https://github.com/AlbanAndrieu/nabla-compose/issues/170)) ([38cdae3](https://github.com/AlbanAndrieu/nabla-compose/commit/38cdae336017bc1c0784795ea9340e45ff0285b2))


### Features

* **kubernetes:** add TrueNAS NFS CSI for Talos ([#168](https://github.com/AlbanAndrieu/nabla-compose/issues/168)) ([f2ea655](https://github.com/AlbanAndrieu/nabla-compose/commit/f2ea655651480027d575292b8c938424bdcffdd4))

## [0.29.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.29.2...0.29.3) (2026-09-09)


### Performance Improvements

* **sample:** prefer immutable release image on TrueNAS ([#171](https://github.com/AlbanAndrieu/nabla-compose/issues/171)) ([faa037f](https://github.com/AlbanAndrieu/nabla-compose/commit/faa037f89c384c48c47ce32e2b3af06af1986988))

## [0.29.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.29.1...0.29.2) (2026-09-09)


### Bug Fixes

* **observer:** make catalog drift comparison actionable ([#169](https://github.com/AlbanAndrieu/nabla-compose/issues/169)) ([2ea87b1](https://github.com/AlbanAndrieu/nabla-compose/commit/2ea87b18a71b32968746dd67f596c4f6dcc67ee0))

## [0.29.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.29.0...0.29.1) (2026-09-09)


### Bug Fixes

* **scrutiny:** complete TrueNAS SMART-aware cutover ([#167](https://github.com/AlbanAndrieu/nabla-compose/issues/167)) ([acb0d34](https://github.com/AlbanAndrieu/nabla-compose/commit/acb0d34e1bc9713e99b0c706c5906fbf11b2b3a5))

# [0.29.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.28.0...0.29.0) (2026-09-08)


### Features

* **kubernetes:** resume Talos P0 after Sentry convergence ([#157](https://github.com/AlbanAndrieu/nabla-compose/issues/157)) ([14abb0e](https://github.com/AlbanAndrieu/nabla-compose/commit/14abb0ee667befd72fa81fda42b415dddcb8f12b))

# [0.28.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.27.2...0.28.0) (2026-09-08)


### Bug Fixes

* **ops:** align TrueNAS observer RBAC and Kubara ingress ([#153](https://github.com/AlbanAndrieu/nabla-compose/issues/153)) ([605a01d](https://github.com/AlbanAndrieu/nabla-compose/commit/605a01d5326497a224c4841e02ce4f6cf4a9e6e1))


### Features

* **diagnostics:** keep large checks compact in terminals ([#154](https://github.com/AlbanAndrieu/nabla-compose/issues/154)) ([7b9fa50](https://github.com/AlbanAndrieu/nabla-compose/commit/7b9fa5023004178babd645c9f2fe790382793bf7))

# [0.27.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.26.0...0.27.0) (2026-09-08)


### Features

* **ops:** harden TrueNAS observer and Kubernetes P0 gates ([#150](https://github.com/AlbanAndrieu/nabla-compose/issues/150)) ([3bd1ac4](https://github.com/AlbanAndrieu/nabla-compose/commit/3bd1ac46c1d2c1d2ff5d4100c2d449b3ea5cb15e))

# [0.26.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.25.3...0.26.0) (2026-09-08)


### Features

* **ops:** stabilize Talos Wazuh and Scrutiny gates ([#151](https://github.com/AlbanAndrieu/nabla-compose/issues/151)) ([d00e383](https://github.com/AlbanAndrieu/nabla-compose/commit/d00e383a319f3ac45f17db0b7f2f50a041a5a091))

## [0.25.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.25.2...0.25.3) (2026-09-08)


### Bug Fixes

* **talos:** recover VMs automatically after TrueNAS reboot ([#149](https://github.com/AlbanAndrieu/nabla-compose/issues/149)) ([0f6b15b](https://github.com/AlbanAndrieu/nabla-compose/commit/0f6b15b6b1345b0d860ca0b9eab07f86ff360cdc))

## [0.25.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.25.1...0.25.2) (2026-09-08)


### Bug Fixes

* **ci:** repair post-143 pre-commit gate ([#148](https://github.com/AlbanAndrieu/nabla-compose/issues/148)) ([7a1dfef](https://github.com/AlbanAndrieu/nabla-compose/commit/7a1dfefaad05234bc4081913601ef81d91a9e8a5))

## [0.25.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.25.0...0.25.1) (2026-09-08)


### Bug Fixes

* **truenas:** stabilize pfSense probes, Sentry and Wazuh ([#143](https://github.com/AlbanAndrieu/nabla-compose/issues/143)) ([48e91f0](https://github.com/AlbanAndrieu/nabla-compose/commit/48e91f0762f36897570017380de47ef19adc1bbd))

# [0.25.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.24.0...0.25.0) (2026-09-08)


### Features

* **talos:** start Kubernetes FastAPI acceptance gate ([#145](https://github.com/AlbanAndrieu/nabla-compose/issues/145)) ([754562a](https://github.com/AlbanAndrieu/nabla-compose/commit/754562a52b2c5c3d212551a96e3b4ca35b9a43d6))

# [0.24.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.6...0.24.0) (2026-09-08)


### Features

* **sentry:** diagnose TrueNAS DEPLOYING lifecycle ([#146](https://github.com/AlbanAndrieu/nabla-compose/issues/146)) ([af19e6e](https://github.com/AlbanAndrieu/nabla-compose/commit/af19e6e3fb59ab3f585164f3092ab6994560bbd5))

## [0.23.6](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.5...0.23.6) (2026-09-08)


### Bug Fixes

* **sample:** activate TrueNAS observer allowlist ([#144](https://github.com/AlbanAndrieu/nabla-compose/issues/144)) ([82e3402](https://github.com/AlbanAndrieu/nabla-compose/commit/82e3402374ca949ff7b4455219f410a6d7496afc))

## [0.23.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.4...0.23.5) (2026-09-08)


### Bug Fixes

* **pfsense:** make PHP-FPM worker validation portable ([#142](https://github.com/AlbanAndrieu/nabla-compose/issues/142)) ([27f789a](https://github.com/AlbanAndrieu/nabla-compose/commit/27f789a1594a146b146cf54be130c36928189e37))

## [0.23.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.3...0.23.4) (2026-09-08)


### Bug Fixes

* **pfsense:** support non-executable PHP-FPM generator ([#141](https://github.com/AlbanAndrieu/nabla-compose/issues/141)) ([a26d7fc](https://github.com/AlbanAndrieu/nabla-compose/commit/a26d7fcc16ea486120b11ba10a8fecbd3e5b6032))

## [0.23.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.2...0.23.3) (2026-09-08)


### Bug Fixes

* **garage:** align WebUI presentation catalog ([#140](https://github.com/AlbanAndrieu/nabla-compose/issues/140)) ([e48851b](https://github.com/AlbanAndrieu/nabla-compose/commit/e48851b2d94f66facc8959f53e014667e7fb6098))

## [0.23.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.1...0.23.2) (2026-09-08)


### Bug Fixes

* **truenas:** diagnose OpenRAG and refresh local sample ([#139](https://github.com/AlbanAndrieu/nabla-compose/issues/139)) ([044ab3c](https://github.com/AlbanAndrieu/nabla-compose/commit/044ab3c96cf58e1c28868eb1b0848f9031f92f3a))

## [0.23.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.23.0...0.23.1) (2026-09-08)


### Bug Fixes

* **observability:** stop cAdvisor auto-restart and plan shared services ([#137](https://github.com/AlbanAndrieu/nabla-compose/issues/137)) ([43fda83](https://github.com/AlbanAndrieu/nabla-compose/commit/43fda83f83d1ccdcd8aa55b363b24cda2006a9e7))

# [0.23.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.22.3...0.23.0) (2026-09-08)


### Features

* **keycloak:** migrate to repository runtime with shared PostgreSQL ([#136](https://github.com/AlbanAndrieu/nabla-compose/issues/136)) ([be43fef](https://github.com/AlbanAndrieu/nabla-compose/commit/be43fefc74251398376a050d17ce538530ed6958))

## [0.22.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.22.2...0.22.3) (2026-09-08)


### Bug Fixes

* **truenas:** recover missing apps and runtime compose ([#135](https://github.com/AlbanAndrieu/nabla-compose/issues/135)) ([ba858f7](https://github.com/AlbanAndrieu/nabla-compose/commit/ba858f71bcea7dac6ff266f636774770aa52ade4))

## [0.22.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.22.1...0.22.2) (2026-09-08)


### Bug Fixes

* **runtime:** recover Akvorado CrowdSec and exporter monitoring ([#134](https://github.com/AlbanAndrieu/nabla-compose/issues/134)) ([84db670](https://github.com/AlbanAndrieu/nabla-compose/commit/84db67044317dd618dffee159baae9456b24e2a0))

## [0.22.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.22.0...0.22.1) (2026-09-08)


### Bug Fixes

* **traefik:** isolate legacy DDNS updater ([#133](https://github.com/AlbanAndrieu/nabla-compose/issues/133)) ([56fa74d](https://github.com/AlbanAndrieu/nabla-compose/commit/56fa74d343417597c8717004a0982c5bd120cb91))

# [0.22.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.21.1...0.22.0) (2026-09-08)


### Features

* **ci:** add agent-first pre-build quality gate ([#132](https://github.com/AlbanAndrieu/nabla-compose/issues/132)) ([54160a8](https://github.com/AlbanAndrieu/nabla-compose/commit/54160a80344fdc139b62fb0b4af8341be6d3b2be))

## [0.21.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.21.0...0.21.1) (2026-09-07)


### Bug Fixes

* **catalog:** bind 2FAuth and Open WebUI to TrueNAS runtime ([#131](https://github.com/AlbanAndrieu/nabla-compose/issues/131)) ([2a0ecf1](https://github.com/AlbanAndrieu/nabla-compose/commit/2a0ecf149cddd875363e97a2fb1b2a48164d2445))

# [0.21.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.20.1...0.21.0) (2026-09-07)


### Features

* **k8s:** prepare FastAPI smoke, CSI preflight and infra secrets ([#130](https://github.com/AlbanAndrieu/nabla-compose/issues/130)) ([f9e508e](https://github.com/AlbanAndrieu/nabla-compose/commit/f9e508e5fde70291422eea091dc811f0d9f9d63f))

## [0.20.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.20.0...0.20.1) (2026-09-07)


### Bug Fixes

* **truenas:** stabilize Graylog and OpenRAG runtime ([#129](https://github.com/AlbanAndrieu/nabla-compose/issues/129)) ([9c77098](https://github.com/AlbanAndrieu/nabla-compose/commit/9c77098b7b85856fd083f13f9063c6dfa88834aa))

# [0.20.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.19.0...0.20.0) (2026-09-07)


### Features

* **truenas:** reconcile runtime health and service catalog ([#128](https://github.com/AlbanAndrieu/nabla-compose/issues/128)) ([292246d](https://github.com/AlbanAndrieu/nabla-compose/commit/292246d11c24de7278b119d271a584a9f180ba5f))

# [0.19.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.18.1...0.19.0) (2026-09-07)


### Features

* **access:** verify Sentry with Cloudflare Service Auth ([#125](https://github.com/AlbanAndrieu/nabla-compose/issues/125)) ([e532993](https://github.com/AlbanAndrieu/nabla-compose/commit/e532993948b9b3b8e7d187e970f912534196f9c7))

## [0.18.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.18.0...0.18.1) (2026-09-07)


### Bug Fixes

* **pfsense:** codify stabilized memory posture ([#127](https://github.com/AlbanAndrieu/nabla-compose/issues/127)) ([26ed0eb](https://github.com/AlbanAndrieu/nabla-compose/commit/26ed0eb03d1494a5a04cacd690941b6a49497710))
* **pyroscope:** persist v2 filesystem storage ([#124](https://github.com/AlbanAndrieu/nabla-compose/issues/124)) ([1d01f33](https://github.com/AlbanAndrieu/nabla-compose/commit/1d01f335504885f4de6b98c1c4310adcd69c12e1))

# [0.18.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.17.0...0.18.0) (2026-09-07)


### Bug Fixes

* **sample:** harden homelab internal dependency probes ([#123](https://github.com/AlbanAndrieu/nabla-compose/issues/123)) ([87afe76](https://github.com/AlbanAndrieu/nabla-compose/commit/87afe76af22eb6813276112f8ff411ce968c1e04))


### Features

* **mcp:** add self-hosted Sentry inspector ([#120](https://github.com/AlbanAndrieu/nabla-compose/issues/120)) ([3664d40](https://github.com/AlbanAndrieu/nabla-compose/commit/3664d40c2475a9f502487e2c044fe6525d92922d))

# [0.17.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.16.1...0.17.0) (2026-09-07)


### Features

* **pihole:** migrate native app to repository Compose ([#122](https://github.com/AlbanAndrieu/nabla-compose/issues/122)) ([7c3510c](https://github.com/AlbanAndrieu/nabla-compose/commit/7c3510c2b2608bbd06df36f3520111cdb8e51e2c))

## [0.16.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.16.0...0.16.1) (2026-09-07)


### Bug Fixes

* **sentry:** mark runtime smoke test executable ([#118](https://github.com/AlbanAndrieu/nabla-compose/issues/118)) ([4ac3259](https://github.com/AlbanAndrieu/nabla-compose/commit/4ac32592d8c69d3e8f106feaa3554a5bf0708e94))

# [0.16.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.7...0.16.0) (2026-09-07)


### Features

* **sentry:** deploy self-hosted 26.8 errors-only stack ([#117](https://github.com/AlbanAndrieu/nabla-compose/issues/117)) ([ff2232d](https://github.com/AlbanAndrieu/nabla-compose/commit/ff2232d51f037b092d1350cffed9406d4ec21fdb))

## [0.15.7](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.6...0.15.7) (2026-09-07)


### Bug Fixes

* **ntopng:** require dedicated ClickHouse identity ([#116](https://github.com/AlbanAndrieu/nabla-compose/issues/116)) ([4da44b1](https://github.com/AlbanAndrieu/nabla-compose/commit/4da44b15de0d7587315e5bb8b6a50050589b1f42))

## [0.15.6](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.5...0.15.6) (2026-09-06)


### Bug Fixes

* **langfuse:** probe container hostname for healthchecks ([#115](https://github.com/AlbanAndrieu/nabla-compose/issues/115)) ([42cf6be](https://github.com/AlbanAndrieu/nabla-compose/commit/42cf6be99f05a80290f3311c8c1180339bd42211))

## [0.15.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.4...0.15.5) (2026-09-06)


### Bug Fixes

* **langfuse:** grant ClickHouse ALTER SETTINGS ([#114](https://github.com/AlbanAndrieu/nabla-compose/issues/114)) ([59aeff9](https://github.com/AlbanAndrieu/nabla-compose/commit/59aeff937fe4166ef8720556aa86ecbe0a3b167d))

## [0.15.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.3...0.15.4) (2026-09-06)


### Bug Fixes

* **langfuse:** gate worker on runtime readiness ([#113](https://github.com/AlbanAndrieu/nabla-compose/issues/113)) ([c91f71f](https://github.com/AlbanAndrieu/nabla-compose/commit/c91f71f0021a225fc12465f99363622bf2dad862))

## [0.15.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.2...0.15.3) (2026-09-06)


### Bug Fixes

* **clickhouse:** enable SQL access management ([#112](https://github.com/AlbanAndrieu/nabla-compose/issues/112)) ([9ec56b2](https://github.com/AlbanAndrieu/nabla-compose/commit/9ec56b25138211c76d1284b1d20cc81402271045))

## [0.15.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.1...0.15.2) (2026-09-06)


### Bug Fixes

* **sample:** document and verify TrueNAS WebSocket source allowlist ([#111](https://github.com/AlbanAndrieu/nabla-compose/issues/111)) ([9a8b8cc](https://github.com/AlbanAndrieu/nabla-compose/commit/9a8b8cc3b98260d409287abceb06e4c3e47fdbd7))

## [0.15.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.15.0...0.15.1) (2026-09-06)


### Bug Fixes

* **clickhouse:** isolate Langfuse on shared database ([#110](https://github.com/AlbanAndrieu/nabla-compose/issues/110)) ([415ec3c](https://github.com/AlbanAndrieu/nabla-compose/commit/415ec3c438749a6107dbdbfb686bd63de16563d3))

# [0.15.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.5...0.15.0) (2026-09-06)


### Features

* **langfuse:** install v4 on fresh isolated state ([#109](https://github.com/AlbanAndrieu/nabla-compose/issues/109)) ([7f77314](https://github.com/AlbanAndrieu/nabla-compose/commit/7f77314e514c920b7ef0ef843a47de5223b7f3b1))

## [0.14.5](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.4...0.14.5) (2026-09-06)


### Bug Fixes

* **security:** keep Garage administration private ([#108](https://github.com/AlbanAndrieu/nabla-compose/issues/108)) ([d361eae](https://github.com/AlbanAndrieu/nabla-compose/commit/d361eaea1b8720e1ec3b3e376912259c6e2842aa))

## [0.14.4](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.3...0.14.4) (2026-09-06)


### Bug Fixes

* **langfuse:** document safe v4 schema rewind ([#107](https://github.com/AlbanAndrieu/nabla-compose/issues/107)) ([fd93f10](https://github.com/AlbanAndrieu/nabla-compose/commit/fd93f10e4333d301a48e89c75d531a90f001fe89))

## [0.14.3](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.2...0.14.3) (2026-09-06)


### Bug Fixes

* **security:** keep internal DNS private and remove Docker proxy exposure debt ([#106](https://github.com/AlbanAndrieu/nabla-compose/issues/106)) ([45bc9c7](https://github.com/AlbanAndrieu/nabla-compose/commit/45bc9c719582327b089f780a0233946c9816d6d8))

## [0.14.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.1...0.14.2) (2026-09-06)


### Bug Fixes

* **truenas:** harden runtime recovery follow-up ([#105](https://github.com/AlbanAndrieu/nabla-compose/issues/105)) ([de1edab](https://github.com/AlbanAndrieu/nabla-compose/commit/de1edab49e1ee6dd08f4f22716c4b04750d3297d))

## [0.14.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.14.0...0.14.1) (2026-09-06)


### Bug Fixes

* **ingress:** align FastAPI Sample with Cloudflare Tunnel and internal DNS ([#104](https://github.com/AlbanAndrieu/nabla-compose/issues/104)) ([059d658](https://github.com/AlbanAndrieu/nabla-compose/commit/059d658e770fffd269353961ad144124a4c59f9c))

# [0.14.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.13.0...0.14.0) (2026-09-06)


### Features

* **observability:** derive service signals from Gatus ([#102](https://github.com/AlbanAndrieu/nabla-compose/issues/102)) ([c6347b4](https://github.com/AlbanAndrieu/nabla-compose/commit/c6347b4fadc799b06438e1a53492c3b205b1f657))

# [0.13.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.12.2...0.13.0) (2026-09-06)


### Features

* **ingress:** expose FastAPI Sample through Traefik and AutoXpose DNS ([#103](https://github.com/AlbanAndrieu/nabla-compose/issues/103)) ([95e5950](https://github.com/AlbanAndrieu/nabla-compose/commit/95e595059f75ad6dd9da5dfd163224ff49545ebb))

## [0.12.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.12.1...0.12.2) (2026-09-06)


### Bug Fixes

* **observability:** harden pfSense and monitoring integration ([#97](https://github.com/AlbanAndrieu/nabla-compose/issues/97)) ([3c29215](https://github.com/AlbanAndrieu/nabla-compose/commit/3c292156fa51d4a07ec1ba0b11552be997ede945))

## [0.12.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.12.0...0.12.1) (2026-09-06)


### Bug Fixes

* **homelab:** bootstrap shared network and align pfSense policy ([#101](https://github.com/AlbanAndrieu/nabla-compose/issues/101)) ([9498a2f](https://github.com/AlbanAndrieu/nabla-compose/commit/9498a2f2869f45071f5af86c98f363772323ecd1))

# [0.12.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.11.0...0.12.0) (2026-09-06)


### Features

* **gatus:** expose synthetic service metrics ([#98](https://github.com/AlbanAndrieu/nabla-compose/issues/98)) ([6cb066a](https://github.com/AlbanAndrieu/nabla-compose/commit/6cb066abfc2de8349d068ca7b9b67e4d11e520bc))
* **talos:** harden cluster validation and network smoke ([#100](https://github.com/AlbanAndrieu/nabla-compose/issues/100)) ([9868679](https://github.com/AlbanAndrieu/nabla-compose/commit/98686799b31d8ef466e7d006aec2cf833d58cd2e))

# [0.11.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.10.1...0.11.0) (2026-09-06)


### Features

* **catalog:** add NIST CSF security function contract ([#96](https://github.com/AlbanAndrieu/nabla-compose/issues/96)) ([0f55a70](https://github.com/AlbanAndrieu/nabla-compose/commit/0f55a70748d1f4f837a1787ba1dc477b5ea0d198))

## [0.10.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.10.0...0.10.1) (2026-09-06)


### Bug Fixes

* **talos:** preserve cluster validator executable mode ([#93](https://github.com/AlbanAndrieu/nabla-compose/issues/93)) ([9fdc0e6](https://github.com/AlbanAndrieu/nabla-compose/commit/9fdc0e6ced1e1298895a2ccc1c3552d8f1e1b87d))
* **talos:** restore validator executable bit ([#92](https://github.com/AlbanAndrieu/nabla-compose/issues/92)) ([75481d5](https://github.com/AlbanAndrieu/nabla-compose/commit/75481d5246ea4536ee5cc81615d5a23f171f4802))

# [0.10.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.9.0...0.10.0) (2026-09-06)


### Features

* **catalog:** add service role and criticality contract ([#91](https://github.com/AlbanAndrieu/nabla-compose/issues/91)) ([ad1fb4d](https://github.com/AlbanAndrieu/nabla-compose/commit/ad1fb4d011074b9d515d82457b52ab9294141391))

# [0.9.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.8.0...0.9.0) (2026-09-06)


### Features

* **observability:** monitor TrueNAS and harden Talos health ([#90](https://github.com/AlbanAndrieu/nabla-compose/issues/90)) ([0fed760](https://github.com/AlbanAndrieu/nabla-compose/commit/0fed760598fc3d64e9efd476b0a69c42dbf05408))

# [0.8.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.7.0...0.8.0) (2026-09-06)


### Features

* **talos:** continue cluster bootstrap and homelab hardening ([#87](https://github.com/AlbanAndrieu/nabla-compose/issues/87)) ([3776860](https://github.com/AlbanAndrieu/nabla-compose/commit/37768600ea2a411af2d4274bc0621e0293c72de0))

# [0.7.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.6.0...0.7.0) (2026-09-05)


### Features

* **sample:** harden TrueNAS local runtime dependencies ([#89](https://github.com/AlbanAndrieu/nabla-compose/issues/89)) ([727be01](https://github.com/AlbanAndrieu/nabla-compose/commit/727be01bd2dd8c9c78a0f863ad311f0459b90fcd))

# [0.6.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.5.0...0.6.0) (2026-09-05)


### Features

* **sample:** add local FastAPI Sample deployment ([#88](https://github.com/AlbanAndrieu/nabla-compose/issues/88)) ([da54c6d](https://github.com/AlbanAndrieu/nabla-compose/commit/da54c6d920d1f89e8db0c4501366ebc0fc80e354))

# [0.5.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.4.0...0.5.0) (2026-09-05)


### Features

* **observability:** centralize pfSense and application logs ([#85](https://github.com/AlbanAndrieu/nabla-compose/issues/85)) ([e561ab5](https://github.com/AlbanAndrieu/nabla-compose/commit/e561ab5a6565519acf274f89065f2dc2f7d2a243))

# [0.4.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.3.2...0.4.0) (2026-09-05)


### Features

* **talos:** prepare TrueNAS Kubernetes bootstrap ([#86](https://github.com/AlbanAndrieu/nabla-compose/issues/86)) ([244412e](https://github.com/AlbanAndrieu/nabla-compose/commit/244412eeeb4e1bcf8a6f7eb4bf0f3256bc22499f))

## [0.3.2](https://github.com/AlbanAndrieu/nabla-compose/compare/0.3.1...0.3.2) (2026-09-05)


### Bug Fixes

* **garage:** align bootstrap env and admin preflight ([#84](https://github.com/AlbanAndrieu/nabla-compose/issues/84)) ([64632f5](https://github.com/AlbanAndrieu/nabla-compose/commit/64632f59337a52876784349c1917c87715376bcf))

## [0.3.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.3.0...0.3.1) (2026-09-05)


### Bug Fixes

* **state:** make Garage backend bootstrap safe ([#83](https://github.com/AlbanAndrieu/nabla-compose/issues/83)) ([6f8b95d](https://github.com/AlbanAndrieu/nabla-compose/commit/6f8b95dbd3ce1098e438e417e85a270ab7f85844))

# [0.3.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.2.0...0.3.0) (2026-09-03)


### Features

* **catalog:** emit authoritative runtime placement ([#81](https://github.com/AlbanAndrieu/nabla-compose/issues/81)) ([f459cb8](https://github.com/AlbanAndrieu/nabla-compose/commit/f459cb809de62fc75dd980f2c45082b3f42bfefa))

# [0.2.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.1.1...0.2.0) (2026-09-03)


### Features

* **catalog:** add hostedBy placement relation capability ([#80](https://github.com/AlbanAndrieu/nabla-compose/issues/80)) ([1e2d946](https://github.com/AlbanAndrieu/nabla-compose/commit/1e2d9465b0ee773bb588ac73cefd84f9c9582d8e))

## [0.1.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.1.0...0.1.1) (2026-09-01)


### Bug Fixes

* **garage:** make Traefik ingress topology authoritative ([#75](https://github.com/AlbanAndrieu/nabla-compose/issues/75)) ([6c08a81](https://github.com/AlbanAndrieu/nabla-compose/commit/6c08a81467a3f483651d53212cf0297bb8afa38e))

# [0.1.0](https://github.com/AlbanAndrieu/nabla-compose/compare/0.0.1...0.1.0) (2026-09-01)


### Features

* **infra:** stabilize Garage, TrueNAS and Talos bootstrap ([#73](https://github.com/AlbanAndrieu/nabla-compose/issues/73)) ([8233a78](https://github.com/AlbanAndrieu/nabla-compose/commit/8233a78850166de4e3ccdf2eb92ae6ca3fa2921b))

## [0.0.1](https://github.com/AlbanAndrieu/nabla-compose/compare/0.0.0...0.0.1) (2026-08-30)


### Bug Fixes

* **release:** bootstrap 0.0.1 semantic release ([#72](https://github.com/AlbanAndrieu/nabla-compose/issues/72)) ([c4de831](https://github.com/AlbanAndrieu/nabla-compose/commit/c4de8315d6cf6931d42ebe3d8419bf8700b49dfd))

# Changelog

All notable changes to `nabla-compose` are recorded here by semantic-release from Conventional Commits.

The first automated GitHub release is bootstrapped as `0.0.1`.
