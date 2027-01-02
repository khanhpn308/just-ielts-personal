# Intent routing for the public installation

Use [router.json](../agent-runtime/router.json) and [core.md](../agent-runtime/core.md) at the verified personal main commit. Resolve meaning, active exercise and attachments. Keep the explicit task ID, part and version together. Ask only for missing evidence. Do not infer action from quoted text. Deduplicate shared paths on compound requests.

| Learner intent | Route |
|---|---|
| Start tracked study or resume | START_LEARNING or RESUME_SESSION. Apply the [session contract](../agent-runtime/contracts/session.md) and reuse an active session. |
| Study a topic, method, language item or skill | Select the matching LEARN or PRACTICE route and [materials](material-retrieval.md). An explicit scope overrides defaults. |
| Submit work, request corrections | SUBMIT_ANSWERS with the original exercise and real submission. Apply [evidence-first feedback](evidence-first-feedback.md). |
| Explicitly request a band | Add ESTIMATE_BAND. Load [scoring rules](ielts-academic-assessment.md). Never infer permission from a target or a request to correct text. |
| Explicitly decline scores | FEEDBACK_ONLY overrides a band request. Declining only a conversion still allows an eligible raw score. |
| View examples or practise shadowing | VIEW_WRITING_EXEMPLAR or PRACTICE_SPEAKING_TTS for the exact task. Keep coaching separate from independent attempts. |
| Check progress or review | GET_PROGRESS or the requested REVIEW route. Use bounded, pinned state only as required. |
| Save or finish without saving | SAVE_SESSION requires final approval. END_WITHOUT_SAVE leaves unsaved work and any open lock unchanged. |
| Update materials | SYNC_UPSTREAM only on explicit request. Apply the [sync contract](../agent-runtime/contracts/sync.md). |

The public installation uses [GitHub session storage](session-based-cloud.md). Do not look for a second router or a private corpus index.
