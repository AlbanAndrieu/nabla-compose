# Docling Serve on TrueNAS

This directory owns the repository-managed Docling Serve instance used by OpenRAG document ingestion.

## Runtime contract

- image: `quay.io/docling-project/docling-serve-cpu:v1.43.0` by default, pinned by digest;
- TrueNAS host/API port: `172.17.0.24:5001`;
- private Traefik URL: `https://docling.int.albandrieu.com`;
- Docker DNS identity on `intranet`: `docling:5001`;
- readiness: `GET /ready`;
- version: `GET /version`;
- metrics: `GET /metrics`;
- stable conversion API: `/v1/convert/...`.

The service is deliberately private. Do not add Cloudflare public exposure for the `*.int.albandrieu.com` hostname.

The pinned CPU image keeps document ingestion independent of the workstation GPU, which stays the preferred LiteLLM chat/embedding path (`172.17.0.57:4000/v1`). Revisit a CUDA Docling only after the CPU path is accepted and measurements show conversion is the bottleneck. Model the OpenRAG → Docling relation in catalog metadata, never as a cross-App Compose `depends_on`.

## Latest TrueNAS status (25 October 2026)

The latest operator snapshot reports `app=RUNNING`,
`container=running`, `containerHealth=healthy`, `restartCount=0`,
and `/ready` reachable both from TrueNAS and `openrag-backend`.
The classifier is **`READY_ONLY`**, not proof of PDF conversion or
OpenRAG ingestion. Re-run the read-only probe for fresh runtime evidence.
**Docling is already installed. Do not repeat deploy `--apply`** outside a reviewed
Compose change. This snapshot predates image `v1.43.0`: it proves nothing about it.

Read-only inspection:

```bash
sudo python3 scripts/truenas/diagnose-docling-readiness.py --check
sudo docker inspect --type container docling \
  --format 'status={{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}unavailable{{end}} restarts={{.RestartCount}}'
```

`INITIALIZING` means the container is running while TrueNAS still
reports DEPLOYING; it does **not** prove the readiness route works.
Keep the personal PDF out of logs, remote conversion or test uploads.

## Mémoire

Mesuré le 23/12/2026 hors du homelab, avec Docling Serve 1.43.0, sans OCR,
4 cœurs (pic de mémoire anonyme du processus, conteneur non mesuré) :

| Cas | Workers | Pic |
| --- | ---: | ---: |
| Au repos | 1 ou 2 | 0,86 Gio |
| PDF de 110 pages | 1 | 2,37 Gio |
| PDF de 819 pages, 15 min | 1 | 2,64 Gio |
| Lot de 29 fichiers puis début du PDF de 819 pages | 2 | 3,9 Gio au moins |

L'ancienne limite de 2 Gio ne couvre donc pas un PDF de 110 pages. Réglage :
`mem_limit: 4g` et un seul worker, au lieu de deux par défaut ; les demandes
suivantes attendent. OCR, mesuré le 24/12/2026 : 2,45 Gio de pic pour un scan de
5 pages (conteneur, 2 cœurs) ; un scan plus long n'est pas mesuré.

Un pilote hors de TrueNAS est prêt, non déployé :
[recette](../../docs/recettes/h12-docling-talos.md).

TrueNAS n'a pas de swap. Avant d'appliquer, vérifier au moins 4 Gio dans
`MemAvailable`, hors fenêtre de nuit, et remettre `2g` si la pression monte :

```bash
awk '/MemAvailable/{printf "%.1f Gio\n",$2/1048576}' /proc/meminfo; cat /proc/pressure/memory
sudo bash scripts/truenas/deploy-docling.sh --check
sudo bash scripts/truenas/deploy-docling.sh --apply
sudo docker inspect docling --format 'limite={{.HostConfig.Memory}} oom={{.State.OOMKilled}} health={{.State.Health.Status}}'
```

Attendu : `limite=4294967296`, `oom=false`, `healthy`. Un long PDF passe par
`/v1/convert/file/async` : l'appel synchrone s'arrête à 120 s.

## Deploy on TrueNAS

The following is the **initial creation procedure**, retained for
future rebuilds. It was **already executed** on 25 October 2026. The current operator
snapshot reports RUNNING/healthy. Do not repeat the deployment command.

```bash
cd /mnt/cpool/compose/nabla-compose
sudo bash scripts/truenas/deploy-docling.sh --check
```

The preflight checks the compose syntax, presence of `intranet` and
`traefik_network` and the **locally cached CPU image**. No image
pull, App creation, or modification happens during `--check`.
If the image is absent, stop and review the explicit ~5GB image pull
separately; do not repeatedly schedule middleware installation jobs.

On a rebuild, also confirm port ownership and that no stopped native App
still claims Docling:

```bash
sudo ss -lntp | grep ':5001 ' || true
sudo midclt call app.query |
  jq -r '.[] | select((.id // "") | test("docling"; "i")) | [.id,.state] | @tsv'
```

Never reuse an opaque native App data path. Docling output is not the
OpenRAG source of truth: OpenSearch and the OpenRAG document workflow are.

After successful preflight and only after approving this *single-App*
creation:

```bash
sudo bash scripts/truenas/deploy-docling.sh --apply
sudo python3 scripts/truenas/diagnose-docling-readiness.py --check
```

The script requires an explicit `--apply`. It creates `docling`
if absent or updates its reviewed Compose include if it already exists.
It never touches ClickHouse, OpenSearch, Kafka, or the private corpus.
**Readiness is not PDF ingestion acceptance.**


The first start can be long because the CPU image and model artifacts are large. Diagnose readiness instead of repeatedly redeploying.

```bash
sudo midclt call app.query '[["id","=","docling"]]' \
  '{"extra":{"retrieve_config":true}}' |
jq '.[0] | {id,state,active_workloads}'

docker ps -a --filter 'name=docling' \
  --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}'

docker logs --since 15m docling 2>&1 | tail -200

curl -fsS http://172.17.0.24:5001/health
curl -fsS http://172.17.0.24:5001/ready
curl -fsS http://172.17.0.24:5001/version | jq .
curl -fsS http://172.17.0.24:5001/metrics | head
```

## OpenRAG acceptance

OpenRAG should resolve the repository-managed service directly through Docker DNS:

```text
openrag-backend -> http://docling:5001 -> Docling Serve
```

After the OpenRAG Compose definition is reconciled, verify the effective target:

```bash
docker exec openrag-backend sh -lc 'printf "%s\n" "$DOCLING_SERVE_URL"'
docker exec openrag-backend getent hosts docling
docker exec openrag-backend curl -fsS http://docling:5001/ready
```

First validate a locally generated 613-byte PDF. The smoke uses only
the in-memory synthetic fixture; no personal document or public URL.

```bash
# No network or upload:
python3 scripts/truenas/smoke-docling-synthetic-pdf.py --check

# Explicit POST to LAN Docling only; does not ingest into OpenRAG:
python3 scripts/truenas/smoke-docling-synthetic-pdf.py --apply
```

If `--apply` returns `CONVERSION_PROCESSING_FAILED`,
`CONVERSION_PARTIAL_SUCCESS`, `CONVERSION_EMPTY_TEXT` or
`CONVERSION_SENTINEL_ABSENT`, it means Docling replied in HTTP but the
functional PDF extraction gate failed. The diagnostic intentionally does
not print the document body or API error details. Run the diagnostic on
this synthetic fixture only before changing any model or service.

The smoke invokes `POST /v1/convert/file` with multipart/form-data.
It requires `status=success` and an extracted sentinel in the returned
Markdown. It prints only redacted status, not the API response body.
See https://github.com/docling-project/docling-serve/blob/main/docs/usage.md.

After conversion succeeds, discover the ingestion paths implemented by the
**deployed OpenRAG 0.7.1 backend**, verify an isolated test index and
cleanup/rollback contract, then run indexed ingestion and retrieval under
a separate explicit approval. **This smoke never indexes content.**

Read-only route discovery from the deployed backend (only route names and
HTTP methods are displayed; do not export OpenAPI schemas or credentials):

```bash
sudo docker exec openrag-backend python -c '
import json
from urllib.request import urlopen
with urlopen("http://127.0.0.1:8000/openapi.json", timeout=8) as r:
    spec = json.load(r)
for path, methods in sorted(spec.get("paths", {}).items()):
    if any(key in path.lower() for key in (
            "ingest", "document", "knowledge", "collection", "search", "upload")):
        print(path, ",".join(m.upper() for m in methods
                             if m in ("get", "post", "delete", "put", "patch")))
'
```

Do not guess an ingestion API from a newer upstream release. Use the
resulting route contract to implement a controlled synthetic-document
collection with a verified removal path before permitting any
personal-document ingestion.


Docling/OpenRAG is accepted only when:

- Docling `/health` and `/ready` return HTTP 200;
- Prometheus reports the `docling` job UP
  (`/api/v1/targets`, `.labels.job=="docling"`);
- the bounded synthetic conversion succeeds;
- `openrag-backend` reaches Docling through Docker DNS;
- one small controlled document reaches successful OpenRAG ingestion, is
  queryable in OpenSearch and is retrieved by one RAG query, then is removed
  through the OpenRAG/OpenSearch cleanup path (never by deleting indices);
- the workstation LiteLLM chat and embedding preflight stays green;
- rollback needs neither OpenSearch data deletion nor unrelated secret rotation.

Only then activate or revalidate the workstation LiteLLM GPU path, separately
from any Docling recovery: `docker exec openrag-backend python
/app/config/bootstrap_litellm.py` (preflight) before `--apply`.

## Rollback

If Docling itself is unhealthy, keep OpenRAG core running and mark ingestion
unavailable rather than degrading the whole application.

The previous OpenRAG compatibility path used `http://host.docker.internal:5001`. Keep that only as an explicit `DOCLING_SERVE_URL` override if a known-good host-published Docling endpoint is restored. The canonical repository path is `http://docling:5001`. Otherwise keep ingestion disabled while preserving OpenRAG/OpenSearch data: do not delete OpenSearch indices, do not rotate OpenRAG/Langflow/LiteLLM secrets, and retain Docling logs plus the failed bounded-ingestion evidence.
