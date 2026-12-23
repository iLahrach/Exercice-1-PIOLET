# PIOLET repository map

## Runtime and build entry points

| Area | Start here |
| --- | --- |
| Standalone | `python -m piolet` starts Uvicorn on `127.0.0.1:8788`. `piolet.webhook:app` composes the [HTTP adapter](../../src/piolet/interfaces/whatsapp.py), [standalone turns](../../src/piolet/application/turns.py), [SQLite bootstrap](../../src/piolet/infrastructure/sqlite.py), and [settings](../../src/piolet/config.py). Checkout data and dotenv live under root `piolet/`. Containers use `/data`. |
| Shared runtime | [Catalog](../../src/piolet/domain/catalog.py), [intent](../../src/piolet/intent.py), and [orders](../../src/piolet/orders.py) serve both deployments. [Meta messaging](../../src/piolet/infrastructure/meta.py) and [voice transcription](../../src/piolet/infrastructure/voice.py) are outbound adapters. See the [verified business rules](../../docs/business-rules.md). |
| Cloud | `cloud.api:webhook`, `cloud.api:publisher` and `cloud.api:worker` are the [ASGI entry points](../../src/cloud/api.py). The [pipeline](../../src/cloud/pipeline.py) admits and processes turns through the outbox. [Task transport](../../src/cloud/transport.py) publishes references. `python -m cloud.db orders` initializes schema using the SQL packaged beside [cloud.db](../../src/cloud/db.py). |
| Packaging | [pyproject.toml](../../pyproject.toml) installs `piolet`, `cloud`, and the legacy `whatsapp` shim. Install `.[cloud]` for GCP and PostgreSQL dependencies or the full offline test suite. The standalone image uses the base dependencies. |
| Deployment | [Docker recipes](../../docker/) install the project from the repository root. [Compose](../../compose.yaml) maps `127.0.0.1:18878` to `8080` and keeps the named `/data` volume. [Terraform](../../infra/) configures Cloud Run roles and identities. [CI](../../.github/workflows/ci.yml) verifies both images before handing artifacts to release workflows. |

## Validation

- `python -m unittest discover -s tests -t . -v` runs the database-free suite across [unit](../../tests/unit/), [integration](../../tests/integration/), [contract](../../tests/contract/), and [end-to-end](../../tests/e2e/) tests. Shared synthetic PostgreSQL role helpers live under [fixtures](../../tests/fixtures/).
- The [PostgreSQL harness](../../scripts/check_postgres.py) runs the installed bootstrap command and the two PostgreSQL test modules in a disposable local cluster. The [image smoke script](../../scripts/smoke.py) exercises both images with networking disabled. [Technical guide](../../docs/technique.md#recette-reproductible-sans-déploiement)

## Targeted discovery

```sh
git ls-files src tests
python -m tools.code_index build --limit 8
python -m tools.code_index outline src/piolet/orders.py --limit 8
python -m tools.code_index symbol cloud.pipeline.work --source --max-lines 12
```

The index reparses eligible tracked Python paths and resolves imports by their installed names. Use `rg` or `git ls-files` for configuration, fixture paths and untracked files excluded from the index. Import-based test links are leads. [Refactoring plan](../../docs/refactoring-plan.md)
