# PIOLET repository map

## Runtime and build entry points

| Area | Start here |
| --- | --- |
| Standalone | `python -m piolet` starts Uvicorn on `127.0.0.1:8788`. [piolet.webhook](../../src/piolet/webhook.py) wires the [inline service](../../src/piolet/service.py), [SQLite adapter](../../src/piolet/infrastructure/sqlite.py), and outbound providers. Checkout data and dotenv live under root `piolet/`. Containers use `/data`. |
| WhatsApp ingress | [Verification and HTTP error mapping](../../src/piolet/interfaces/whatsapp.py) serve both entry points. [Payload parsing](../../src/piolet/interfaces/messages.py) reads changes lazily and normalizes supported messages for the shared turn. |
| Configuration | [Shared and local settings](../../src/piolet/config.py) resolve dotenv, data paths, WhatsApp, and AI credentials. [Cloud settings](../../src/cloud/config.py) select the route, worker domain, DSN, and task configuration at the relevant operation. |
| Domain | [Catalog](../../src/piolet/domain/catalog.py) owns product data. [Quotation rules](../../src/piolet/domain/quotations.py) own quantity, pricing, draft resolution, and confirmation eligibility. [Command parsing](../../src/piolet/domain/commands.py) owns deterministic intent and authorization. |
| Application | [Shared turn processing](../../src/piolet/application/turns.py) resolves text and voice, applies one transaction, and sends after commit. [Order use cases](../../src/piolet/application/orders.py) and [order storage contract](../../src/piolet/application/order_store.py) serve both modes. [Intent interpretation](../../src/piolet/application/interpretation.py) validates optional proposals. [Business rules](../../docs/business-rules.md) |
| Outbound adapters | [SQL order storage](../../src/piolet/infrastructure/order_sql.py) and [event storage](../../src/piolet/infrastructure/turn_sql.py) share queries. [Meta messaging](../../src/piolet/infrastructure/meta.py), [transcription](../../src/piolet/infrastructure/voice.py), and [Groq intent proposals](../../src/piolet/infrastructure/groq.py) implement outbound effects. |
| Cloud | `cloud.api:webhook`, `cloud.api:publisher` and `cloud.api:worker` are the [ASGI entry points](../../src/cloud/api.py). The [pipeline](../../src/cloud/pipeline.py) orchestrates durable receipt, publication, and processing with the [PostgreSQL outbox adapter](../../src/cloud/outbox.py). [Task transport](../../src/cloud/transport.py) publishes references. `python -m cloud.db orders` initializes schema using the SQL packaged beside [cloud.db](../../src/cloud/db.py). |
| Packaging | [pyproject.toml](../../pyproject.toml) installs `piolet`, `cloud`, and the legacy `whatsapp` shim. Install `.[cloud]` for GCP and PostgreSQL dependencies or the full offline test suite. The standalone image uses the base dependencies. |
| Deployment | [Docker recipes](../../docker/) install the project from the repository root. [Compose](../../compose.yaml) maps `127.0.0.1:18878` to `8080` and keeps the named `/data` volume. [Terraform](../../infra/) configures Cloud Run roles and identities. [CI](../../.github/workflows/ci.yml) verifies both images before handing artifacts to release workflows. |

## Validation

- `python -m unittest discover -s tests -t . -v` runs the database-free suite across [unit](../../tests/unit/), [integration](../../tests/integration/), [contract](../../tests/contract/), and [end-to-end](../../tests/e2e/) tests. Shared synthetic PostgreSQL role helpers live under [fixtures](../../tests/fixtures/).
- The [PostgreSQL harness](../../scripts/check_postgres.py) runs the installed bootstrap command and the two PostgreSQL test modules in a disposable local cluster. The [image smoke script](../../scripts/smoke.py) exercises both images with networking disabled. [Technical guide](../../docs/technique.md#recette-reproductible-sans-déploiement)
- SQLite and the restricted PostgreSQL worker run the same [turn storage assertions](../../tests/fixtures/turn_storage.py).

## Targeted discovery

```sh
git ls-files src tests
python -m tools.code_index build --limit 8
python -m tools.code_index outline src/piolet/application/orders.py --limit 8
python -m tools.code_index symbol piolet.application.turns.process_turn --source --max-lines 15
python -m tools.code_index symbol cloud.pipeline.work --source --max-lines 12
```

The index reparses eligible tracked Python paths and resolves imports by their installed names. Use `rg` or `git ls-files` for configuration, fixture paths and untracked files excluded from the index. Import-based test links are leads. [Refactoring plan](../../docs/refactoring-plan.md)
