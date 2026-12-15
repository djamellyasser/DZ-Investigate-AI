# Preliminary regulatory retrieval evaluation

The isolated benchmark contains 92 provisional questions, with 32 development and 60 held-out. French and Arabic queries cover official-text references, topic retrieval, amended provisions, publication and applicability boundaries. The source-derived article annotations require independent review. Settings were frozen for the held-out run.

The evaluation unit is a question. Recall uses the number of annotated relevant article keys for that question. Precision uses five result slots, including empty slots. MRR assigns zero when no relevant article is returned. nDCG uses binary annotations. These retrieval metrics use answerable questions only. Abstention uses insufficient-evidence questions. Citation reference validity divides verified passages by returned passages. Query-level citation validity requires every returned citation for that query to verify. The temporal check uses cutoff eligibility and a separate future-document exclusion test.

| Strategy | Answerable | Recall@1 | Recall@3 | Recall@5 | Precision@5 | Hit@5 | MRR | nDCG@5 | Exact top 1 | Abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| lexical | 55 | 0.673 | 0.873 | 0.909 | 0.182 | 0.909 | 0.769 | 0.804 | 1.000 | 1.000 |
| dense | 55 | 0.909 | 1.000 | 1.000 | 0.200 | 1.000 | 0.955 | 0.966 | 1.000 | 1.000 |
| hybrid | 55 | 0.836 | 0.964 | 0.964 | 0.193 | 0.964 | 0.891 | 0.910 | 1.000 | 1.000 |

Language, exact/general/historical breakdowns, numerator-equivalent averages, denominators, citation validity and latency are in the machine-readable held-out evaluation report. The executed notebook plots these measured results.
