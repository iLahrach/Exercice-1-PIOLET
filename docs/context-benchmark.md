# Context retrieval benchmark

Run `python scripts/benchmark_context.py` from the repository root. The harness stages a disposable snapshot of eligible tracked Python files and alternates the tool order across four independent retrieval tasks. Both paths use the same task identifiers, evidence checks and requested excerpt lengths. The index first runs a cold status refresh, then uses the warm cache. The scripted test investigation locates the assertion that would diagnose the reported failure. The isolated change updates a quotation error message in a disposable copy and checks the new error, reference prices and version increment.

Windows Python 3.13.5, branch `refactor/architecture-and-ai-context`, base revision `c21a0187be017ab4a3b24b29ffa538d366be9c57`, with this phase's code in the worktree. Times are single wall-clock observations, including subprocess startup.

| Task | Method | Files | Source lines | Source bytes | Tool bytes | Input token proxy | Retrieval ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Locate the replacement-version rule | Git grep | 1 | 4 | 216 | 357 | 1,064 | 86 |
| | Index | 1 | 4 | 216 | 496 | 1,248 | 600 |
| Investigate the confirmation assertion | Git grep | 1 | 6 | 362 | 567 | 1,116 | 86 |
| | Index | 1 | 6 | 362 | 678 | 1,294 | 586 |
| Identify the WhatsApp Graph API adapter | Git grep | 2 | 20 | 750 | 1,504 | 1,350 | 93 |
| | Index | 2 | 14 | 553 | 1,102 | 1,400 | 591 |
| Find and edit the quotation quantity guard | Git grep | 2 | 13 | 816 | 1,268 | 1,291 | 153 |
| | Index | 2 | 10 | 595 | 1,058 | 1,389 | 1,166 |

Both methods passed all four evidence checks and the isolated change assertions. The repository's separate offline regression run passed 49 tests. Cold refresh parsed 56 files in 976 ms and emitted 168 bytes, about 42 additional proxy tokens if the status is included in the prompt. The input proxy divides tool and instruction bytes by four. It charges 3,897 bytes of shared `AGENTS.md` to both paths and 600 bytes of on-demand skill text to the index path. It excludes the identical task prompt, system prompt, tool schemas and undisplayed process data.

For known identifiers, Git grep was faster and used less estimated input in all four trials. The index retrieved less source for the adapter and isolated change, and supplied ranked test and dependency leads through the same local CLI. Keep targeted text search as the first step when the query is known. Use the AST index on demand for range and relationship discovery.

This is a scripted retrieval comparison. Fresh model sessions, provider token usage, autonomous task completion and an intentionally failing test run were outside the measured protocol. The isolated change used the same scripted edit on both paths. There were no provider calls. These results establish neither model-level savings nor the performance of free-form task ranking.
