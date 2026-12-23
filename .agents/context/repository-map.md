# PIOLET repository map

## Verified layout

`git ls-files` enumerates the tracked tree. The pre-tooling inventory at `d385ddf` contains 50 paths, 19 Python modules, and 92 class/function declarations including methods and nested functions.

| Area | Entry points and files |
| --- | --- |
| Standalone | `python -m piolet` starts loopback Uvicorn via `piolet/__main__.py`. `piolet.webhook:app` is the ASGI entry point in `piolet/Dockerfile`. `webhook.py`, `service.py`, `intent.py`, `orders.py`, `catalog.py`, and `voice.py` form the package. |
| GCP | `cloud.api:webhook` is the image default. `infra/main.tf` also selects `cloud.api:publisher` and `cloud.api:worker` for Cloud Run. `cloud/pipeline.py`, `db.py`, and `transport.py` handle processing, persistence, and task transport. `python -m cloud.db orders` is the schema initialization entry point. `cloud/*.sql` holds schema and grant statements. |
| Shared source | `whatsapp.py` provides the WhatsApp gateway and webhook helpers. `cloud` imports `piolet.catalog`, `piolet.intent`, `piolet.orders`, and `piolet.voice`. |
| Tests and checks | `piolet/test_conversation.py` and `piolet/test_webhook.py` run under `python -m unittest discover -s piolet -t . -v`. `scripts/check_postgres.py` drives `cloud/integration.py`. `scripts/smoke.py` checks both container variants. `infra/tests/architecture.tftest.hcl` covers Terraform. `tests/test_code_index.py` covers discovery. |
| Dependencies | `piolet/requirements.txt` pins FastAPI, Uvicorn, HTTPX, python-dotenv, LangGraph, and Pydantic. `cloud/requirements.txt` adds Psycopg and google-auth. Both images use Python 3.13. `infra/versions.tf` and `infra/.terraform.lock.hcl` declare and lock Terraform providers. |
| Deployment and CI | `compose.yaml` starts the standalone image. `piolet/Dockerfile` and `cloud/Dockerfile` build the two images. `infra/*.tf` defines GCP resources. `.github/workflows/` holds CI, image, package check, and release workflows. See [the technical guide](../../docs/technique.md) for validation procedures. |

## Runtime boundaries and tests

| Question | Start here | Tests and contracts |
| --- | --- | --- |
| How does standalone handle a turn? | [`piolet.webhook.build`](../../piolet/webhook.py#L16) composes [`whatsapp.create_webhook`](../../whatsapp.py#L107) and [`piolet.service.handle`](../../piolet/service.py#L26). Handling runs inline with SQLite and calls Meta after committing the order result. | `piolet/test_webhook.py` exercises the signed HTTP boundary. `piolet/test_conversation.py` exercises real temporary SQLite, legacy data, and a fake gateway. |
| How does cloud preserve admitted work? | [`cloud.api.receive`](../../cloud/api.py#L26) hands off to [`cloud.pipeline.ingest`](../../cloud/pipeline.py#L30). [`publish`](../../cloud/pipeline.py#L54) schedules a UUID reference for a pending conversation head. [`work`](../../cloud/pipeline.py#L108) serializes a conversation and calls shared order code. | `cloud/integration.py` exercises PostgreSQL roles, concurrent replay, rollback, uncertainty, and the task envelope. Run via `scripts/check_postgres.py`. |
| Where are the business rules? | [`piolet.catalog.PRODUCTS`](../../piolet/catalog.py#L4), [`piolet.intent.interpret`](../../piolet/intent.py#L95) and [`piolet.orders.order`](../../piolet/orders.py#L249). Both modes use these modules. Orders currently combines policy, SQL, rendering, and dispatch. | [Verified rules and open decisions](../../docs/business-rules.md) point to the relevant implementation and test symbols. |
| What moves with the package? | Both Dockerfiles and their allowlists, Compose's env and volume paths, Terraform's ASGI targets, PostgreSQL bootstrap SQL, CI and the smoke runner. | Preserve release artifacts and run both images with networking disabled. See [compatibility requirements](../../docs/refactoring-plan.md#compatibility-requirements). |

The resolved static imports are acyclic. `cloud.pipeline` and `cloud.db` depend on shared `piolet` code. Standalone and cloud both reach the root `whatsapp.py` adapter. The audit prioritizes `piolet/orders.py`, `piolet/intent.py`, `cloud/pipeline.py`, and `whatsapp.py` based on the index's line and branch counts. See [findings and validation limits](../../docs/architecture-audit.md) and the [incremental plan](../../docs/refactoring-plan.md#incremental-migration).

## Targeted discovery

```sh
git ls-files
python -m tools.code_index build --limit 8
python -m tools.code_index outline piolet/orders.py --limit 8
python -m tools.code_index symbol cloud.pipeline.work --source --max-lines 12
```

`rg` handles literal and regex searches across source, SQL, Terraform and CI. Use one bounded inventory for orientation, then request a symbol, outline or targeted source range for the task at hand. `--limit` caps each index section and `--max-chars` caps the response. Source excerpts are opt-in. The AST tool reports qualified names, decorators and inclusive source ranges. Local import edges and test links are static leads.

Each command reparses eligible Git-tracked worktree Python files. Edits appear on the next invocation. Untracked files and excluded path names, including `config/`, need separate targeted discovery. Use tracked-path searches for checked-in configuration and examples. Keep private paths and secret values out of retrieved context. Deleted and unparseable files appear as unavailable. The index's path filters cannot detect sensitive literals in otherwise eligible source.
