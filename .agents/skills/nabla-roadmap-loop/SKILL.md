---
name: nabla-roadmap-loop
description: Advance every Nabla roadmap fast in owner-approved homelab sprint mode. Implement, apply, deploy and restart without per-step approval, one PR per repository, questions only after five full passes, and a reconciliation cycle every third pass.
---

# Nabla roadmap loop

Owner decision (21/11/2026): the homelab holds no critical data and has no
external users. When asked to implement or advance the roadmap, run this loop
instead of stopping for approvals.

## Authority in sprint mode

Do without asking:

- implement items;
- apply OpenTofu/Terragrunt plans;
- run versioned `check` then `apply` scripts on TrueNAS;
- create, redeploy or restart Apps, and update the TrueNAS deployment checkout;
- create the services, Garage keys and GitHub Apps the roadmap needs.

Downtime and the loss of re-creatable data are acceptable.

Still never:

- print or commit a secret;
- bypass a hook, gate or scanner;
- write to `master`, or force-push without an exact lease;
- merge a PR: the owner merges;
- open a new public exposure or weaken authentication without an owner decision;
- destroy Vaultwarden data, `/mnt/cpool/secrets/runtime/`, or the last recovery copy of anything.

A step that needs one of these becomes a parked question. Keep going with the rest.

## Decide, do not ask

Sprint mode overrides the per-action confirmations of other skills (the
user skill `truenas-ops`: restart, redeploy, checkout update, Sample update).
Never end a turn on a yes/no question about an action listed above: do it,
check the result, report it.

- An App that is stopped or unhealthy, and that no roadmap or runbook line marks
  as stopped on purpose (`disabled`, `planned`): start or redeploy it, then check
  its probe. On 22/11, a "restart Home Assistant?" question only annoyed the owner.
- A teammate session's finished commits: check the fast-forward and the diff,
  then push them to the PR through the pre-push hook. Never leave the owner a
  push command to type.
- Ask only about the "Still never" list, a paid plan, or a credential that only
  the owner can create. Park it in the state runbook and keep going.

## Vaultwarden session (owner decision 04/12/2026)

Never ask for the vault in each session. A secret step runs through
`bw-session run <command>` (dotfiles `~/bin/bw-session`): it takes
`BW_SESSION` from the environment, else the owner's session stored in
`$XDG_RUNTIME_DIR/bw-session` (per-user tmpfs, 0600, cleared at logout), and
checks it with `bw unlock --check`. `bw-unlock` and `bw-unlocked` store it
automatically. Never print, copy or commit it, and never unlock the vault
yourself.

Only when `bw-session check` fails, ask the owner **once** to run
`bw-session save` in the unlocked main shell (or `bw-unlocked`), then park the
step and keep going until the session appears.

## One PR per repository

Fold all work into the open PR of each repository: the PR of the checkout's
current branch. With none, create `<type>/roadmap-<YYYYMMDD>`.

1. Replay finished side branches onto that PR branch (`git cherry-pick`). Drop
   commits that `origin/master` already contains.
2. Rebuild conflicting roadmap text with a three-way `git merge-file`, from each
   branch's final version. Never resolve by a line union: it keeps every
   intermediate wording of an evolving bullet.
3. Run the full pre-push gate once on the exact HEAD, then push.
4. Never merge.

## The loop

A pass walks every roadmap:

- `docs/roadmap-portfolio.md`, the cross-repository index;
- `docs/roadmap.md` and the sub-roadmaps it links (`docs/*roadmap*.md`, `docs/pfsense/roadmap.md`, ...);
- the roadmaps of fastapi-sample, nabla-site-alban and nabla-openclaw, for the rows they own.

For each item:

1. Run `git fetch`. Skip what `origin/master` or another session already did.
2. Implement the smallest complete change with its test, and run the L1 test.
3. Apply or deploy it, then observe the result read-only: Gatus, Prometheus,
   `app.query`, `curl`. Record `CODED`, `TESTED`, `DEPLOYED` or `ACCEPTED`,
   with the SHA.
4. If it is blocked by a credential, hardware or an owner decision, add the
   question to `docs/runbooks/<date>-roadmap-pass-blockers.md` and move on.

End every pass by updating the submodules (owner decision 04/12/2026), after
all the pass's tests and runtime checks, as the last commit before the gate:

1. For each `.gitmodules` entry, read the head of its default branch with
   `git ls-remote <url> HEAD`; no clone is needed (litellm and sentry are large).
2. Pin it with `git update-index --cacheinfo 160000,<sha>,<path>` and commit
   `chore(submodules): pin to default-branch heads` on the PR branch.
3. Run the pre-push gate on that exact HEAD, then push with the rest of the pass.

A gitlink left behind blocks the hourly TrueNAS fast-forward:
`update-fastapi-sample.sh` moves `apps/fastapi-sample` in the deployment
checkout, and the cron refuses a checkout with tracked changes (02/12–04/12).

Ask the parked questions only after five full passes, once, in plain text.

Every third pass, run a reconciliation cycle, in this order:

1. Roadmaps: one row per ID, close done items, merge duplicates, and align the
   sub-roadmaps with the portfolio.
2. Skills and agent instructions: fold the lessons of the passes into the
   matching skill or `AGENTS.md`, and delete what proved wrong.
3. Docs: update the runbooks and READMEs the changes made stale.
4. Refactor: remove the dead code and duplication the passes exposed, with tests.

## Contrat d'entretien des roadmaps (22/11/2026)

- **Une seule table de tâches H01–H21 :** `docs/roadmap-portfolio.md`. Ne
  jamais copier cette table dans `docs/roadmap.md` : le second fichier reste
  un index court de séquence, dépendances et preuves de réception.
- **Une PR déjà ouverte :** contrôler `master` (rebase/review des conflits) et
  réutiliser son périmètre avant toute écriture ; pas de PR supplémentaire pour
  une simple reformulation de backlog.
- **Après chaque livraison :** distinguer `CODED`, `TESTED`, `DEPLOYED`
  et `ACCEPTED` avec date, SHA et vantage ; un merge, un HTTP 200 ou une
  source YAML n'autorise pas à déclarer la réception WAN.
- **Ne pas rouvrir un gate reçu :** si CSI/NetworkPolicy ou restaurations PG
  sont réceptionnés, ne garder que leurs reliquats sous l'ID propriétaire
  (secrets, PKI, API, etc.). Historique et commandes dans un runbook daté
  ou Git, jamais recopiés en bloc dans la roadmap active.
- **Arbitrage en cours :** conserver les priorités approuvées tant que le
  propriétaire ne les a pas modifiées. Un tableau de recommandations doit
  être explicitement nommé « proposé », avec critères de clôture, dépendances
  et indication `NOT_VERIFIED` si la preuve runtime manque.
- **Valider après consolidation :** `python3 scripts/quality/check-roadmap-portfolio.py --check`,
  `python3 -m pytest -q tests/test_roadmap_portfolio_contract.py`, puis
  pre-push sur le HEAD exact ; ne pas éditer pendant le gate.

## Pitfalls the passes hit

- Never edit the clone while the pre-push gate runs: it fails on a dirty
  tree. Run it in the background and work on runtime checks or another
  repository meanwhile.
- The owner's untracked files (even inside a submodule) also block the gate:
  gate a `git clone --shared` of the exact SHA in the scratchpad instead, with
  `pre-commit install --hook-type pre-push --config .pre-commit-pre-push.yaml`
  (a hook guard blocks copying into `.git/hooks`). Clone under `umask 022`
  (contract tests check world-exec bits), run `mise trust mise.toml` (the
  `tofu` shim refuses an untrusted config) and `mkdir -p .git/info` before
  excluding a `.venv` symlink (28/11: three gate runs lost).
- Never `git stash` then `git stash pop` to test a clean tree: with nothing to
  stash, `pop` applies the owner's old `stash@{0}` (28/11). Read
  `git show origin/master:<path>` instead.
- Git hooks run `python3` from `PATH`: export `VIRTUAL_ENV` and prepend
  `.venv/bin`, or the catalog hooks fail on `import yaml`.
- CI does not run the whole test suite, so `master` can be red: after merging
  `origin/master`, run `pytest -q tests` once and fix what it broke.
- Services of one TrueNAS App share one x-nabla `status`; keep an optional
  service on a Compose profile instead (`dsomm-baseline`).
- Root on TrueNAS (`systemd-run`): set `HOME` and pass `safe.directory`
  through `GIT_CONFIG_COUNT/KEY_0/VALUE_0`, or root git refuses the checkout.
  Root only reads it: a root `checkout`/`pull` there leaves root-owned files,
  and the next pull stops halfway (files written, `master` not moved, the
  hourly cron skipped) as on 22/11. Write the checkout as `albandrieu`.
- PostgreSQL entrypoint: wait for `init process complete` in `docker logs`
  before `pg_isready`, which first answers from the temporary `initdb` server.
- Ansible against TrueNAS: `ANSIBLE_SSH_ARGS="-o ControlMaster=auto -o BatchMode=yes"`
  (no `ControlPersist`) reuses the YubiKey ControlMaster of `~/.ssh/config`.
- Sample's TrueNAS observer needs its diagnostics key:
  `sudo bash scripts/truenas/read-sample-observer.sh [path]` on the host.
- IO pressure: read the txg cadence in `/proc/spl/kstat/zfs/cpool/txgs`
  before blaming the top writer. A txg every second or less means forced
  syncs (overlay copy-up through `O_TMPFILE`, fsync storms); a SMART long test
  on one disk slows every raidz2 read.
- Over `ssh host '…'`, `pkill -f PATTERN` matches the remote shell itself, and
  `sudo tail $(ls …)` waits on stdin when the glob fails: add `< /dev/null`.
- A Compose `tmpfs` mount is `root:700`: chown it in the root entrypoint when
  the process drops privileges (ntopng).
- A consumer that forbids extra fields (Sample's `DeclaredService`) must
  accept a new catalog field and ship before the generator emits it.
- Cloudflare: a hostname moved from `tunnel` to `retired` in one apply is
  imported, then deleted by the `tunnel` destroy. Drop its id from
  `dns-record-ids.auto.tfvars`, or the next plan recreates it (error 9007).
- OpenTofu credentials from the workstation env: Vercel wants
  `VERCEL_API_TOKEN="$VERCEL_TOKEN"`; the `github` unit runs with
  `env -u TF_VAR_github_app_pem` and `GITHUB_TOKEN="$(gh auth token)"`.
  A provider `payment_required` is a parked owner question, never a plan upgrade.
- Once only credential-blocked items remain, a pass re-tests the blocker and
  moves on: do not investigate the same item again.

## Keep state outside the context

Track the pass counter, the current item and the parked questions in
`docs/runbooks/<date>-roadmap-loop-state.md` on the PR branch. Update it after
each item: context compaction and reboots lose everything else.

Independent repositories can run in parallel subagents, each on its own
repository's PR.
