# Agent execution playbook — conditional reference

> Loaded **only** for tasks requiring detailed operations. `AGENTS.md` remains the canonical cross-agent policy. Do not preload this file for routine changes.

## Workstation vs remote execution

| Capability | Workstation: explicit `AGENT_EXECUTION_MODE=workstation` | API-only/Codex remote: default `offline` |
| --- | --- | --- |
| Source and PR state | Git worktree + GitHub, compare exact SHA | GitHub/ref snapshots and minimal diffs |
| Formatting / tests | Run locally using mise, Just, uv, pre-commit and installed dependencies | Run only tests supported by available checkout/toolchain; otherwise `NOT_RUN` |
| TrueNAS / pfSense / Talos | Bounded, scoped read-only probes **if reachable** | No private IP/SSH/API probing; provide command for workstation |
| Secrets | Value-blind inventory; Vaultwarden only on authorized host/session | No secret access or unlock |
| Delivery | Local L1→L2→L3; Draft PR until proofs | Draft PR; report missing L2/L3/CI/runtime, never fabricate |

Examples:

```bash
# Claude Code on connected workstation:
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --static
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --runtime gatus prometheus

# Remote Codex/limited checkout:
AGENT_EXECUTION_MODE=offline bash scripts/agent-diagnostics.sh --static
# --runtime intentionally returns exit 2 and NOT_RUN in offline mode.
```

The runtime diagnostic runs checks against *only the explicitly named services*; do not send every catalog service to the live LAN on every task. It uses the existing observability verifier and neither mutates TrueNAS nor authenticates to private applications automatically. Review runtime identities and targets before interpreting failures.

## Existing PR first — conflict-free grouped delivery

Review open PRs and overlapping files before modifying instructions,
skills, roadmaps or script owners. Workstation: dedicated worktree,
`git fetch origin master`, inspect `git log --left-right
HEAD...origin/master`, then resolve a reviewed rebase/merge and rerun
tests. API-only: read exact base/head, build a single coherent tree commit
with an expected-SHA lease; stop if either ref advances. Do not silently
force-push, use `--ours` globally, or declare a conflict resolved without
testing. Accumulate non-urgent cleanups; only production stabilization
or a completed cross-service migration justifies an immediate
coordinated publication. Preserve all gates and Draft status.

Workstation shortcuts (CPU instead of tokens): `bash scripts/git/rebase-onto-master.sh`
rebases the current branch, regenerates `catalog/generated/**` (marked
`merge=nabla-generated`, never a conflict) and stops only on a real conflict,
printing the changed commits from `range-diff`. `bash scripts/agent-publish-pr.sh`
rebases first when `origin/master` moved (fail fast instead of `QG_BASE_STALE`
after the full gate), runs `mise run agent-pre-push` on the exact HEAD, refuses
if another session moved HEAD meanwhile, then pushes with a lease
(`PUSH_SCRIPT=` delegates the transport, e.g. the owner's HTTPS push script).

Dependency PRs: never use GitHub's **Update branch** alone for catalog
projections. It merges text, not the generator; even a clean merge can leave
an obsolete `catalogRevision`. Renovate owns routine version updates
(Dependabot security PRs only; no competing version-update configuration).
A push to `master` changing any of the four projections triggers the existing
Renovate workflow; catalog-producing Docker Compose/OpenClaw branches are
rebuilt on the current base even outside branch-creation windows. Their
post-upgrade tasks regenerate and check all four projections. Scheduled
and manual runs remain a fallback; the existing concurrency and release
holds are unchanged. Renovate will not automatically overwrite a branch
with manual commits. For those or a Dependabot PR, use the local rebase
script, then its quality gate and an authorized leased push, or merge the
base preserving commits and regenerate/check the complete catalog. Do not
force a bot retry that would discard reviewed changes. Never select one
revision or resolve the generated JSON by hand.


### OpenCode : éviter le double chargement des instructions

OpenCode charge le `AGENTS.md` racine sans qu'il soit nécessaire de l'ajouter
à `opencode.json:instructions`. Le build lit `agent.md` uniquement via son
adaptateur, tandis que le reviewer conserve le contexte canonique seul.
Le contrôle `just agent-skills-check` refuse également les chemins indirects
(`./AGENTS.md`, `docs/../AGENTS.md`) et motifs glob qui rechargeraient
`AGENTS.md` ou `agent.md`. Les motifs ciblant uniquement `docs/`
restent autorisés. Ceci protège le budget de tokens et évite les politiques
concurrentes ; la réception fonctionnelle d'OpenCode est une vérification
distincte sur la workstation.

### Ownership and history rules behind the short policy

- GUI clicks and unversioned commands on pfSense/TrueNAS are banned because a
  boot-environment fallback silently reverts anything not reproducible.
- On a connected workstation sharing the owner's workspaces (one author at a
  time), a force-push with a verified lease on a non-default feature/PR branch
  is covered by the standing autonomy. Every other session needs explicit
  authorization; `master` is never force-updated in any mode.
- Preserve old script wrappers while consumers or tests still use them.
- Roadmap sprint mode is owner-approved (21/11/2026): one PR per repository,
  questions after five passes, a reconciliation cycle every third pass.

## Pass-triage integration

PT-01/R2: `python3 scripts/agent-pass-triage.py route --repo-root "$PWD" --lane delivery`
(or `maintenance`, `auto`) returns the canonical JSON plan. The thin transport
`scripts/agent-pass-routing.sh` requires a clean reviewed OpenClaw checkout
(`PASS_ROUTING_OPENCLAW_ROOT`, default `~/w/nabla-openclaw`;
`PASS_ROUTING_OPENCLAW_SHA`, default the already observed local `origin/master`
containing `e4d6621c6324c4467af431ff0d3153253083b429`).
It does not fetch, install, choose a model, claim an item or publish.
`AGENT_PASS_ROUTING=v1 AGENT_PASS_DRY_RUN=1 bash scripts/agent-pass-gate.sh "$PWD"`
delegates to the canonical executor without scheduling a job. Real execution
remains subject to its pilot, shared lock, budget and scheduler prerequisites;
the local Canvas launcher refuses v1. No legacy fallback on refusal; no
runtime/apply, credential or profile mutation. Keep the existing native CLI
and legacy gate as the comparison path pending PT-01 acceptance.

The facts-only extension `scripts/agent_plugins/compose_roadmap.py` retains H17
ordering and the existing offline/pre-push gates. The canonical engine owns
model choice and receipts; source-side alias tests preserve the key scopes
and budgets, and direct Astra/GPT-4.1 aliases fail instead of substituting
another model. Shared legacy IDE/Codex groups retain their declared chains.
The actual provider alias, quota, scope and scheduler remain NOT_RUN.

### Waiting for a gate without polling

`start` and `check` return `EN_COURS` after `AGENT_PASS_WAIT` seconds (default
110, maximum 1800). When the tool supports background commands with an end
notification (Claude Code `run_in_background`), run them once with
`AGENT_PASS_WAIT=1800` instead of repeating the call: every repeat rereads the
whole conversation context. Keep the default for tools limited to 120 seconds.

## Conditional tools and policies

- For Compose, load `.agents/skills/docker-compose-orchestration/SKILL.md` and `.agents/skills/nabla-service-catalog/SKILL.md`; validate without starting Apps. The active Backstage V2 contract stays authoritative.
- For secret migration, load `.agents/skills/homelab-secrets/SKILL.md` and its detailed reference. Existing runtime materializations are `root:root 0600` under `/mnt/cpool/secrets/runtime/`; no secret values in Git/logs.
- For Talos/CSI, inspect the installed driver and storage class: historic references to `democratic-csi` are **not** runtime proof of the selected TrueNAS CSI driver.
- For pfSense, load `.agents/skills/pfsense-api-debugging/SKILL.md`, use read-only posture commands first, and do not assume network access outside the workstation.
- For GitHub Actions: PR metadata → failed check → failed step → bounded log, then widen only if needed. Preserve required security checks. Review local deterministic formatter output before push; never burn CI credits as a formatting loop.
- For OpenCode/smaller models, `python3 scripts/agent-task-context.py` is a bounded path-only router. A missing base or disconnected runtime is `NOT_VERIFIED`, not a clean bill of health.
- For interactive Bash UX use `scripts/workstation/shell-status.sh` where available, honor `NO_COLOR` and avoid altering JSON/exit contracts.
- New checkout: `mise run hooks` installs repository hooks; on no toolchain run `bash scripts/agent-offline-check.sh` for L1 syntax only.

## Detailed conditional references

- [Agent skill architecture](agent-skills-architecture.md)
- [Script entry points and compatibility](../scripts/README.md)
- [Local-first quality skill](../.agents/skills/local-first-quality/SKILL.md)
- [Secrets migration](../.agents/skills/homelab-secrets/references/secrets-migration.md)
- [Runtime inspection](../.agents/skills/homelab-runtime-status/references/runtime-inspection.md)
- [Current portfolio H01–H19](roadmap-portfolio.md)

The reference documents are read only when the task needs those details. **Keep the output small, not the validation shallow.**

## Diagnostic FastAPI à deux points d'observation

- **D'abord TrueNAS** : `http://172.17.0.24:8091/api/homelab/status` et `/api/homelab/health`; provider interne et état fonctionnel sont deux signaux distincts.
- **Ensuite FastAPI Cloud** : `https://fastapi-sample.fastapicloud.dev/sickz`; la plateforme distante produit une mesure outside-in indépendante. Un 200 du endpoint ne valide pas les contrôles de chaque service.
- **Enfin, si nécessaire** : investigation directe Gatus, Prometheus, CSI, pfSense dans leurs scripts dédiés.
- `AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --runtime gatus prometheus` ; mode distant = `NOT_RUN`, sans tentative LAN. Timeout total borné, aucun retour de secret ou de payload brut.
