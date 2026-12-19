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
responsabilités, blocages et reçus. Pour les lots DECEPTION/AISEC migrés,
`changes/<id>/tasks.md` est le seul backlog détaillé ; conserver les IDs
TP/HP/W15/AISEC/A9 et les preuves historiques sans recréer de tâches.
Écrire les propositions, décisions et scénarios en français ; seuls les
mots clés syntaxiques OpenSpec restent en anglais. Le CLI valide la
structure, pas la sécurité ni la réalité du runtime.

Aucune modification de service, d'identité, de réseau, d'OS ou activation
issue de cette initialisation. Appliquer les gates locales et les PR Draft.

## Règle des agents

Déplacée depuis `AGENTS.md` (limite de 110 lignes), texte inchangé :

Pour un item migré H04/H10/HP/TP/W15/AISEC/A9 concernant ce dépôt, la roadmap
reste l'index de sélection et des preuves ; les tâches détaillées et leur
critère de sortie sont dans le changement OpenSpec lié. Lire sa proposition,
sa conception, sa spec et ses tâches avant tout code ; traiter la première
tâche non cochée compatible avec la priorité et les dépendances. Ne pas
réimplémenter une tâche déjà reçue. Exécuter la validation OpenSpec locale
selon ce mode d'emploi, puis les gates natives ; si
le CLI ou un contrôle manque, noter NOT_RUN. Archiver uniquement après
réception revue et sans fusion automatique. Aucun skill externe ou apply
implicite. Ce périmètre n'altère pas les autres roadmaps.
