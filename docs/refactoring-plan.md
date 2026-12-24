# PIOLET refactoring plan

## Target architecture

Use Ports and Adapters around the shared orders conversation. Keep FastAPI, SQLite, PostgreSQL, and the existing GCP scheduler and queue. Standalone remains one process with a local store. Cloud retains its webhook, publisher, and worker processes with separate credentials in the same image. Both deployments use the same quote and order policy. Existing delivery and acknowledgement timing belong to each deployment. The [audit](architecture-audit.md) describes the coupling behind this proposal.

| Location | Responsibility |
| --- | --- |
| `src/piolet/domain/` | Catalog, quantity and price calculation, draft and quote transitions, confirmation eligibility, and typed order outcomes. Methods operate on values and current state. |
| `src/piolet/application/` | Interpret a normalized turn, apply the order use case, and map outcomes to replies. Own the use-case boundaries for loading state and atomically applying a turn. Keep deterministic authorization ahead of model-assisted classification. |
| `src/piolet/infrastructure/` | SQLite and PostgreSQL persistence and transaction adapters, Meta messaging, voice transcription, and the optional Groq classifier. Keep PostgreSQL outbox SQL, GCP task publication, and role-specific orchestration under the existing `cloud/` deployment package during this migration. |
| `src/piolet/interfaces/` | FastAPI webhook parsing and response mapping, standalone app composition, and CLI startup. Expose shared signed-envelope decoding as needed by `cloud.api`. |
| `src/piolet/config/` | Settings needed at composition. Start with a small module if one suffices. Keep local dotenv loading and cloud process-role credential selection explicit. |
| `tests/unit/` | Deterministic domain calculations, command parsing and application outcomes with controlled time. Include the existing discovery test in this suite or retain its path with an explicit CI command. |
| `tests/integration/` | SQLite and isolated PostgreSQL behavior, transactions, old data, outbox and restricted SQL roles. |
| `tests/contract/` | HTTP shapes, signature and routing contracts, provider request/response handling through fake HTTP transports, task envelopes, and CLI/ASGI import compatibility. |
| `tests/e2e/` | Existing synthetic end-to-end conversation and image smoke workflows. The image smoke script may stay under `scripts/` as the existing executable entry point. |

Create a directory when its first responsibility moves. Keep a single installed owner of the `piolet` package. The initial extraction may use subpackages under the current `piolet/`. In the eventual source-layout change move the package and compatibility modules together, and install it in the development environment and both images. The root `piolet/` can still hold Docker and local configuration assets. Leave no root-level Python package that shadows the installed one. Keep `cloud.api`, `cloud.db` and their SQL assets available to the cloud runtime.

### Dependency direction

```text
Standalone composition and cloud entry points
    -> HTTP interface and deployment orchestration
    -> application use cases -> domain

Composition -> concrete infrastructure adapters
Concrete adapters -> use-case contracts and domain values
```

Put a contract at a real boundary where the use case needs an effect or two deployments need different implementations. The initial candidates are conversation persistence with a transaction boundary, voice transcription, optional intent proposals, and reply delivery. Small callables or protocols suffice. Transport authentication, credentials, SQL, framework types, and graph plumbing stay outside domain rules. Keep deployment receipt and scheduling separate from quote and confirmation behavior. Keep conditional stock updates and idempotency constraints in the persistence layer as enforcement of application invariants.

## Compatibility requirements

- Preserve Python 3.13 and the entry points `python -m piolet`, `piolet.webhook:app`, `cloud.api:webhook`, `cloud.api:publisher`, `cloud.api:worker`, and `python -m cloud.db orders`. Keep `POST /webhook`, the GET challenge, `POST /publish`, and `POST /work` assigned to their existing service roles. Preserve current response and retry behavior during the structural steps. Review changes separately against BR-C07.
- Preserve loopback development on `8788`, Docker's internal `8080`, and Compose's loopback mapping to `18878`. Preserve `piolet/.env`, environment key names, and the default existing SQLite data location for source runs. Preserve `PIOLET_DATA_DIR`, the `/data` mount, and SQLite file permissions. Do not infer the persisted file path from the installed package directory.
- Preserve the data model observed by existing databases, SQL role grants, and the durable task token and deduplication keys. Keep PostgreSQL SQL assets and schema initialization available. Verify old SQLite databases open without reseeding stock or changing already-persisted sale totals. Schema changes require tests on existing rows, a rollback decision, and compatibility with admitted work.
- Preserve quote versions, French reply contracts, deterministic confirmation, history isolation, and the at-most-once sale invariant. Keep conservative no-automatic-resend behavior where outbound delivery might have started. [Business rules](business-rules.md)
- Preserve Cloud Run identities, private invocation, secret role boundaries, scheduler and task audience, task names and reference-only payload, and existing CI image and artifact handoff. Keep both images running as non-root and free of tests, developer env files and persisted databases. [Terraform](../infra/main.tf) · [CI](../.github/workflows/ci.yml)

## Incremental migration

| Step | Work and dependency | Acceptance criteria | Main regression risk |
| --- | --- | --- | --- |
| 0 · Establish executable baselines | Use the documented Python 3.13 environment and the audit's offline results. Complete the isolated PostgreSQL and Terraform checks, and build and smoke-test both images from the current tree. Record the SHA and environment with results. | Each current suite runs through the documented entry point in a suitable environment. A baseline record identifies test counts and any pre-existing failures before changing behavior. | Dependency drift can be confused with a code regression. Never substitute a historical green run for this gate. |
| 1 · Capture behavior and move test entry points | A07. Add characterization for same-chat overlaps, duplicate admission and delivery, old/wrong quote confirmations, both databases competing for final stock, rollback around sale/event writes, provider failure and durable outbox recovery. Use separate test locations with CI discovery and harness changes in the same patch. Keep a forwarding runner temporarily if team workflows require one. | Old scenario assertions still run. Review test counts before and after the move. Offline fixtures are synthetic and fail if a provider call escapes the doubles. PostgreSQL checks still run under applicable restricted roles. | Silent discovery loss, accidental network calls, flaky timing. Use barriers and a controllable clock. |
| 2 · Extract deterministic rules | A06 and A10 after steps 0–1. Separate catalog and arithmetic, transitions, and the authorization parser from SQL, provider calls and reply text. Introduce one definition of active draft and lifetime. Keep the current order wrapper and copy. Evaluate replacing the single-tool graph with direct dispatch as a small independent change. | Unit tests import and exercise pure rules without infrastructure. Existing conversation and PostgreSQL outputs match the baseline for quote, draft, confirm, cancel, catalog and history. Confirm atomic stock and sale invariants in both stores. | Reply differences, ambiguous command changes, replacing a quote at a different stage, and legacy price drift. |
| 3 · Extract storage and share the turn entry point | A06 and A09 after step 2. Introduce typed storage operations at the transaction boundary. Move SQL and legacy initialization to their respective adapters. Share normalized-turn handling through adapters for text classification, voice, and Meta messaging. Preserve cloud outbox admission and scheduling and standalone inline handling. | The same behavior fixtures run against both modes and both repositories. No adapter translates SQL placeholders for domain code. Existing SQL roles pass integration checks. Retry after an ambiguous send cannot repeat a sale or automatically resend. | Transaction scope shifts, a psycopg/SQLite mismatch, and replay or ordering drift. |
| 4 · Consolidate configuration and ship the package layout | A08, A11–A16 after steps 1–3. Unify signed-envelope parsing while preserving existing HTTP behavior. Introduce role-specific settings and explicit dependency metadata. Switch to the canonical installed `src/piolet` package and update both Dockerfiles, build allowlists, CI and scripts together. Keep public import shims where required. Update operational links and check discovery of moved symbols, including tracked config through targeted search. | Run a clean install, test imports outside the checkout, and exercise all documented entry points and access boundaries in both images. Run Compose/config compatibility checks, PostgreSQL bootstrap using packaged SQL, Terraform plan tests, and offline image smoke checks. Verify release inputs and artifact names by inspecting CI wiring. | Import shadowing, missing SQL or dependencies in images, altered data path, widened secret requirements. |
| 5 · Apply approved behavior corrections in separate changes | A01–A05 and A08, with A10 policy changes as appropriate. Risk can justify a narrowly scoped fix after step 1 rather than waiting for the package move. Settle BR-C01–BR-C07 with the product and operating owners. Use separate changes for ordering, terminal outbox handling, reconciliation, ingress error/size policy and retention. | Reproduce each failure with synthetic fixtures before fixing it. Verify late and duplicate events, ambiguous sends, terminal heads followed by later turns, distinct conversations competing for stock, and retention with replay. Exercise old schema and pending work during rollback tests. Confirm provider retries and privacy scope before externally visible changes. | Duplicate effects, loss of delivery evidence, blocked chat, dropping old work, or changing documented behavior prematurely. |

## Structural phase decisions

The source layout and test migration landed ahead of the rule and persistence extractions. The catalog is in the domain package, the standalone turn handler is in application, outbound adapters and SQLite bootstrap are in infrastructure, and webhook handling is in interfaces. The standalone composition root still exports `piolet.webhook:app`. The combined order module, classifier, and transaction scopes move intact until their respective extraction steps. Standalone configuration uses one module for path resolution and line selection. Cloud role settings and signed ingress retain their existing behavior.

The `piolet` wheel installs `piolet`, `cloud`, and the legacy `whatsapp` helper shim. Only installations with the `cloud` extra pull the GCP and PostgreSQL dependencies. The SQL schema and grants ship as package data. The `piolet/` directory at the repository root holds the dotenv template and remains the location for checkout data and Compose's optional environment file. The container keeps `/data` as its storage mount.

## Conversation extraction decisions

Both entry points normalize WhatsApp input and call one application turn. The application resolves deterministic commands before consulting a proposal provider and validates the proposal schema before dispatch. Quotation arithmetic and eligibility take domain values. Application use cases update the conversation through a storage contract and map results to French replies. Direct dispatch replaced the graph, which ran one handler per turn.

SQL adapters share conversation queries. SQLite claims the event under an immediate write transaction. PostgreSQL admits work to the outbox separately and claims the turn under the worker's conversation session lock. Both modes commit the event claim, order writes, and staged reply together before sending. [Business rules and open decisions](business-rules.md)

## Infrastructure integration decisions

Both webhook entry points use the same GET verification, signed-body decoding, and lazy change parsing. Standalone processes messages inline. Cloud commits admission per change and retains the existing raw WhatsApp message inside each outbox row so pending work can survive an image change. The PostgreSQL outbox adapter owns the SQL for admission locks, publication, and worker coordination. Cloud role orchestration owns when those operations run.

Standalone and cloud worker composition supply Meta messaging, transcription, and the optional Groq interpreter to the shared turn. The runtime reads settings at the operation that needs them, with standalone dotenv loading during startup. Cloud receipt, publication, and work each load their own settings. Shared ingress diagnostics log exception types and HTTP status codes without request bodies or provider error text. Meta retains its 20-second timeout, transcription 40 seconds, Groq proposals 6 seconds, and task submission 8 seconds. Existing queue replay handles task submission failures, and ambiguous Meta delivery remains recorded as uncertain.

SQLite and PostgreSQL run the same storage contract assertions for rollback, reply staging, and the separate delivery update.

## Validation and rollout gates

1. Run focused checks for each change, then the affected complete suites using [CI](../.github/workflows/ci.yml) and the [technical guide](technique.md#recette-reproductible-sans-déploiement). Require separate evidence for standalone, PostgreSQL with restricted roles, Terraform mocked plans, and both network-disabled images whenever the package, storage or deployment boundary changes.
2. Keep SQLite upgrades compatible with legacy rows and data paths. Keep cloud schema changes additive while old images can still process queued tokens. Test both forward and rollback reads before a destructive schema step. Record when a rollback would require data reconciliation.
3. For a later authorized cloud rollout, verify pending and uncertain work, preserve task and routing contracts and know which image version each role runs. If rolling back needs a pause, suspend publication and reconcile uncertain operations before replay decisions. [Operational recovery](technique.md#L68)
