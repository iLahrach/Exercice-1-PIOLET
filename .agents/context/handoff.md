# Engineering instructions handoff

- **Phase complete** Repository guidance and context handoff documented on `refactor/architecture-and-ai-context`.
- **Pre-refactoring baseline** `139424ebeb84a5f70ad9a6d6b6ec7c56ece9f0f3` from `main`.
- **Decisions** Prefer pragmatic module boundaries within the standalone `piolet/` and GCP `cloud/` deployments. Preserve Python 3.13 and public contracts. Tests outside production packages are the target layout. Current `unittest` discovery remains under `piolet/` until a coordinated migration. Use the technical guide and CI for detailed procedures. No prior agent instructions were found.
- **Changed files** `AGENTS.md` and `.agents/context/handoff.md`.
- **Validation** Inspected the repository layout, README, dependency manifests, CI, and existing validation guide. Checked scope, document paths and size, and Markdown whitespace. Application suites were not run for this documentation-only phase.
- **Before refactoring** Recheck Git state, preserve the pre-refactoring stash, and identify the first bounded change and its affected contracts. Establish an offline baseline with `python -m unittest discover -s piolet -t . -v` in the documented Python 3.13 environment. Use the applicable checks in `docs/technique.md` for cloud, infrastructure, or container changes.
