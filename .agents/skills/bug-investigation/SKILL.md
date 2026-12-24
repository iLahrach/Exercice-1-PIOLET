---
name: bug-investigation
description: Trace a failing PIOLET test or runtime symptom to the first boundary where behavior differs from the contract.
---

Reproduce with the smallest offline test. Follow the assertion through the calling entry point and the first incorrect state transition. Check whether turn failures occur before persistence, during the transaction or during delivery after commit. Compare both deployments for shared logic. Record the trigger and regression signal before fixing it.
