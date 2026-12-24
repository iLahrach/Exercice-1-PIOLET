---
name: architecture-review
description: Review PIOLET layer boundaries, dependency direction and shared deployment contracts before proposing structural changes.
---

Trace both composition roots from the [repository map](../../context/repository-map.md) to shared application ports. Check ownership at the domain, transaction and transport boundaries. Follow state changes and delivery across success, retry and partial failure paths. Cite the owning symbol and a contract or regression test for each finding. Consult the [refactoring plan](../../../docs/refactoring-plan.md) for accepted decisions.
