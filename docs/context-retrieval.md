# Local Python context retrieval

Run from the root of a Git worktree with Python 3.13 and Git. Use `rg` or `git grep` for a known literal, or the index to discover Python declarations, imports and candidate tests.

| Command after `python -m tools.code_index` | Result |
| --- | --- |
| `build --limit 5` | Refresh the index and summarize declarations, structure, imports and test relationships. |
| `status` | Refresh and show parsed, reused and unavailable file counts. |
| `search Gateway` | Case-insensitive search over metadata. |
| `symbol piolet.application.turns.process_turn` | Exact qualified name, falling back to a dotted suffix. Add `--source --max-lines 20` for a verified excerpt. |
| `outline src/piolet/application/turns.py` | Declarations and categorized imports for a tracked path. |
| `dependencies piolet.application.turns --depth 2` | Direct imports and local import expansion by distance. |
| `references piolet.application.turns.process_turn` | Explicit import sites first, followed by same-identifier use sites. |
| `tests piolet.application.turns.process_turn` | Probable tests ordered by import and identifier evidence. |
| `context "process a WhatsApp turn and deliver the reply" --limit 5` | Identifier and keyword ranking, with dependencies and tests for the first three declarations within the result limit. |

`--limit` caps rows per section, `--max-chars` caps stdout, and `--json` emits a structured row envelope. Omission markers and the JSON `truncated` field signal lost output. For an important lead, narrow the query to a qualified name or raise its budget. For source beyond the excerpt cap, use a targeted line-range read. Commands return 1 when no indexed target matches and 2 on usage or Git enumeration failure. A resolved target with zero leads produces an empty section.

## Freshness, privacy and reuse

Git stage-0 regular paths define the worktree boundary. The scanner excludes ignored paths, dot paths, known private/configuration, patient-data, fixture, environment and artifact path names, symlinks and junctions. Only decodable Python accepted by the AST enters the inventory. Use Git ignore rules for additional repository-specific exclusions, including paths already tracked. A filename policy cannot detect sensitive content embedded in an eligible file. Keep secrets and production records outside eligible paths.

Each invocation hashes current file bytes and reuses matching AST metadata from the ignored `.code-index.json`. Entries for deleted, renamed or newly excluded paths disappear on refresh. The cache stores signatures, short docstrings, identifiers, imports and ranges. Treat it as local derived data. It contains no source bodies. Source excerpts are read on demand, checked against the indexed digest and deduplicated at the line level. A concurrent source change can make an excerpt unavailable until the next query. The cache is disposable. Querying still works in a read-only worktree, using a fresh parse wherever cache data is unavailable.

The tools use the standard library and Git. Copy `tools/code_index/` and its package entry point into another Git repository and add the cache names from [the ignore rules](../.gitignore). Conventional `src/` and repository-root layouts are supported. The benchmark and workflow examples are PIOLET-specific. The index makes no network calls and starts no background service.

Static import evidence describes matching Python import syntax. Identifier matches do not resolve bindings, and test relationships are hypotheses about coverage. Re-exports, monkey patching, dynamic dispatch, plugins and nonstandard import roots can hide or confuse relationships. Use source search and tests when static metadata is insufficient.

## Agent discovery

Codex discovers repo skills in `.agents/skills/` and reads repository instructions from `AGENTS.md`. Local prompt inspection confirmed discovery with Codex CLI 0.179.0-alpha.5.1. [Codex skill discovery](https://learn.chatgpt.com/docs/build-skills)

GitHub Copilot documents `.agents/skills/` as a supported project skill directory and `AGENTS.md` as an agent instruction file. Repository-wide custom instructions are a separate Copilot feature with client-specific support. The checkout uses the shared agent files, and no Copilot-specific rules are needed for this workflow. The installed Windows Copilot shim reported that its CLI was missing, so runtime discovery there remains unverified. [Copilot skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) · [Copilot repository instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions)

See the [benchmark](context-benchmark.md) for the measured trade-offs.
