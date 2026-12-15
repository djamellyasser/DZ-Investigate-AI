# Financial graphs and investigation workflow

Phase 7 uses completed movements from the scoped PostgreSQL toolkit. It preserves each retained movement as a directed NetworkX edge with a transaction ID, timestamp and integer centimes. Pair-level results include replayable source sets. Flow metrics cover retained relationships, and Cytoscape exports a bounded transaction sample. Traversal expands through authorized accounts. Boundary counterparties are visible as references, and untracked movements do not connect account components. Connectivity alone is never fraud evidence.

Phases 8 and 9 use the existing registry and Groq adapter. The supervisor plans specialist work. The customer, transaction and compliance specialists submit typed evidence candidates. The evidence agent replays claims through the toolkit and considers alternative hypotheses. The report writer orders verified facts and records unresolved questions. Regulatory citation verification covers source provenance and historical eligibility. Institution-specific applicability remains a human review question.

LangGraph runs eligible specialists in parallel, verifies evidence, performs up to two additional research rounds and checkpoints the draft at a human-review interrupt. The server provides a newly sealed toolkit context when recovering a thread. The persisted binding covers the alert, identity, historical cutoff, scopes, capabilities and execution limits. The workflow checks the authenticated reviewer against the application's authorization callback before resuming. Review records a disposition on the draft. [LangGraph interrupt and resume documentation](https://docs.langchain.com/oss/python/langgraph/interrupts)

## Reproduce

Use the Phase 3–6 database with the operational alerts and historical regulatory corpus. Set `INVESTIGATION_CHECKPOINT_DSN` to a separate PostgreSQL database accessible only to the workflow service. Initialize the checkpoint tables with a role that can create them. `configs/investigation_agents.json` defaults to 14 model calls, 45 tool calls, 450 completion tokens per call, an 18-second provider timeout and a 120-second deadline for starting work. In-flight calls are bounded by provider or database timeouts. The checkpoint store keeps call counters and tool results across recovery. Protect the checkpoint data as investigation records. [LangGraph persistence documentation](https://docs.langchain.com/oss/python/langgraph/persistence)

```bash
python -m pip install -r backend/requirements-investigation.txt
python scripts/run_phase7.py
python scripts/run_phase8.py
python scripts/run_phase9.py --setup-checkpoints
python scripts/run_phase9.py --alert R01 --thread THREAD_ID --show-draft
PYTHONPATH=backend python -m pytest -q backend/tests
```

Add `--real` to Phase 8 or 9 to run the synthetic demonstrations with Groq. Set `LLM_MODEL=openai/gpt-oss-120b` to opt into the larger model. To submit a human review in the local demo, set `INVESTIGATION_DEMO_REVIEWER` to the authorized OS account and run from that account with `--alert R01 --thread THREAD_ID --review reviewed --notes "Human review notes"`. The other review disposition is `changes_requested`.

Set `RUN_POSTGRES_INTEGRATION=1` and `RUN_PHASE3_POSTGRES=1` through `RUN_PHASE6_POSTGRES=1` to enable the database regression suites. Use UTC database sessions and set `INVESTIGATION_TEST_CHECKPOINT_DSN` to a disposable checkpoint database. Automated tests mock Groq.

## Observed results

Validation ran on a disposable PostgreSQL 18.7 cluster with pgvector 0.8.1. The existing synthetic release imported 100,000 transaction attempts with zero centimes of ledger difference. Deterministic monitoring recreated the existing batch of 100 alerts and the same three demonstration IDs. The graph and workflow scripts checked the operational identity before and after each batch.

| Alert | Graph nodes | Directed relationships | Completed movements | Verified facts with mock Groq | Citations with mock Groq |
| --- | ---: | ---: | ---: | ---: | ---: |
| R01 | 24 | 24 | 25 | 11 | 2 |
| R09 | 7 | 6 | 6 | 12 | 2 |
| R10 | 15 | 14 | 15 | 11 | 2 |

All three Phase 9 drafts paused for review with both mock and real Groq. **68 tests passed** with all PostgreSQL suites enabled. The tests exercised parallel branches, the two-round cap, contradictory claims, invalid model output, deadlines, scoped access, historical filtering, worker failure recovery, durable caching and authorized review after reconstruction.

| Real GPT-OSS 20B demo | R01 prompt / completion | R09 prompt / completion | R10 prompt / completion | Reported total |
| --- | ---: | ---: | ---: | ---: |
| Phase 8 batch plus R10 retry | 1,768 / 683 | 2,664 / 1,115 | 2,772 / 908 | 9,910 |
| Phase 9 initial run | 3,260 / 1,492 | 1,300 / 646 | — | 6,698 |
| Phase 9 final run | 4,960 / 1,958 | — | — | 6,918 |

A dash indicates Groq rate limiting with no token usage reported. The Phase 9 R01 run completed one additional research round and recorded 16 cache hits. Its draft contained 13 verified facts and three citations. R09 and R10 used deterministic fallback and produced 12 and 11 verified facts with two citations each. The run recorded the R01 evidence agent's structured-output failure and report writer's rate limit in the draft uncertainties. A fresh process recovered the real R01 draft with the same usage and pending review. Demo threads remain paused. The ledger still held 100 open alerts, 100,000 attempts and zero reconciliation mismatches. Automated tests submitted reviews only to disposable test threads.
