---
name: test-development
description: Add deterministic PIOLET regression tests for domain behavior, adapter contracts or complete turn processing.
---

Find the narrowest existing suite that exercises the failing contract. Reuse synthetic builders and shared turn storage assertions for SQLite and PostgreSQL. Check observable results and persisted effects on retries. Use the [technical guide](../../../docs/technique.md#recette-reproductible-sans-déploiement) for offline discovery and the disposable PostgreSQL harness.
