# pfSense shell and operator commands

## pfSense shell: csh/tcsh rules

Do **not** use Bourne syntax such as:

```sh
WAN_IF="$(command)"
```

On pfSense `csh`/`tcsh`, this can fail with:

```text
Illegal variable name.
```

Use backticks with `set` for shell variables:

```csh
set WAN_IF = `php -r 'require_once("/etc/inc/interfaces.inc"); echo get_real_interface("wan");'`
set LAN_IF = `php -r 'require_once("/etc/inc/interfaces.inc"); echo get_real_interface("lan");'`

echo "WAN=$WAN_IF"
echo "LAN=$LAN_IF"
```

Or resolve both without storing them:

```csh
php -r 'require_once("/etc/inc/interfaces.inc"); echo "WAN=", get_real_interface("wan"), PHP_EOL, "LAN=", get_real_interface("lan"), PHP_EOL;'
```

Important: every `php -r` invocation is a new PHP process. Load `interfaces.inc` and call `get_real_interface()` in the **same invocation**. Separate commands do not share loaded functions.

For environment variables in `csh`/`tcsh`, use `setenv`:

```csh
setenv PFSENSE_API_URL "https://home.albandrieu.com:10443"
setenv PFSENSE_POSTURE_API_KEY "<redacted posture key>"
setenv PFSENSE_SECURITY_API_KEY "<redacted security key>"
```

On a bash/zsh workstation use normal `export` instead. Never echo the actual key values.

### Copy/paste-safe command contract

The interactive pfSense shell is `tcsh`/csh. Commands sent to an operator in
chat must be safe to paste into that shell.

Rules:

- Prefer **one command per code block**.
- Prefer **single-line commands** for loops, compound tests and pipelines.
- Do not send a multiline single-quoted `/bin/sh -c '...'` body unless the user
  explicitly asks for a script file.
- Avoid trailing `\` continuations in operator-facing commands when an
  equivalent one-liner is reasonable; pasted newlines and duplicated fragments
  are a recurring failure mode.
- When Bourne/POSIX syntax is useful, run it explicitly through
  `/bin/sh -c '...'`.
- Remember that unmatched globs in `tcsh` fail with `No match`; use
  `/bin/sh -c` plus `2>/dev/null` for optional paths.
- Never concatenate several independent commands into one pasted block when a
  typo could transform a pathname (for example `/conf/config.xmlsed`).
- For read-only discovery, use bounded output such as `tail`, targeted
  `grep`, and filtered `tcpdump` rather than dumping entire logs/rulesets.

Portable loop example for pfBlockerNG feed sizing:

```csh
/bin/sh -c 'for f in /var/db/pfblockerng/dnsblorig/*; do [ -f "$f" ] || continue; lines=$(wc -l < "$f"); bytes=$(stat -f %z "$f"); printf "%10d lines %10d bytes  %s\n" "$lines" "$bytes" "$(basename "$f")"; done'
```

Equivalent processed-list inventory:

```csh
/bin/sh -c 'for f in /var/db/pfblockerng/dnsbl/*; do [ -f "$f" ] || continue; lines=$(wc -l < "$f"); bytes=$(stat -f %z "$f"); printf "%10d lines %10d bytes  %s\n" "$lines" "$bytes" "$(basename "$f")"; done'
```

## Sorties des scripts pfSense depuis la workstation

Pour chaque nouveau diagnostic Bash pfSense exécuté depuis Ubuntu :

- Charger `scripts/pfsense/console.sh` **uniquement dans le Bash local**
  après `set -euo pipefail`.
- Ajouter `pfsense_ui_banner` avant l'appel et envoyer la sortie
  collectée par `ssh ... <<'REMOTE' | pfsense_ui_render`.
  Le code distant reste POSIX `/bin/sh`, sans dépendance ni ANSI.
- Préserver le code de retour grâce à `pipefail`.
  Ne jamais présenter « PASS » si l'exécution SSH a échoué.
- En TTY, privilégier les sections courtes et un résumé borné :
  ✅ succès vérifié, ⚠️ état inconclusif, ❌ erreur observée.
  Une donnée historique OOM ne doit pas être promue en panne actuelle.
- En pipe, fichier, JSON/CSV ou CI, conserver **exactement** la sortie
  machine. Respecter `NO_COLOR`, `TERM=dumb`,
  `PFSENSE_COLOR=never` et les niveaux
  `PFSENSE_OUTPUT=raw|compact|verbose`.
- Ne pas sourcer de fonctions Bash dans les scripts natifs exécutés
  sur pfSense (`check-central-crowdsec-bouncer.sh`,
  `manage-api-identities.php`). Conserver les rapports privés
  et les règles de masquage déjà en place. Le rendu humain n'est
  pas un mécanisme de suppression de secrets.
- Avant publication, exécuter localement
  `just pfsense-console-test` et les contrats spécifiques,
  sans déclencher d'Actions payantes sur une PR Draft.
