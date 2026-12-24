# PIOLET architecture review

## Assessment

**Approve the structural direction. Hold production release.** The refactor gives both deployments one order path with explicit persistence and provider boundaries. The offline evidence supports equivalence for the characterized order and delivery scenarios. Production release depends on a recovery procedure for blocked conversations and ambiguous deliveries, a data-handling policy, and an end-to-end release-pipeline run. The current evidence supports a synthetic demo using the previously built images.

Reviewed revision `aae51b43b22251c3396c420bb2a1d1105e15bc24` on `refactor/architecture-and-ai-context`. The working tree started clean. Git confirms the context retrieval phase at `8549bc7` and the quality-gate phase at HEAD. I compared the implementation and release paths against pre-refactoring `139424e` and the regression characterization at `36d976d`, using the [business rules](business-rules.md) as the comparison register. I traced both entry points from the [repository map](../.agents/context/repository-map.md) and checked index results against tracked paths and source searches.

## Architecture and equivalence

| Rules | Implementation and evidence |
| --- | --- |
| BR-V01, V08 | Standalone [wiring](../src/piolet/webhook.py#L15) and cloud [worker wiring](../src/cloud/pipeline.py#L58) both normalize text or voice into the same [turn processor](../src/piolet/application/turns.py#L45). Line/sender scope and line/message deduplication remain at the deployment boundary. Voice-to-text confirmation passed through both deployments with doubles. |
| BR-V02–V07 | [Deterministic commands](../src/piolet/domain/commands.py#L39), [quotation arithmetic and draft rules](../src/piolet/domain/quotations.py#L47), and [order transitions](../src/piolet/application/orders.py#L17) now have distinct homes. Prices, rounding, draft expiry, replacement timing, scoped history, cancellation and current-version confirmation agree with the reviewed pre-refactoring paths and fixtures. The shared interpreter validates narrow model proposals. Confirmation and cancellation bypass the provider. Direct dispatch replaces the single-tool graph. |
| BR-V09–V10 | [Signed HTTP receipt](../src/piolet/interfaces/whatsapp.py#L32) is shared. SQLite uses an immediate transaction and rechecks deduplication under the write lock. Cloud admits each change durably, publishes reference-only tasks, and takes a conversation session lock through delivery. [Event claim, order mutation and reply staging](../src/piolet/application/turns.py#L63) commit together before send. Both stores passed last-stock contention and shared storage checks. SQLite rollback/replay and cloud partial admission, stranded delivery and exhausted-head tests passed. |
| BR-V11 | The [SQLite migration](../src/piolet/infrastructure/sqlite.py#L49) still backfills sales before current quotes, and the legacy fixture passed. PostgreSQL bootstrap and role restrictions passed in a disposable cluster. The three cloud SQL files, Compose configuration and Terraform declarations are byte-for-byte unchanged against `139424e`. The new wheel includes the SQL used by cloud bootstrap. |

Tests now live under `tests/`, and setuptools discovers application packages under `src/`. The tested source graph has no static import cycles or forbidden inward-layer imports. The domain uses Pydantic for the intent value and the standard library for quote rules. HTTP, SQL and provider calls sit outside the domain. SQL adapters bind values and scope reads to the conversation. The tested cloud grants and mocked IAM plans show separation between receipt, publication and work. Live IAM, provider interoperability and production data behavior remain unverified.

## Findings

### F1 · High · Recovery can stall an entire conversation

**Location and evidence** [`Outbox.next_publication` and `Outbox.lock_head`](../src/cloud/outbox.py#L23) require the unfinished head, and publication stops after three cycles. [`PostgresTurns.test_exhausted_head_blocks_publication_and_processing_of_next_turn`](../tests/integration/postgres_regression.py#L127) reproduces the block. [`handle_message`](../src/piolet/service.py#L30) skips all previously recorded SQLite events, including stranded `sending` events. These are inherited BR-C03 behaviors. The cloud publisher logs a stalled count.

**Impact** Later cloud messages can remain queued indefinitely. A standalone sale can be committed while its reply remains unresolved.

**Correction** Agree on terminal and reconciliation states. Provide an audited operator procedure to inspect a head and resolve or quarantine it while preserving the sale and prohibiting automatic resend after ambiguous delivery.

### F2 · High for real customer data · Retention and provider-input controls are unspecified

**Location and evidence** [`Outbox.admit` and `Outbox.finish`](../src/cloud/outbox.py#L14) persist the incoming message and clear its body on completion. Unfinished bodies and event replies have no age-based cleanup in the reviewed runtime. [`SqlTurnEvents.stage_reply`](../src/piolet/infrastructure/turn_sql.py#L37) stores reply text, and [`propose`](../src/piolet/infrastructure/groq.py#L13) and [`transcribe`](../src/piolet/infrastructure/voice.py#L14) transmit current free text or voice. Files and source searches establish BR-C06 as open. Gitleaks and sanitized error tests passed.

**Impact** Customer content can remain in storage or be sent to a provider without an approved retention or minimization policy. Cleanup can also undermine deduplication if it removes event keys prematurely.

**Correction** Approve provider inputs, retention and deletion responsibilities before processing real customer data. Keep the replay horizon and order history requirements explicit, and test cleanup of unfinished work and retained event metadata.

### F3 · Medium · Whole-decimal plate counts fail after validation

**Location and evidence** [`revise_draft` and `calculate_quote`](../src/piolet/domain/quotations.py#L47) accept integral decimals, then convert the original string with `int(quantity)`. A synthetic probe produced three plates for `3 plaques standard`, `ValueError` for `3,0 plaques standard`, and normal rejection for `3,5 plaques standard`. The same conversion exists in `139424e:piolet/orders.py::quote`.

**Impact** A whole-decimal plate count can roll back the turn and cause an inline 503 or retried cloud work.

**Correction** Decide whether to accept whole-decimal plate counts. Use the same validated numeric representation through calculation, and add shared text and transcribed quantity cases.

### F4 · Medium · Inline overlap can use stale draft context

**Location and evidence** [`process_turn`](../src/piolet/application/turns.py#L58) reads the awaiting-format hint and performs inference before the SQLite write lock. [`Outbox.lock_head`](../src/cloud/outbox.py#L41) holds a cloud conversation session lock before inference. SQLite overlap fixtures cover duplicate and competing confirmations. A same-sender draft/inference interleaving remains untested.

**Impact** The shared rules receive turns in different orders under concurrency. Local inference can interpret a message against a hint superseded before the transaction. The risk follows from lock placement and is inherited under BR-C02.

**Correction** Specify local ordering and context freshness. Characterize an overlapping draft and follow-up with a controlled schedule before changing concurrency.

### F5 · Medium · Sale persistence assumes a matching history row

**Location and evidence** [`confirm`](../src/piolet/application/orders.py#L65) reserves stock, updates the quote and returns a success reply after [`SqlOrders.record_sale`](../src/piolet/infrastructure/order_sql.py#L81). The adapter uses `INSERT … SELECT` without asserting that a row was inserted. Normal quote writes create history atomically. The SQLite rollback fixture injects a failing sale write and does not exercise a missing history row.

**Impact** A synthetic SQLite turn with its history row removed before confirmation reduced stock from 40 to 37, marked the quote sold, sent a success reply and left zero sales. The legacy implementation has the same assumption. Normal quote writes and rollback tests passed with consistent data.

**Correction** Require one inserted sale row and roll back on invariant failure. Characterize the missing-history case in the shared storage contract.

### F6 · Medium · Role configuration failures surface at request time

**Location and evidence** [`signed`](../src/piolet/interfaces/whatsapp.py#L32) resolves the signing secret ahead of its sanitized exception handler. [`signing_secret`](../src/piolet/config.py#L39) raises for a missing value. [Cloud settings](../src/cloud/config.py#L16) resolve required values on first use. Voice falls back to an OpenAI key that the sample configuration and default cloud worker bindings omit. Contract tests cover normal settings, precedence and a malformed cloud line.

**Impact** A process can start with an incomplete configuration and fail its first applicable request or voice turn. This carries forward BR-C04 and baseline behavior.

**Correction** Define required settings and provider choices per role. Validate required settings at startup or readiness with secret-free errors, and cover absent configuration in both modes.

### F7 · Medium · Release gates have gaps in execution evidence and coverage

**Location and evidence** The [`application` job](../.github/workflows/ci.yml#L20) gates coverage before PostgreSQL tests, so its report measures only 25.27% of `cloud.pipeline` and 33.33% of `infrastructure.meta`. The [cached-image smoke](../scripts/smoke.py#L1) and rebuilt wheel both passed. The [artifact export](../.github/workflows/ci.yml#L109) and [cloud release consumer](../.github/workflows/release.yml) were checked statically. The full workflow lint reports inherited SC2155 in [`Verify anonymous pull`](../.github/workflows/check-package.yml#L17).

**Impact** A passing aggregate coverage threshold gives limited evidence for the real worker and outbound send. Cached images and mocked Terraform leave the exact release artifact and hosted handoff unverified.

**Correction** Capture the PostgreSQL subprocess coverage or publish a separate cloud metric. Exercise worker and outbound provider paths with doubles. Fix the shell lint warning, then run hosted CI and verify both image artifacts through their release-consumer load steps.

### F8 · Medium · Index exclusions and test links hide relevant implementation

**Location and evidence** [`eligible`](../tools/code_index/index.py#L58) excludes the stem `config`. Both live configuration modules are tracked, but both `outline` queries returned no match and status reported zero unavailable paths. [`probable_tests`](../tools/code_index/query.py#L64) returned zero for `piolet.application.turns.process_turn`; source tracing found the standalone and cloud scenarios exercising it through their entry points. Exclusion, invalidation and bounded excerpt tests passed.

**Impact** An agent can miss role configuration and infer a coverage gap from an empty direct-symbol result. The index status does not distinguish deliberate exclusions from files outside its Python inventory.

**Correction** Make exclusions visible and narrowly allowlist the public configuration modules, or link them explicitly as intentional exclusions. Add a bounded caller-to-test lead or make the direct-only limitation visible in empty results. Keep sensitive-path exclusion and source search as safeguards.

### F9 · Low · Two composition paths and legacy signatures increase change cost

**Location and evidence** [`build`](../src/piolet/webhook.py#L15) switches orchestration wiring when a gateway double is supplied, and [`test_voice_then_text`](../tests/e2e/test_webhook.py#L71) takes that branch. [`Messaging.send`](../src/piolet/application/turns.py#L22) exposes a PDF argument even though every order send supplies `None`. [`Gateway.send`](../src/piolet/infrastructure/meta.py#L51) retains document upload.

**Impact** The injected test exercises a different provider-composition path from production. Compatibility code expands the surface agents need to inspect.

**Correction** Inject outbound effects through one composition path. Inventory external callers of the compatibility shims before narrowing the order-facing send contract. Keep the existing small storage and transaction ports.

### F10 · Low · Command precedence and historical documentation need upkeep

**Location and evidence** Ruff reports complexity 13 for [`parse`](../src/piolet/domain/commands.py#L39). The deterministic precedence matches the former `piolet.intent.interpret` and is safety-relevant to order authorization. [`docs/testing.md`](testing.md#protected-scenarios) still describes PostgreSQL integration as awaiting execution in its historical account, and BR-V02 in the [rule register](business-rules.md) points to the draft resolver for arithmetic.

**Impact** Parser changes can reorder authorization and fallback rules. Stale line links and undated-looking status labels can send the next reviewer to the wrong evidence.

**Correction** Add a table of precedence fixtures before extracting cohesive parser stages. Refresh the rule links and label historical test status by revision or date at the next documentation update.

## Context efficiency measured in this review

The existing [benchmark](context-benchmark.md) was rerun on Windows against HEAD in an isolated Git directory. All four evidence checks passed for each method, and both scripted edit checks passed. Cold status parsed 57 files in 2,005 ms. Warm checkout status reused 57 modules. Each query still enumerates and hashes eligible files.

| Task | Source bytes, Git grep → index | Output bytes, Git grep → index | Retrieval ms, Git grep → index |
| --- | ---: | ---: | ---: |
| Replacement rule | 216 → 216 | 357 → 496 | 145 → 759 |
| Confirmation assertion | 362 → 362 | 567 → 678 | 105 → 761 |
| External adapter | 750 → 553 | 1,504 → 1,102 | 102 → 760 |
| Isolated change | 816 → 595 | 1,268 → 1,058 | 190 → 1,507 |

The index reduced source for two tasks and supplied bounded ranges and dependency leads. The benchmark's byte-based input proxy, including skill text, was higher for the index in every case. These scripted comparisons between retrieval methods on the current tree establish no model-token, task-completion or pre-refactoring performance gain. The repository map and targeted skill remain practical starting points for unfamiliar code.

## Validation and baseline

| Check | Observed result |
| --- | --- |
| Regression baseline `36d976d` | 31 database-free application tests passed in cached Linux runtime and five index tests passed on Windows. The PostgreSQL harness ran ten tests including two transport tests. Nine passed and one errored because a SQL literal contained an unescaped percent with psycopg parameter binding. The current [fixture](../tests/integration/postgres_regression.py#L89) binds the pattern and passes. |
| Current Python 3.13 | Windows 3.13.5 and offline Linux 3.13.18 each passed 51 tests with 81.61% combined line/branch coverage against the 81% gate. Windows used the existing quality environment, with inherited Git configuration disabled for subprocesses. The Windows quality run passed pip check, Ruff format and lint, and mypy for 36 production files. Linux pip check also passed. |
| Current PostgreSQL | The offline PostgreSQL 16 harness passed all nine tests against current source, including the bootstrap command, scoped roles, transaction and retry behavior. |
| Terraform and workflows | Terraform 1.13.5 passed format, lockfile-readonly init with the cached Google provider, validate and all five mocked plans. CI and its two release consumers passed actionlint. Lint across all workflows found the SC2155 warning in F7. |
| Images and secrets | Both cached images passed smoke with networking disabled. The wheel rebuilt from reviewed source with a cached build dependency and passed the same smokes in both runtimes. The pinned Gitleaks image scanned 18 commits and found no leaks. |
| Remaining checks | Fresh Dockerfile builds require uncached base/frontend images or a supplied offline cache. Live dependency advisory queries require network access. The previous phase records passing image builds and advisory audits. GitHub-hosted CI, release artifact handoff and live deployment remain unverified. |

The Git comparison and regression evidence support the characterized contracts. BR-C01 through BR-C07 remain open. In particular, premature quote replacement, historical price reconstruction from current catalog prices and partial cloud admission are preserved policy decisions. No production fixture or external service was used to establish equivalence.

## Scores

| Area | Score | Basis |
| --- | ---: | --- |
| Architecture | 8/10 | One shared turn path, inward static imports and deployment-specific orchestration. Provider composition and legacy signatures still cross avoidable boundaries. |
| Maintainability | 7/10 | Cohesive modules, readable adapters and direct dispatch. Parser precedence, request-time configuration and compatibility branches raise change cost. |
| Testability | 8/10 | Synthetic HTTP, rules, transaction, role and packaging checks pass. Production adapter wiring and overlapping draft behavior have gaps. |
| Security | 7/10 | Signed-body verification, restricted SQL roles, mocked IAM, credential-safe error tests and a clean redacted history scan. Retention and provider policy are unresolved. |
| Reliability | 6/10 | Sale atomicity and deduplication are well characterized. Blocked heads, ambiguous deliveries, numeric input and recovery invariants remain material. |
| Deployment readiness | 6/10 | Working packaged smokes, PostgreSQL bootstrap and mocked plans. Exact rebuilds, live advisory checks and hosted artifact provenance lack fresh evidence in this review. |
| AI context efficiency | 6/10 | Working cache and bounded, useful retrieval. The index hid configuration and indirect tests, and measured input grew for all benchmark tasks. |
| Documentation | 7/10 | Concise agent instructions, useful map and business-rule register. Historical status and several implementation links need upkeep. |

## Release prerequisites

Prioritize operator recovery and data handling before real customer traffic. Resolve the BR-C policy decisions with the owner, then add focused regression fixtures for any approved behavior changes. Run the hosted quality gates from the final release revision and verify artifact export, local load, smoke and installed-dependency audit for both images. Keep the shared turn architecture and use the findings as the scope for the next corrective phase.
