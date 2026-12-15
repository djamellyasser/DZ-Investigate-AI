# Phase 6 validation

PostgreSQL is at revision `0009_regulatory_rag`. The Phase 5 registry exposes 14 operational tools, including regulatory search and the existing restricted draft writer.

## Corpus and indexing

| Measure | Value |
| --- | ---: |
| documents | 5 |
| versions | 18 |
| french | 10 |
| arabic | 8 |
| english | 0 |
| pages | 161 |
| pages flagged | 57 |
| articles | 683 |
| chunks | 699 |
| embeddings | 360 |
| storage bytes | 9,011,200 |

The database retains both the preliminary lexical processing snapshot and the tokenizer-based processing snapshot for editions that went through both. The source registry records ten distinct downloaded official PDF editions across five legal instruments. Review of the 83 unique PDF pages flagged 30 and identified 345 articles. The language and version counters above include processing snapshots. Original source bytes are retained once per registered source.

Model revision `5617a9f61b028005a4858fdac845db406aefb181`, vector dimension 1024, CPU float32, four inference threads, batch size four, sequence limit 1,024. The device was an Intel Core i7-10850H under WSL2. Peak process RSS was 2117 MiB.

Timed first-pass ingestion phases from the committed run.
- extraction seconds took 0.96 s.
- parsing seconds took 3.90 s.
- embedding seconds took 433.84 s.
- Embedding throughput was 0.83 passages/s.

Replaying the indexed configuration inserted zero corpus rows. Exact-source acquisition was unavailable for 6 registered editions.

## Read-only PostgreSQL demonstrations

| Alert | Cutoff | Verified citations | Tool wall time |
| --- | --- | --- | ---: |
| `DZ-ALT-04ccce8fbb7cfa1b39d04dc6` | 2025-06-20 | 24-03 art. 24 (PDF 25–25), 24-03 art. 17 (PDF 23–23), 24-03 art. 35 (PDF 26–26) | 627.28 ms |
| `DZ-ALT-0cce08360b8cf2376992084e` | 2025-06-20 | 25-03 art. 17 (PDF 25–26), 25-03 art. 18 (PDF 26–26), 25-03 art. 4 (PDF 24–24) | 228.86 ms |
| `DZ-ALT-09aef5e15f6d622d471b242f` | 2025-06-05 | 24-03 art. 24 (PDF 28–28), 24-03 art. 27 (PDF 29–29), 24-03 art. 18 (PDF 26–27) | 249.70 ms |

The June cutoff excluded Regulations 25-14 and Instruction 04-2026. A disposable integration fixture supplied a later KYC instruction with a verified effective date to exercise the same SQL filter independently of PDF availability. Article-specific replacement, unpublished and uncertain versions, source hashes and restricted database privileges were exercised. All 100 alerts remained open and matched their fingerprints. The 100,000-row ledger and account balances matched their original fingerprints and reconciliation was zero centimes. No operational investigation or draft was created.

The full regression suite passed 62 tests with one existing Starlette deprecation warning. The optional LLM service was exercised with a mock to confirm rejection of unsupported citation IDs. No Groq requests were issued.

## Retrieval timings

| Strategy | Minimum ms | Median ms | P95 ms | Repetitions |
| --- | ---: | ---: | ---: | ---: |
| lexical | 19.41 | 20.72 | 25.01 | 5 |
| dense | 182.32 | 200.16 | 634.77 | 5 |
| hybrid | 175.94 | 188.36 | 250.66 | 5 |
| citation | 24.98 | 29.45 | 35.64 | 5 |

Each search sample includes query encoding where applicable. The citation sample includes opening and hashing the official PDF. P95 is the largest of five observations. These timings describe a local development corpus.
