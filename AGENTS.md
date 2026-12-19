# Agent instructions — Nabla Compose

Read this file first; load only the task-specific skill and the smallest relevant source/test slice. Detailed commands belong to [the operator playbook](docs/agent-execution-playbook.md), not every agent's startup context.

## Required skill precedence for the Nabla homelab

1. Explicit operator constraints and this `AGENTS.md`.
2. **Nabla project skills** under `.agents/skills/` matching the task.
3. **externally installed skills**, including `docker-compose-patterns` and `kubernetes-specialist`, only where compatible.
4. Vendor examples. See [docs/agent-skills-architecture.md](docs/agent-skills-architecture.md) for scoped architectural decisions.

Always preserve TrueNAS-managed ZFS bind mounts `/mnt/cpool/<service>`, Vaultwarden and protected `/mnt/cpool/secrets/runtime/<service>/` (never live repository `.env`), shared networks/platform services, and the existing `democratic-csi`/TrueNAS NFS integration until the installed CSI driver has been identified and reviewed. **Do not run** host `apt` on TrueNAS/Talos or apply `docker compose up/down`, `kubectl apply`, `helm upgrade`, migrations or restarts as incidental validation. **Ask the user before installing** external skills or making an unreviewed architecture change. Local policy wins when skills conflict.

## Safety and ownership

- Homelab downtime and reversible upgrades are acceptable; **data destruction, secret leakage, weakened authentication or new public exposure are not**. Preserve a tested recovery path for important persistent data. Never print secret values or activate shell tracing around credentials.
- `nabla-compose` owns TrueNAS/Talos/pfSense, secrets, Cloudflare, self-hosted Sentry, monitoring targets and Backstage catalog. `fastapi-sample` owns API/observer/UI; Site Alban owns its UI; OpenClaw owns heartbeat. Link across repositories rather than copying procedures.
- **pfSense and TrueNAS changes go through a versioned script (`check` then `apply`) or IaC in this repository**, never GUI clicks or unversioned one-off commands: a boot-environment fallback silently reverts anything not reproducible. Commit the script on the work branch before the `apply`, then re-run its `check` to prove convergence.
- `CODED` is not `TESTED`, `DEPLOYED` or `ACCEPTED`. A `DENIED`, `NOT_RUN` or stale sample is not a verified `DOWN`. Report exact SHA and observation vantage, not inferred runtime health.

## Protected default-branch policy

Agents must never commit, push or write files directly on `master` (Git CLI, GitHub API/Contents, generated, trivial or emergency changes alike), force-update protected refs, bypass a hook, weaken security gates or merge without approval. Before every remote mutation verify the destination is an explicitly created feature branch; never omit a `branch`/`ref` argument that an API would default to `master`.

## Execution modes — choose by actual capability, never by agent name

- **Workstation / Claude Code:** when this process really runs on the workstation with Git checkout, dependencies and reachable homelab, explicitly select `AGENT_EXECUTION_MODE=workstation`. Use local CPU, installed mise/Just/uv, targeted tests, bounded LAN diagnostics and real read-only observations. Network access must be demonstrated, not assumed from an IP in docs. Live changes still require task authorization.
- **Remote Codex / API-only / disconnected:** default `AGENT_EXECUTION_MODE=offline`. Use GitHub file/PR metadata, local source inspection if available, static syntax, targeted tests and documentation/roadmap cleanup. **Never** attempt LAN SSH, Docker sockets, TrueNAS/pfSense API, Vaultwarden unlock or speculative runtime checks. Report `NOT_RUN` and provide the workstation acceptance command.
- The mode is an execution *capability*, not an identity claim. `workstation` must be opted into explicitly; no auto-probing of private hosts.
- Canonical router: `python3 scripts/agent-task-context.py`; read-only diagnostic entry: `bash scripts/agent-diagnostics.sh --help`. `--runtime` is only allowed in workstation mode.

## Service diagnostic observer precedence

On a connected workstation, read FastAPI Sample on **TrueNAS first**:
`http://172.17.0.24:8091/api/homelab/status` and
`/api/homelab/health` (internal API/probe privileges: both answer 401
without a credential since fastapi-sample #447, which is `DENIED`; read them
with `sudo bash scripts/truenas/read-sample-observer.sh [path]` on the host). Then query
`https://fastapi-sample.fastapicloud.dev/sickz`: this is an **independent
outside-in probe executed in FastAPI Cloud**, not a test from the LAN.
Cloud HTTP 200 alone never proves the target service exposed or healthy;
403/401, stale/unavailable Cloudflare, timeouts and missing data are
`DENIED`/`UNVERIFIED`, never automatic `DOWN`.
Run the bounded canonical `scripts/agent-diagnostics.sh --runtime <service>`
only with `AGENT_EXECUTION_MODE=workstation`. Details:
`docs/agent-execution-modes.md`.

## Fast path — minimum context, maximum evidence

- Select one task and one existing PR; record head SHA, changed paths and authoritative test. Do not traverse the whole repository or replay dated runbooks.
- Routing: **priority** → `docs/roadmap-portfolio.md`; **next acceptance** → `docs/roadmap.md`; **operation** → `docs/runbooks/README.md`; **agent execution details** → `docs/agent-execution-playbook.md` only if needed. Avoid loading all four for routine code changes.
- Limit first pass to the affected code, its matching test and the relevant skill. Expand only on an identified failure; no duplicated context from `CLAUDE.md`, OpenCode or Copilot adapters.
- Before changing any status distinguish static proof, local test, deployed observation and independent runtime acceptance. Never repeat a completed migration merely because a dated log still mentions it.
- For docs-only edits prefer markdown/link checks and changed-path tests; do not launch the Compose stack or run costly live diagnostics.

## Token and tool budget

1. Inspect the selected PR's state and exact HEAD, `git status --short` and changed paths. Read matching code + tests and one relevant roadmap section; do not recursively ingest 1,800 files, submodules, vendored skill references, old incidents or entire logs.
2. Load **one or two relevant** `.agents/skills/*/SKILL.md` files on demand. Follow their reference links only when needed. `nabla-service-catalog` is mandatory for service/metadata edits, `homelab-secrets` for credential paths, `pfsense-api-debugging` for pfSense; load `local-first-quality` for CI/release. Only for an explicit security audit, vulnerability review or source-first pen-test request, load `security-audit` and preserve its sandbox, independent-validation and incomplete-run rules.
3. Run a small L1 test, then local convergence. Request failing CI job/step and bounded log excerpt before full logs. Reuse fetched evidence while current; batch read-only calls and one logical Git tree with expected-SHA lease.
4. **Context7 is documentation-only and free-first**; load `context7-docs` on demand for external versioned APIs. The `repository/runtime evidence remains authoritative`; Context7 never proves deployed state. No unrelated connector discovery.
5. Use short failure summaries with pointers to private logs instead of echoing entire responses. A token limit does not excuse missing security/functional validation.

## Cross-repository PR coordination

- **Reuse the compatible open PR**: verify base/HEAD, overlapping files and
  the existing owner before editing shared `AGENTS.md`, skills, roadmaps
  or diagnostics. Do not open or publish a second tiny PR for the same work.
- **Synchronize and resolve conflicts before editing**: dedicated worktree,
  fetch `master`, rebase or reviewed merge, targeted regression checks.
  Never discard another agent's changes or update a published branch without
  an exact SHA lease. On remote/cloud/offline sessions (Codex agents that do not
  share the checkout), rewriting a published branch's history (force-push)
  additionally requires explicit authorization; on a connected workstation
  sharing the owner's workspaces (a single author at a time), a force-push with
  a verified lease on a non-default feature/PR branch is covered by the standing
  autonomy. Never force-update the default branch (`master`) in any mode.
- **Batch meaningful changes** under one reviewed commit/push when feasible.
  Exceptions: urgent production stability/security fixes requiring deployment
  or a completed cross-service migration with coordinated dependents.
- Keep Draft until appropriate local gates, no implicit CI/Ready/merge, never
  disable security checks. Offline L2/L3 and runtime are `NOT_RUN`.

## Git workflow and acceptance

- CI publication: never put GitHub Actions skip directives (`[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, or `skip-checks: true`) in a feature/PR commit, including merge messages copied from release history. Use `git merge -m "chore: sync default branch" origin/master` for a reviewed merge. Required checks run on Draft and Ready PRs; defer only optional jobs via workflow conditions. Never change required checks or use `pull_request_target` to bypass this policy. Verify required checks on the exact HEAD before requesting merge. Release bot commits on master remain a separate exception.
- Prefer a dedicated worktree and a Draft PR. Workstation: `mise run agent-context` → narrow L1 → `mise run agent-loop` → `mise run agent-fix` → review/commit → `mise run agent-pre-push` on the exact committed HEAD. The full publication gate is not the targeted loop.
- Local-first validation: Before every `git push`, `mise run agent-pre-push` (also the pre-push hook) must pass; on `QG_AUTOFIX_APPLIED`, commit only those deterministic changes and rerun before pushing. Do not use remote CI as the edit/format/lint feedback loop.
- Remote/API-only: bounded offline checks and static review, a Draft PR with expected-SHA writes; **never claim** that L2/L3 or runtime ran. Preserve CI/SAST/SCA/secret scanning; no invented PASS or disabled gate to save credits.
- Do not start the full Compose stack to validate. For service modifications use the dedicated catalog/Compose contract; for operational acceptance use task-specific read-only probes before any authorized mutation.
- Record Hxx work **once** in [the canonical portfolio](docs/roadmap-portfolio.md); update [the short execution index](docs/roadmap.md) only if priorities or acceptance gates change. Include checks **actually** executed and missing proofs. Preserve old wrappers while consumers/tests still use them.
- Implementing or advancing the roadmap follows [`nabla-roadmap-loop`](.agents/skills/nabla-roadmap-loop/SKILL.md): owner-approved homelab sprint mode (21/11/2026), one PR per repository, questions after five passes, a reconciliation cycle every third pass.

## OpenCode and smaller-model execution

OpenCode loads `AGENTS.md` natively; `agent.md` is **not auto-loaded**. Only
the OpenCode `build` adapter (`.opencode/agents/build.md`) explicitly reads
the compact `agent.md` runbook; read-only `reviewer` uses `AGENTS.md` alone.
Do not list either file again in `opencode.json:instructions`: that duplicates
context without changing instruction precedence. In any conflict, `AGENTS.md`
wins by repository convention (OpenCode combines instruction sources; it does
not enforce this priority itself). Load skills on demand. Start non-trivial
work with `mise run agent-context` and change one logical unit at a time.

Consult [the conditional playbook](docs/agent-execution-playbook.md) for agent/hook recovery, shell UX, GitHub CI, service migrations and local environment setup. `CLAUDE.md` and `.claude/CLAUDE.md` are thin adapters only. OpenSpec items (H04/H10/HP/TP/W15/AISEC/A9, DECEPTION and AISEC scope): follow [the agent rule](openspec/README.md#règle-des-agents) before any code.

## Pass-triage integration
For agent passes, use the reviewed [canonical engine](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/scripts/coder/devbox-pass-triage.py); [extension roadmap and contract](https://github.com/AlbanAndrieu/nabla-openclaw/pull/57). Retain the native `scripts/agent-pass-triage.py` while migrating, without duplicating its facts into agent prose.
Target: the common `pass-triage start --root /absolute/worktree` then `check` and `report` with that same root, with Compose catalog/infrastructure checks and existing offline/pre-push gates as a registered extension if needed; never a second autonomous engine. Keep existing checks and workflows until parity at the exact SHA is proven. Do not fetch or install extension code automatically; local repo policy remains authoritative. See the roadmap; plugin implementation and runtime reception are `NOT_RUN` until proven.

## OpenSpec — chantiers de la roadmap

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
