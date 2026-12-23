# Regression safety net

This phase started from a clean worktree at `a70d73e15563bcfe5747ff337d6f9db0f682e3af` on `refactor/architecture-and-ai-context`. The pre-refactoring stash was preserved. Tests use Python's existing `unittest` framework. SQLite uses a temporary directory per test. The PostgreSQL harness creates a disposable loopback cluster and exercises restricted roles. Provider calls use doubles and synthetic fixtures.

## Commands

Run from the repository root with Python 3.13 and both sets of pinned requirements available. The [technical guide](technique.md) has the infrastructure and image commands.

```sh
python -m unittest discover -s piolet -t . -v
python -m unittest discover -s tests -v
python -m unittest cloud.integration.Transport -v
python scripts/check_postgres.py "$(pg_config --bindir)"
```

The PostgreSQL harness also runs the transport class, so omit the standalone transport command if running the harness. On Windows pass the PostgreSQL `bin` directory directly. CI runs both discovery commands and the harness. To run only the new database-free cases, use `python -m unittest discover -s tests -p 'test_regression_*.py' -v`.

## Executed baseline and regression results

| Suite | Before changes | After changes |
| --- | --- | --- |
| Standalone conversation and HTTP, staged in cached local image | 12 passed | 12 passed in combined run |
| Cloud transport, staged in cached cloud image | 2 passed | 2 passed in combined run |
| Symbol-index unit tests, Windows Python 3.13.5 | 5 passed | 5 passed |
| New SQLite integration and HTTP, provider, and CLI contracts | — | 17 passed in combined run |
| PostgreSQL-backed integration | 4 blocked | 8 blocked, including 4 new cases that skipped when separately invoked without the harness |
| Staged source smokes, cached local and cloud images | 2 passed | Both apply to this phase because application source is identical |

The combined run used the cached Python 3.13 cloud image with networking disabled and staged worktree source. It recorded 31 passes, zero failures and zero skips. Including the five host index tests gives 36 application and tooling test passes. Smoke checks are counted separately. The cached cloud environment passed `pip check`.

## Protected scenarios

| Test level | Assertions added |
| --- | --- |
| SQLite integration | A 7 m² quote rounds up and keeps stock available. Invalid quantities and ambiguous input preserve the active quote. An unavailable replacement supersedes the old quote and cancellation revokes the next quote. An injected sale-write error rolls back the event, quote, history and stock together, and a replay can then commit. An ambiguous send or interruption preserves the sale and replay suppresses delivery. Barrier-controlled overlap covers duplicate IDs, two confirmations of one quote, and distinct chats competing for the final plate. |
| HTTP and entry-point contracts | Both public webhooks check the challenge and raw signed bytes. Success, bad signatures, malformed signed JSON, and dependency failures have explicit status and body assertions. Cloud ASGI apps expose their assigned role routes. Publisher and worker failures produce sanitized responses, and the work route distinguishes malformed UUIDs from invalid body shapes. `python -m piolet` selects the existing loopback ASGI target. |
| Provider adapter contracts | Synthetic audio selects the configured Groq or OpenAI provider, sends the French transcription request and trims the returned text. HTTP is mocked. A rejected media host receives no media request. |
| PostgreSQL integration, awaiting execution | Earlier webhook changes survive a later change's rollback and replay deduplicates the admitted event. A stranded `sending` row becomes `uncertain`, its payload is cleared and the worker avoids a second send. An exhausted head blocks the next turn. Two chats racing for the final plate produce one sale. The harness invokes the supported database bootstrap CLI against its ephemeral cluster before running the suites. |
| Existing end-to-end checks | The voice-to-text order and duplicate confirmation still run through the real standalone ASGI app and temporary SQLite with a fake gateway. The existing cloud order test exercises admission, publication and worker handling with fake providers and requires the PostgreSQL harness. The smoke script checks the standalone ASGI target and the three cloud role targets. |

Cloud Run IAM is a deployment boundary. Application-level route isolation is tested here. SQL grants use the existing restricted-role integration tests, and Terraform's mocked tests remain the deployment-policy gate.

## Line coverage

Python 3.13's standard-library `trace` measured the combined 31-test run, excluding tests and tooling from the denominator. The table uses executable lines reported by `trace`. PostgreSQL integration, branch coverage and image smokes are outside this measurement.

| Area | Lines hit / executable lines | Coverage |
| --- | ---: | ---: |
| Standalone `piolet/` runtime | 409 / 431 | 94.9% |
| Shared `whatsapp.py` | 72 / 108 | 66.7% |
| Cloud `cloud/` runtime | 112 / 255 | 43.9% |

## Known behavior gaps and validation blockers

- The audit's ordering and recovery findings remain open. Standalone can interpret overlapping turns using stale context and keep a stranded `sending` row. An exhausted cloud head can block later turns. Partial cloud admission and signed-payload errors retain their current behavior. See [the architecture audit](architecture-audit.md) and [open business decisions](business-rules.md#unresolved-contradictions-and-policy-decisions).
- The Windows Python interpreter has missing runtime dependencies. Its baseline standalone command returned two import errors before test execution. The dependency-complete cached container passed the same suite offline.
- Local PostgreSQL server executables and Terraform were unavailable. PostgreSQL-backed cases, bootstrap CLI execution, and mocked Terraform plans remain unverified. Fresh image builds remain pending until their dependencies can be resolved within the validation environment. Cached smokes check staged source and existing runtime packaging.
