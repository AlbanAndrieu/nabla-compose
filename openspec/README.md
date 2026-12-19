# OpenSpec — mode d'emploi du dépôt

Le CLI est épinglé à **2.4.1** dans `tooling/package-lock.json`. Node.js
22.20+ (Node 24 recommandé, conformément au toolchain Nabla). Les commandes
s'exécutent depuis la racine du checkout isolé, sans installation globale :

```bash
npm ci --prefix openspec/tooling --ignore-scripts --no-audit --no-fund
export OPENSPEC_TELEMETRY=0
./openspec/tooling/node_modules/.bin/openspec --version
./openspec/tooling/node_modules/.bin/openspec init --tools none --scope project --no-animation
./openspec/tooling/node_modules/.bin/openspec list
./openspec/tooling/node_modules/.bin/openspec validate --all --strict
```

`init` conserve le config existant ; aucune installation de skills globaux.
Les agents suivent `AGENTS.md` et les skills déjà revus. Ne pas exécuter
`archive` tant que les tâches et la preuve de réception du changement ne
sont pas terminées. Une spec dans `changes/` est une cible, non l'état
déployé. Les specs acceptées rejoignent `specs/` lors de l'archivage revu.

Les roadmaps restent les index des priorités, identifiants historiques,
responsabilités, blocages et reçus. Pour tous les lots migrés,
`changes/<id>/tasks.md` est le seul backlog détaillé ; conserver les IDs
TP/HP/W15/AISEC/A9 et les preuves historiques sans recréer de tâches.
Écrire les propositions, décisions et scénarios en français ; seuls les
mots clés syntaxiques OpenSpec restent en anglais. Le CLI valide la
structure, pas la sécurité ni la réalité du runtime.

Aucune modification de service, d'identité, de réseau, d'OS ou activation
issue de cette initialisation. Appliquer les gates locales et les PR Draft.

## Correspondance des chantiers restants — 19 décembre 2026

La [roadmap canonique](../docs/roadmap-portfolio.md) conserve l'ordre, les preuves historiques et les blocages. Les liens suivants sont le backlog détaillé, pas un nouveau plan de déploiement.

| Chantiers | Changement OpenSpec |
| --- | --- |
| H17 | [receive-catalog-v2-h17](changes/receive-catalog-v2-h17/tasks.md) |
| H05/H14 | [receive-observability-h05-h14](changes/receive-observability-h05-h14/tasks.md) |
| H13/CRYPTO-03a–08 | [receive-ctem-crypto-h13](changes/receive-ctem-crypto-h13/tasks.md) |
| H03/H09/H16/H02 résiduel | [receive-secret-identity-h03-h09-h16](changes/receive-secret-identity-h03-h09-h16/tasks.md) |
| H10/TP-05/TP-08 | [receive-operational-profiles-h10](changes/receive-operational-profiles-h10/tasks.md) |
| H11/H20/PT-01/SF-04/05 | [receive-factory-governance-h11-h20](changes/receive-factory-governance-h11-h20/tasks.md) |
| H12/H21 | [receive-ai-support-freshrss-h12-h21](changes/receive-ai-support-freshrss-h12-h21/tasks.md) |
| H19→H18 | [receive-haos-iot-h19-h18](changes/receive-haos-iot-h19-h18/tasks.md) |
| H08 (non urgent) | [review-platform-resources-h08](changes/review-platform-resources-h08/tasks.md) |
| H04 résidu WAN (hors lab privé) | [receive-wan-controls-h04](changes/receive-wan-controls-h04/tasks.md) |
| H04/HP/TP | [complete-deception-components](changes/complete-deception-components/tasks.md) |
| H04/H10/TP | [complete-deception-profile](changes/complete-deception-profile/tasks.md) |
| AISEC | [add-ai-security-lab](changes/add-ai-security-lab/tasks.md) |

H01/H02 : gates CSI et backup déjà reçues, reliquat H02 identité dans H03. H06 : FastAPI propriétaire (UI Cloud/OWNER). H07 pfSense suspendu, H15 média/VPN différé, IPv6 Freebox/R7000 différé : pas de tâche active ni réactivation. H08 non urgent, à arbitrer. TP-09/HP-08/09/12 restent conditionnels dans DECEPTION. H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18 reste l'ordre global. H11/H12/H14/H20/H21 sous dépendances, pas de réordonnancement.

## Règles pour les agents

Pour tout item migré concernant ce dépôt (index dans openspec/README.md), la roadmap
reste l'index de sélection et des preuves ; les tâches détaillées et leur
critère de sortie sont dans le changement OpenSpec lié. Lire sa proposition,
sa conception, sa spec et ses tâches avant tout code ; traiter la première
tâche non cochée compatible avec la priorité et les dépendances. Ne pas
réimplémenter une tâche déjà reçue. Exécuter la validation OpenSpec locale
selon [le mode d'emploi](openspec/README.md), puis les gates natives ; si
le CLI ou un contrôle manque, noter NOT_RUN. Archiver uniquement après
réception revue et sans fusion automatique. Aucun skill externe ou apply
implicite. Les items différés et reçus ne deviennent pas des tâches actives par cette migration.
