# CS501 Lecture 8: Retrieval-Augmented Generation

Pipeline: Documents -> Chunking -> Embeddings -> Vector store -> Retrieval -> LLM -> Response.

- Typical chunk size: **300-800 tokens** with 10-20% overlap.
- Embedding models map text to dense vectors; cosine similarity ranks chunks.
- RAG reduces hallucination on domain questions, but fails when retrieval misses the relevant chunk.
- Evaluation: retrieval recall@k, answer faithfulness and answer relevance.
