# Investigation Copilot V2 implementation status

This delivery extends the existing portal. It covers adaptive planning, tool-backed checklists, verification history, read-only hypothesis assessments, exact related-alert links, recorded snapshots, and independent cutoff-bound replay. The table tracks the requested V2 scope. Existing portal capabilities are listed separately where the V2 work remains incomplete.

## Feature status

| Feature | Backend | Database | API | Frontend | Integration | Test | Known limitations |
|---|---|---|---|---|---|---|---|
| 1. Adaptive planner | IMPLEMENTED | IMPLEMENTED | IN_PROGRESS | INTEGRATED | INTEGRATED | TESTED | Automatic plan generation and replanning use the existing run lifecycle. Explicit plan editing and analyst-directed branch replanning are outstanding. |
| 2. Hypothesis testing | IN_PROGRESS | IN_PROGRESS | IN_PROGRESS | INTEGRATED | INTEGRATED | TESTED | Existing evidence assessments are readable by execution and link to saved evidence. Analyst-authored hypotheses, independent reevaluation, and relational status history remain open. |
| 3. Counter-evidence | IN_PROGRESS | IMPLEMENTED | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | Typed rechecks persist their outcome, sources, contradictions and missing references. Broader claim types, rejected-candidate registry, and a source record viewer remain open. |
| 4. Knowledge graph | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | The existing financial transaction graph remains available. Cross-type navigation and evidence graph expansion remain open. |
| 5. Temporal replay | IN_PROGRESS | IN_PROGRESS | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | Replay creates an independent case. Recorded snapshots reconstruct portal history by record time. Source-version gaps, snapshot comparison, and the full banking timeline remain open. |
| 6. Cross-case intelligence | IN_PROGRESS | IMPLEMENTED | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | Exact alert-linked customer, account, and triggering-transaction matches only. The response is capped at 50. Documents, counterparties, duplicate-alert classification, and graph exploration remain open. |
| 7. Completeness | IN_PROGRESS | IMPLEMENTED | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | Rule-based automated checklist plus separate review status. Manual checks cover a subset. Checklist administration and comprehensive contradiction and hypothesis checks remain open. |
| 8. Advanced regulatory RAG | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | Existing ingestion, historical retrieval and citation-checked chat remain available. The integration suite uses lexical retrieval and a controlled provider fixture. Live-provider and dense retrieval validation, and requirement gap mapping, remain open. |
| 9. Copilot chat | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | The existing scoped assistant returns evidence and missing information. Conversation persistence, streaming, richer context and tool suggestions remain open. |
| 10. Verified reports | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | Existing verified draft assembly, analyst revisions, human review, and PDF export were exercised by the portal suite. V2 regeneration, verification controls, and version comparison remain open. |
| 11. Human review | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | The existing authenticated checkpointed review remains available. Expanded dispositions, evidence corrections, and reviewed feedback retrieval remain open. |
| 12. Evaluation Lab | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | NOT_STARTED | No V2 comparative run was executed and no comparative scores are available. |
| 13. Workspace UI | IN_PROGRESS | IMPLEMENTED | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | New workspace tabs reuse typed API calls and portal components. The complete navigation, summary, graph interactions, and responsive verification matrix remain open. |
| 14. Audit trail | IN_PROGRESS | IMPLEMENTED | INTEGRATED | INTEGRATED | INTEGRATED | TESTED | Existing append-only event history now includes plan changes, verification references, and replay links. Additional filter/export and complete event coverage remain open. |

## Architecture and workflow

- React workspace tabs call the authenticated FastAPI portal API. The Plan tab refreshes from the existing SSE event stream and reloads persisted state on navigation.
- The supervisor loads the authorized alert and selects baseline branches by monitoring rule. The configured model can add branches. The existing LangGraph engine runs independent branches in parallel, evaluates candidates using the sealed toolkit, and records plan decisions in the append-only portal event registry.
- Evidence gaps can add a specialist that has yet to run. Research rounds, tool calls, model calls, and execution time remain governed by the existing execution budget and checkpoint journal.
- Completeness counts persisted successful tool outcomes using check-specific rules. Missing documentation, absent regulatory passages, and contradicted claims do not fulfill their corresponding checks. The human-review state comes from the case review workflow.
- Existing report assembly and human review remain the final workflow stages. A replay uses a distinct case ID, separate checkpoint thread, and separately generated draft.

## Migration

`0013_investigation_indexes` adds indexes for event kind and record time and an append-only evidence verification table with a foreign key to the existing case evidence. Verification rows contain the actor, cutoff, tool result, and check time. Generic audit events reference the verification ID. The migration preserves existing case evidence, events, and reports. Downgrade refuses to drop a populated verification table. Import, monitoring, toolkit demo, and regulatory commands accept the new revision. Import receipts serialize the original import timestamp in UTC on both initial import and retry.

## API additions

Paths below are relative to `/api/portal`. All require a portal session and case ownership or administrator access. Writes also check request origin.

| Method and path | Behavior |
|---|---|
| GET `/investigations/{id}/plan` | Rule-specific tool checklist, progress, branch history, cutoff, and stop reason. |
| GET `/investigations/{id}/completeness`, `/checks`, `/missing-information` | Aliases for the same checklist and completeness projection. |
| POST `/investigations/{id}/run` | Alias of the existing bounded run and recovery action. |
| POST `/investigations/{id}/checks/{check_id}/execute` | Runs a supported scoped check and records the outcome for an eligible case. |
| GET `/investigations/{id}/hypotheses` | Recent model or fallback assessments with references to independently verified facts. |
| POST `/investigations/{id}/evidence/{fact_id}/verify` | Reruns typed verification against the case cutoff and persists the result. |
| GET `/investigations/{id}/evidence/{fact_id}/verification-history` | Up to 50 recent rechecks. |
| GET `/investigations/{id}/related-cases` | Up to 50 accessible cases matched by exact alert entity identifiers and ranked by match count. |
| GET `/investigations/{id}/snapshot?cutoff={timestamp}` | Recorded case events, evidence, and report version metadata through an aware timestamp. |
| POST `/investigations/{id}/replay` | Takes an aware `cutoff`, rejects future timestamps and cutoffs before the alert, and queues a separate case. |

## Frontend and demonstration

1. Start the migrated application using the README. Sign in with a configured synthetic demo account.
2. Open an R01 and an R09 alert and start investigations. Compare their required checks in **Investigation Plan**. Reload to see the stored plan history.
3. Open **Hypotheses** and select an available evidence reference. In **Evidence**, use **Verify again** and expand **Verification history**.
4. In **Timeline**, choose a recorded cutoff or start a replay. A recorded snapshot uses portal record time, while replay uses the toolkit's historical banking cutoff. Day-granularity source types retain the toolkit's conservative date policy.
5. Open **Related Cases** in the replay to see accessible cases sharing alert entities. Review the replay draft separately from the original in **Reports**.

## Verification results

- Applied Alembic head to an isolated PostgreSQL 18 database restored from the existing synthetic validation dump.
- The final backend suite ran against the migrated copy with portal, checkpoint, importer, monitoring, toolkit, and regulatory PostgreSQL integration enabled. **84 passed.**
- The portal integration covered authenticated launch, persisted plans and hypothesis assessments, source rechecks, evidence verification history, cutoff snapshots, separate replay, related cases, SSE, report editing and PDF export, and review authorization. Regulatory chat used lexical retrieval and a controlled provider fixture.
- Frontend lint, API client tests, TypeScript compilation, and the production build passed.
- A headless Chromium smoke test exercised alert selection and launch, plan viewing, hypothesis browsing, verification and verification history, snapshot selection, replay, and the related-case display. The browser run used the synthetic database with external model calls disabled.
- The future-document replay scenario and the full A–G scenario matrix remain incomplete. The browser run and backend suites did not produce comparative evaluation metrics.

## Modified paths

- Agents and workflow: `backend/app/agents/planning.py`, `specialists.py`, `trace.py`, `backend/app/orchestration/workflow.py`
- Portal: `backend/app/portal/api.py`, `cases.py`
- Legacy command compatibility: `backend/app/data_pipeline/database/commands.py`, `importer.py`, `backend/app/monitoring/commands.py`, `backend/app/rag/commands.py`, `backend/app/tools/demo.py`
- Migration: `backend/migrations/versions/0013_investigation_indexes.py`
- Frontend: `frontend/src/portal/investigation-plan.tsx`, `investigation-intelligence.tsx`, `workspace.tsx`
- Tests: `backend/tests/agents/test_planning.py`, `backend/tests/portal/test_portal.py`
- Documentation: `README.md`, `IMPLEMENTATION_STATUS.md`
