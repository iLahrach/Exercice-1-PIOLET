# PIOLET architecture audit

## Scope and evidence

This is a historical audit. The links point to the corresponding files in the current layout.

The audit covers the standalone WhatsApp application and the GCP orders deployment at `d385ddfa00e8278509297dc10a94a63e6220de0c` on `refactor/architecture-and-ai-context`. The starting worktree contained the uncommitted discovery changes recorded in the handoff. The pre-refactoring stash remained intact. Findings distinguish observed code paths from effects inferred from those paths.

The repository map and symbol index identified 50 tracked paths, 19 Python modules, 92 declarations and zero unavailable eligible source paths. By physical lines and AST branch points, the highest-priority production modules were `piolet/orders.py` (250, 32), `piolet/intent.py` (172, 20), `cloud/pipeline.py` (142, 17) and `whatsapp.py` (140, 13). The 205-line `cloud/integration.py` is a test module. Branch points describe source structure. The resolved local import graph showed no cycle. Direct imports, entry-point wiring, SQL, and test bodies supplied the evidence below. See the [repository map](../.agents/context/repository-map.md).

The standalone HTTP adapter invokes SQLite conversation processing inline. Cloud has three HTTP entry points in one image. The webhook durably admits work to PostgreSQL, the publisher schedules the head of each conversation, and the worker applies the same quote and order code against PostgreSQL. No dashboard integration surfaced in the audited entry points or tracked imports. Keep the two deployment modes and their existing trust boundaries. See [standalone composition](../src/piolet/webhook.py#L13), [cloud composition](../src/cloud/api.py#L17), and [cloud processing](../src/cloud/pipeline.py#L31).

**Severity** High indicates a credible risk to order correctness, service continuity, or customer data. Medium indicates material coupling, operations risk, or missing safeguards. Low indicates localized maintenance or context cost. Dependencies below refer to prerequisite findings or decisions.

## Findings

### A01 · High · Standalone turns can apply stale conversation context

- **Location and evidence** `piolet.service.handle` reads the active draft and interprets the turn before `BEGIN IMMEDIATE`. The transactional event insertion deduplicates writes, but concurrent distinct events can interpret the same earlier context and acquire the write lock in a different order. Sending happens after commit and can also finish out of order. Concurrent duplicates may both call inference before one wins the insert. Cloud serializes processing via a session lock and a head-of-channel check. [Standalone handler](../src/piolet/application/turns.py#L11) · [Cloud worker](../src/cloud/pipeline.py#L109)
- **Impact** Concurrent turns can pair a follow-up with stale context or return replies in a different order. A duplicate can consume provider capacity without repeating the order write.
- **Correction** Define the intended standalone ordering guarantee. Characterize interleavings, then serialize or validate the context used to apply a turn. Keep remote work outside the SQLite write transaction and preserve deduplication across restarts.
- **Regression risk** High. Lock placement can increase contention, block different chats, or change handling of late messages.
- **Dependencies** A07 coverage and an explicit ordering decision.

### A02 · High · Exhausted cloud work blocks its conversation

- **Location and evidence** `cloud.pipeline.publish` skips rows with three publication cycles and refuses to schedule any row with an unfinished predecessor. `work` also refuses later rows. A failure before the event is recorded, such as a transcription failure, can leave the head unfinished. The configured alert observes stalled work. No terminal transition or reconciliation command appears in the audited worker or publisher. [Publisher](../src/cloud/pipeline.py#L55) · [Worker](../src/cloud/pipeline.py#L109) · [Alert](../infra/main.tf#L209)
- **Impact** One unresolved head can stop subsequent turns for a conversation and keep its payload in storage.
- **Correction** Define a terminal or quarantined state and a documented reconciliation procedure. Decide when later turns may resume. Keep explicit rules for events whose reply may have been sent.
- **Regression risk** High. Skipping a head can break draft and confirmation ordering. Replaying it can repeat an outbound effect.
- **Dependencies** A07 recovery coverage. Agree delivery states and retention with the A04 and A05 corrections before choosing how to release a blocked conversation.

### A03 · Medium · Cloud admission holds multiple conversation locks per transaction

- **Location and evidence** `cloud.pipeline.ingest` takes transaction-scoped advisory locks in message traversal order inside one transaction per change. For multi-chat changes, overlapping transactions could acquire the same locks in opposite order. Earlier changes in the request can already be committed when a later one fails. `queue` suppresses re-admission by event key. The possible deadlock is inferred from lock ordering. The upstream batch shape was outside the audit. [Admission and deduplication](../src/cloud/pipeline.py#L23) · [Receipt error handling](../src/cloud/api.py#L27)
- **Impact** Affected batches can fail and require webhook replay. A partial batch may already be durable.
- **Correction** Define the batch atomicity contract and test concurrent admission with synthetic multi-chat fixtures. If multi-chat changes are supported, use consistent lock ordering while retaining per-chat admission order and deduplication.
- **Regression risk** Medium. Changing commit boundaries can change acknowledgement and replay behavior.
- **Dependencies** A07 coverage. Independent of the standalone ordering decision.

### A04 · High · Delivery uncertainty is persisted without a complete recovery contract

- **Location and evidence** `piolet.service.handle` and `cloud.pipeline.shop` apply the order and commit `sending` before calling Meta. A send exception records `uncertain`. Cloud `work` converts a stranded `sending` on retry and finishes the outbox row. Standalone returns on any prior event, so a process interruption can leave `sending` indefinitely. `whatsapp.Gateway.send` returns a provider message ID that neither caller stores. The cloud worker has a `queued` branch even though the inspected writers do not create that event state, and `shop` inserts a new event. [Standalone event lifecycle](../src/piolet/application/turns.py#L36) · [Cloud event lifecycle](../src/cloud/pipeline.py#L93) · [Gateway return value](../src/piolet/infrastructure/meta.py#L64)
- **Impact** Stock and sale may be committed while the customer has no reply. Operator reconciliation has limited local evidence. The existing no-automatic-resend behavior protects against duplicate replies after an ambiguous send.
- **Correction** Specify state transitions and evidence used for reconciliation. Keep order mutation and delivery outcome distinct. Evaluate whether a provider receipt reference is needed and define its retention before storing it. Check old data before removing any state branch.
- **Regression risk** High around post-commit failures, old event rows, and accidental resends.
- **Dependencies** A07 failure-window coverage and A08 failure classification. Agree retention before adding delivery receipt references.

### A05 · High · Sensitive payload retention and provider transfer have no explicit policy

- **Location and evidence** `cloud.pipeline.queue` stores the full message object and a line/sender channel. `work` nulls the body only on finish. Both stores retain event identifiers, replies, and conversation-linked business state. Draft expiry acts as a read filter. The audited schema and runtime paths contain no general purge. `piolet.intent.propose` sends the current original text to Groq on fallback, which may include customer-entered sensitive content. `piolet.voice.Gateway.transcribe` sends audio to the selected provider. The README acknowledges both transfers for demo use. [Outbox schema](../src/cloud/common.sql#L1) · [Outbox completion](../src/cloud/pipeline.py#L143) · [Standalone schema](../src/piolet/infrastructure/sqlite.py#L10) · [Text transfer](../src/piolet/intent.py#L41) · [Audio transfer](../src/piolet/infrastructure/voice.py#L11) · [Demo guidance](../README.md#L140)
- **Impact** Data can persist beyond its operational need or cross the provider boundary without an agreed policy for real customer use. Failure to complete an outbox row extends retention.
- **Correction** Agree purpose and retention per field and record type. Minimize admitted fields and provider inputs where feasible. Define cleanup, provider configuration, and operator access. Preserve minimal deduplication information for the agreed replay horizon.
- **Regression risk** High if cleanup permits duplicate processing, removes history, or weakens reconciliation evidence.
- **Dependencies** A07 retention, replay, and payload-minimization coverage. Agree a replay horizon and reconciliation needs before enabling cleanup.

### A06 · Medium · Order policy is embedded in storage, presentation, and graph execution

- **Location and evidence** `piolet.orders.Session`, `quote`, `confirm`, `history`, and `build` combine SQLite typing, raw SQL, pricing and state transitions, French copy, legacy migration, and a process-global compiled graph. Each graph branch invokes one tool and terminates. `cloud.db.Database.execute` shares these queries by replacing every `?` with `%s`. `piolet.intent.interpret` mixes deterministic authorization parsing with a model-backed fallback. `whatsapp.create_webhook` mixes HTTP composition, local startup, envelope traversal, and gateway construction. [Order session](../src/piolet/orders.py#L32) · [Order graph](../src/piolet/orders.py#L220) · [SQL translation](../src/cloud/db.py#L14) · [Intent precedence](../src/piolet/intent.py#L95) · [Webhook composition](../src/piolet/interfaces/whatsapp.py#L51)
- **Impact** A change to quote policy, reply copy, or SQL can affect both deployments at once. Isolated rule tests need runtime and storage pieces that add little to the rule under test.
- **Correction** Extract typed order decisions and use cases, keep database-specific SQL and migrations in adapters, and render replies separately from state transitions. Evaluate simple dispatch after proving graph parity. Keep transaction ownership explicit.
- **Regression risk** High for legacy rows, SQL behavior, exact replies and single-sale invariants.
- **Dependencies** A07 characterization, A09 boundary choices, and A10 authoritative rule decisions.

### A07 · Medium · Test placement and gaps make the migration difficult to verify

- **Location and evidence** `piolet.test_conversation.Conversation` and `piolet.test_webhook.Webhook` live beside deployed modules. `cloud.integration.Cloud` lives under the cloud package. CI discovers only the standalone package and invokes an explicit cloud harness. The untracked discovery test is outside both CI commands. Existing tests cover replacement, cross-channel turns, legacy SQLite rows, model output restrictions, concurrent cloud token replay, uncertain cloud sends, and some restricted SQL roles. Targeted searches found no tests for concurrent distinct local turns, different chats competing for the last stock in both stores, crash between send and state write, exhausted heads, or failure halfway through a multi-change receipt. Gateway tests use mocks and the cloud harness strips provider credentials. Standalone webhook tests patch environment keys and run a dotenv-capable real lifespan; cloud sometimes relies on private module patch paths. [Conversation tests](../tests/integration/test_conversation.py#L16) · [Standalone webhook tests](../tests/e2e/test_webhook.py#L18) · [Cloud integration tests](../tests/integration/postgres_integration.py#L21) · [Harness](../scripts/check_postgres.py#L54) · [CI commands](../.github/workflows/ci.yml#L17)
- **Impact** Changes to module layout, adapter contracts, or failure handling can break behavior without a representative offline test. Existing environment and patch-target coupling increases test maintenance.
- **Correction** Preserve behavioral assertions. Add the named regression cases with synthetic fixtures, controlled scheduling, isolated stores, and injected no-network adapters. Add provider contract tests for parsing, timeouts, and sanitized errors through mocked transports. Move suites with discovery and CI changes in the same step.
- **Regression risk** Medium. Discovery can silently skip suites and fixture refactors can weaken assertions.
- **Dependencies** A11 for packaging and CI changes. Capture current behavior before fixes to A01–A06 and A08–A10.

### A08 · Medium · HTTP ingress and failure policies drift

- **Location and evidence** `whatsapp.signed` and `cloud.api.receive` each implement signature verification and JSON dispatch. Both read the entire request before checking it and expose no application-level size limit in these functions. Missing secret lookup occurs outside each error mapping block. Malformed signed payloads and transient application failures can both travel through the broad 503 mapping. `cloud.api.work` similarly maps invalid token contents and operational failures to 503 once in the route. Cloud receipt suppresses exception details, while standalone logs exception type and an optional upstream status. No relay limit was verified. [Standalone signed entry](../src/piolet/interfaces/whatsapp.py#L30) · [Cloud receipt](../src/cloud/api.py#L27) · [Cloud worker route](../src/cloud/api.py#L68)
- **Impact** Large bodies can consume resources at the app boundary. Permanent failures can be retried as transient failures. Sanitized but inconsistent diagnostics make failures harder to triage.
- **Correction** Share one signed-envelope adapter with bounded reads and structure validation. Define separate handling for invalid input, setup errors, transient processing and uncertain delivery. Keep raw-body signature checks, sanitize logs and confirm sender retry semantics before changing statuses.
- **Regression risk** High if valid batches are rejected or HTTP changes alter provider retry.
- **Dependencies** A07 HTTP and error contracts, A12 role-specific settings.

### A09 · Medium · Shared turn orchestration is duplicated between deployments

- **Location and evidence** `piolet.service.handle` and `cloud.pipeline.shop` both extract text or transcribe voice, load active draft context, invoke the same interpreter and order routine, and persist delivery progress. `whatsapp.create_webhook.process` and `cloud.pipeline.ingest` each traverse Meta payloads and route messages. The standalone path and cloud pipeline deliberately have different acknowledgement, scheduling, and locking boundaries. [Standalone turn](../src/piolet/application/turns.py#L11) · [Cloud turn](../src/cloud/pipeline.py#L78) · [Standalone payload traversal](../src/piolet/interfaces/whatsapp.py#L67) · [Cloud ingestion](../src/cloud/pipeline.py#L31)
- **Impact** Rule-adjacent behavior can drift. Consolidation across the wrong boundary would erase real deployment semantics.
- **Correction** Share message decoding and a normalized turn use case after each mode admits work. Compose text inference, voice transcription and message delivery as separate adapters. Keep SQLite inline processing and PostgreSQL outbox orchestration in their current roles.
- **Regression risk** High for order, acknowledgement timing, and audio provider call counts.
- **Dependencies** A01 and A04 behavior decisions, A07 parity tests, A08 HTTP contracts.

### A10 · Medium · Catalog, draft, and replacement rules have several sources of truth

- **Location and evidence** `piolet.orders.quote` hardcodes hydrofuge area and price in the prompt already represented by `piolet.catalog.PRODUCTS`. It repeats draft expiry calculations and marks the open quote replaced before checking completeness or stock. `guide`, `piolet.service.handle`, and `cloud.pipeline.shop` separately query active hydrofuge draft context. `orders.migrate` reconstructs some historical totals using current catalog prices. [Catalog](../src/piolet/domain/catalog.py#L4) · [Quote and draft lifecycle](../src/piolet/orders.py#L116) · [Guide](../src/piolet/orders.py#L187) · [Legacy backfill](../src/piolet/orders.py#L17) · [Local draft read](../src/piolet/application/turns.py#L26) · [Cloud draft read](../src/cloud/pipeline.py#L85)
- **Impact** Product updates can disagree across replies. The existing quote may become unavailable before a replacement can be confirmed. Backfilled totals can differ from past listed prices if the catalog changed.
- **Correction** Use one catalog source and one draft lifetime/context policy with a controllable clock. Decide when to supersede a quote and how to treat legacy rows without a historical price snapshot.
- **Regression risk** High for draft follow-ups, replacement, copy, and existing records.
- **Dependencies** A07 legacy and pricing tests. Resolve BR-C01 and BR-C05 in [business rules](business-rules.md).

### A11 · Medium · Deployment and validation assume the flat package layout

- **Location and evidence** Both Dockerfiles copy flat Python globs. Their ignore files allowlist flat files and exclude tests by names. Cloud copies the SQL files beside `cloud.db.migrate`. `infra/main.tf` pins ASGI import targets. Compose fixes the local env path and persistent mount. CI, `scripts/smoke.py`, and `scripts/check_postgres.py` assume the current imports and relative paths. Image publishing and release workflows consume the reusable CI artifacts. [Local image](../docker/local.Dockerfile#L1) · [Cloud image](../docker/cloud.Dockerfile#L1) · [Cloud ignores](../.dockerignore#L1) · [Compose](../compose.yaml#L2) · [Cloud Run targets](../infra/main.tf#L75) · [Publisher target](../infra/main.tf#L119) · [CI artifacts](../.github/workflows/ci.yml#L39) · [PostgreSQL harness](../scripts/check_postgres.py#L70)
- **Impact** A directory move can pass from the repo root while failing to import or find SQL inside an image. Changing CI artifacts can break image promotion.
- **Correction** Design the packaging and test-discovery move as a coordinated change. Preserve entry points via thin compatibility modules, verify SQL resource availability, and retain the current image and release contracts.
- **Regression risk** High for image startup, data-path continuity, bootstrap, and rollout.
- **Dependencies** A07 contract fixtures and A13 dependency plan. See [migration plan](refactoring-plan.md).

### A12 · Medium · Configuration is resolved at several times and scopes

- **Location and evidence** `piolet.webhook.app` reads the data directory at import. `whatsapp.create_webhook.lifespan` loads dotenv into process state, while `config`, `whatsapp.Gateway.graph`, `piolet.voice.Gateway.transcribe`, `cloud.db.connect`, `cloud.pipeline.routing`, and `cloud.transport.enqueue` read different values on demand. `cloud.transport.session` caches an ADC-backed client per process. Terraform provides distinct role secrets and pins version references. [Local composition](../src/piolet/config.py#L7) · [Dotenv lifespan](../src/piolet/interfaces/whatsapp.py#L51) · [Graph client](../src/piolet/infrastructure/meta.py#L11) · [Transcriber](../src/piolet/infrastructure/voice.py#L11) · [Cloud DB](../src/cloud/db.py#L32) · [Cloud route](../src/cloud/pipeline.py#L16) · [Task transport](../src/cloud/transport.py#L12) · [Role settings](../infra/main.tf#L6)
- **Impact** Missing or inconsistent settings may surface on first use. Global environment and cached clients complicate app/test isolation. Cloud role isolation can regress if configuration is centralized into one required secret set.
- **Correction** Load and validate typed role-specific settings at composition. Inject clocks and client lifetimes where needed. Preserve environment names, local dotenv precedence and the offline startup contract. Validate optional provider credentials when their feature is enabled.
- **Regression risk** Medium for offline startup, old Compose environments and private service roles.
- **Dependencies** A07 configuration contracts and the provider decision in BR-C04.

### A13 · Medium · Dependency boundaries are implicit

- **Location and evidence** `piolet/requirements.txt` pins the standalone dependencies and `cloud/requirements.txt` is additive through CI and Docker. Python code imports Starlette directly while its version is resolved via FastAPI. LangGraph is used by `piolet.orders.build` for a single handler per turn. The tracked tree contains no Python packaging metadata or complete resolved lock. Static import evidence did not establish an unused declared direct dependency. [Standalone requirements](../pyproject.toml#L10) · [Cloud requirements](../pyproject.toml#L20) · [Direct Starlette import](../src/cloud/api.py#L8) · [Graph dispatch](../src/piolet/orders.py#L232) · [Image installation](../docker/cloud.Dockerfile#L4)
- **Impact** Dependency resolution and role-specific installation contracts are encoded across multiple consumers. The graph adds runtime surface to both images.
- **Correction** Make shared and cloud-only dependency ownership explicit and verify a clean Python 3.13 install for both images. Declare direct runtime imports or use the appropriate existing public surface. Consider removing LangGraph only after behavior parity.
- **Regression risk** Medium for transitive compatibility, install order, and graph behavior.
- **Dependencies** A06 and A07 before simplifying the graph. Coordinate packaging with A11.

### A14 · Low · Operational documentation leaves important distinctions implicit

- **Location and evidence** `docs/technique.md` links the outbox description to `cloud/orders.sql` although `cloud/common.sql` defines it. The guide gives host SQLite paths and ports while the Docker docs and Compose describe a different mount and binding. The setup guide documents Groq; `piolet.voice.Gateway.transcribe` can fall back to `OPENAI_API_KEY`, which the cloud worker configuration does not supply. Historical validation counts are presented separately from this audit. [Technical guide](technique.md#L7) · [Outbox link](technique.md#L22) · [Actual schema](../src/cloud/common.sql#L1) · [Compose mapping](../compose.yaml#L8) · [Voice configuration](../README.md#L99) · [Fallback](../src/piolet/infrastructure/voice.py#L11) · [Cloud worker settings](../infra/main.tf#L13)
- **Impact** Readers can follow the wrong data path or assume a provider choice or validation result applies to their mode.
- **Correction** Correct links, label per-mode paths, ports and provider support, and associate validation results with the tested revision.
- **Regression risk** Low. Document existing behavior and separately record any approved configuration changes.
- **Dependencies** A12 and the provider decision in BR-C04.

### A15 · Low · Legacy branches enlarge the gateway surface

- **Location and evidence** `whatsapp.Gateway.send` supports PDF upload and sets `delivery_stage`. Both tracked order send call sites supply `None` for PDF, and targeted search found no reader of `delivery_stage` or caller supplying `create_webhook.status_handler`. The smoke script checks former dashboard and document dependencies are absent. [Gateway](../src/piolet/infrastructure/meta.py#L48) · [Local sender](../src/piolet/application/turns.py#L49) · [Cloud sender](../src/cloud/pipeline.py#L101) · [Factory](../src/piolet/interfaces/whatsapp.py#L51) · [Smoke checks](../scripts/smoke.py#L11)
- **Impact** Unused in-tree branches obscure what the orders bot actually needs and complicate adapter tests.
- **Correction** Establish whether the top-level module or factory has external callers. Simplify the active text interface, keeping compatibility only where a consumer requires it.
- **Regression risk** Low for inspected runtime paths. External callers remain unverified.
- **Dependencies** A07 adapter contract tests and A11 compatibility inventory.

### A16 · Low · Focused discovery still rereads the index and repeats guidance

- **Location and evidence** `tools.code_index.__main__.main` invokes `scan` before every subcommand. `tools.code_index.index.scan` reparses each eligible tracked Python file. Output budgets cap returned context while inputs are still read. `AGENTS.md`, the handoff and the prior repository map repeat invocation and baseline details. `eligible` excludes path parts such as `config`, which matters if the target introduces `config/`. [CLI](../tools/code_index/__main__.py#L130) · [Scan](../tools/code_index/index.py#L198) · [Path filter](../tools/code_index/index.py#L15) · [Agent guidance](../AGENTS.md#L36) · [Handoff](../.agents/context/handoff.md)
- **Impact** Repeating broad inventory outputs and snippets consumes model context. Repeated local parsing adds work. Tracked path exclusions can hide an expected module during a move. The 19-module scope offers no evidence that a persistent cache is warranted.
- **Correction** Keep instructions in AGENTS.md, session phase status in the handoff, and stable entry points and source pointers in the map. Prefer one bounded inventory per phase, then targeted searches and exact excerpts. Use tracked-file search for excluded configuration paths and review the index policy if those paths become part of the package.
- **Regression risk** Low. Keep current exclusions for secrets, generated material, and private data.
- **Dependencies** None for context routing. Coordinate visibility checks with A11 if the layout changes.

## Validation and limits

- The Python 3.13.5 symbol inventory, targeted outlines, and source searches completed. The five discovery tests passed.
- The host standalone unittest command stopped at import because the interpreter lacked HTTPX and FastAPI. In a cached Python 3.13 image with the six pinned dependencies and networking disabled, all 12 standalone tests passed against a staged copy of the current source. Both database-free `cloud.integration.Transport` tests passed against current source in the cached cloud image.
- The existing smoke script passed in both cached images with networking disabled. The standalone image matched all nine runtime source files. The cloud image matched 16 of 17 runtime files, with a difference at `piolet/webhook.py`. The cloud smoke also passed with current source staged inside the image. No fresh builds ran.
- PostgreSQL integration and Terraform remain unverified because the required executables were unavailable. No provider requests or deployment ran. The results in the [technical guide](technique.md#L54) describe historical runs.
- Unresolved product decisions and the proposed compatibility gates are recorded in the [business rules](business-rules.md) and [refactoring plan](refactoring-plan.md).
