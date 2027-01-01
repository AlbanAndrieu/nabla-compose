# Agent instructions — Nabla Compose

Read this first, then only the task's skill and the smallest relevant source/test slice. Commands and procedures: [operator playbook](docs/agent-execution-playbook.md), on demand.

## Token budget

- **Each tool call rereads the whole context.** Batch independent reads; chain edit, test and diff in one command; write logs to a file and print only the useful failure. Never poll: run in background with notification (`AGENT_PASS_WAIT`, see playbook).
- One task, one PR: record HEAD SHA, changed paths and authoritative test. No recursive reads of the repository, submodules, vendored references, old incidents or full logs; do not repeat completed migrations.
- Load **one or two** `.agents/skills/*/SKILL.md`: `nabla-service-catalog` (mandatory for service/metadata), `homelab-secrets`, `pfsense-api-debugging`, `homelab-incident-response` (incident), for CI/release load `local-first-quality`. Only for explicit security audit, vulnerability review or source-first pen-test, load `security-audit` and preserve its sandbox, independent-validation and incomplete-run rules.
- **Context7 is documentation-only and free-first**; load `context7-docs` on demand. The `repository/runtime evidence remains authoritative`.
- Routing: priority → `docs/roadmap-portfolio.md`; next acceptance → `docs/roadmap.md`; operation → `docs/runbooks/README.md`. A token limit never excuses missing security or functional validation.

## Required skill precedence for the Nabla homelab

1. Explicit operator constraints and this file. 2. **Nabla project skills** under `.agents/skills/`. 3. **externally installed skills**, including `docker-compose-patterns` and `kubernetes-specialist`, only where compatible. 4. Vendor examples. Decisions: [docs/agent-skills-architecture.md](docs/agent-skills-architecture.md).

Always preserve TrueNAS-managed ZFS bind mounts `/mnt/cpool/<service>`, Vaultwarden and protected `/mnt/cpool/secrets/runtime/<service>/` (never live repository `.env`), shared networks/platform services, and the existing `democratic-csi`/TrueNAS NFS integration until the installed CSI driver has been identified and reviewed. **Do not run** host `apt` on TrueNAS/Talos, nor `docker compose up/down`, `kubectl apply`, `helm upgrade`, migrations or restarts as incidental validation. **Ask the user before installing** external skills or making an unreviewed architecture change.

## Safety and ownership

- Homelab downtime and reversible upgrades are acceptable; **data destruction, secret leakage, weakened authentication or new public exposure are not**. Keep a tested recovery path for persistent data. Never print secret values or trace shells around credentials.
- `nabla-compose` owns TrueNAS/Talos/pfSense, secrets, Cloudflare, self-hosted Sentry, monitoring targets and Backstage catalog; `fastapi-sample` owns API/observer/UI; Site Alban owns its UI; OpenClaw owns heartbeat. Link, do not copy.
- **pfSense and TrueNAS changes go through a versioned script (`check` then `apply`) or IaC in this repository**, never GUI clicks or one-off commands. Commit it on the work branch before `apply`, then re-run `check` to prove convergence.
- `CODED`, `TESTED`, `DEPLOYED` and `ACCEPTED` are distinct. `DENIED`, `NOT_RUN` or stale is not `DOWN`. Report exact SHA and vantage; never invent a PASS.

## Execution modes

- Mode is a demonstrated capability, not an agent name. Default `AGENT_EXECUTION_MODE=offline`: source, static checks, targeted tests. **Never** attempt LAN SSH, Docker sockets, TrueNAS/pfSense API, Vaultwarden unlock or speculative runtime checks; report `NOT_RUN` with the workstation acceptance command.
- `AGENT_EXECUTION_MODE=workstation` is an explicit opt-in when the process really runs there; no auto-probing. Live changes still need task authorization.
- Router: `python3 scripts/agent-task-context.py`. Diagnostics: `bash scripts/agent-diagnostics.sh --help` (`--runtime` in workstation mode only). Read the TrueNAS observer first, then FastAPI Cloud `/sickz`; order and interpretation: [execution modes](docs/agent-execution-modes.md).

## Protected default-branch policy and publication

- Agents must never commit, push or write files directly on `master` (CLI, API, generated, trivial or emergency), force-update protected refs, bypass a hook, weaken a security gate or merge without approval. Before every remote mutation verify the destination feature branch; never omit a `branch`/`ref` argument.
- **Reuse the compatible open PR**: check base/HEAD, overlapping files and owner first. **Synchronize and resolve conflicts before editing**, in a dedicated worktree; never discard another agent's changes.
- Force-push only on a non-default branch with an exact SHA lease; remote/cloud/offline sessions also need explicit authorization.
- **Batch meaningful changes** in one push. Exceptions: urgent production stability/security fix, or a completed cross-service migration.
- Never put CI skip directives (`[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`) in a feature/PR commit or merge message, change required checks, or use `pull_request_target` to bypass them. Release bot commits on master are the exception. Verify required checks on the exact HEAD before requesting merge.
- Fresh clone: `mise run setup`. Local-first validation: `mise run agent-context` → narrow L1 → `mise run agent-loop` → `mise run agent-fix` → commit → `mise run agent-pre-push`. Before every `git push` it must pass; on `QG_AUTOFIX_APPLIED`, commit only those changes and rerun. Do not use remote CI as the edit/format/lint feedback loop. Offline: Draft PR, L2/L3 `NOT_RUN`.
- Record Hxx work **once** in [the portfolio](docs/roadmap-portfolio.md); touch [the index](docs/roadmap.md) only if priorities or gates change. Roadmap work follows [`nabla-roadmap-loop`](.agents/skills/nabla-roadmap-loop/SKILL.md).

## Agent passes and OpenSpec

- PT-01/R2 pilot: `python3 scripts/agent-pass-triage.py route --repo-root "$PWD" --lane delivery` (or `maintenance`). OpenClaw selects and executes; the checked transport never fetches or falls back. Native start/check/report remain parity oracles until received; no additional scheduler, automatic fetch/install or runtime activation. [Playbook](docs/agent-execution-playbook.md#pass-triage-integration).
- **OpenSpec** ([mode d'emploi](openspec/README.md)) : lire proposition, conception, spec et tâches du changement lié avant tout code ; traiter la première tâche non cochée compatible, jamais une tâche reçue ni un item différé ; valider OpenSpec puis les gates natives (`NOT_RUN` si absent) ; archiver seulement après réception revue, sans skill externe ni apply implicite.

## OpenCode and smaller-model execution

OpenCode loads this file natively; only its `build` adapter reads `agent.md`. Do not list either in `opencode.json:instructions`. All adapters are thin; this file wins. Change one logical unit at a time.
