# Retrieval methodology

PostgreSQL GIN supports a generated simple text-search vector for normalized French and Arabic text. Query-side lexical expansions cover customer knowledge, vigilance and AML vocabulary. Exact document and article references restrict the candidate set. The dense path uses normalized 1,024-dimensional vectors and exact pgvector cosine similarity filtered by model configuration. Rank fusion combines method ranks with reciprocal rank fusion at k=60. Results are deduplicated by document and article. No approximate vector index is needed for the initial corpus.

The explicit BGE-M3 revision is `5617a9f61b028005a4858fdac845db406aefb181`. CPU inference uses a configurable token limit, batch size and precision. The default precision is float32 and stored vectors use pgvector's float representation. The model's weights are cached outside database storage. A search invocation uses a trusted preloaded model or a reported lexical fallback.

The corpus returns source text and applicability metadata. A retrieval score expresses relevance ranking. Citation verification separately checks cutoff, identity, passage and PDF integrity. Assessing legal interpretations requires qualified judgment.
