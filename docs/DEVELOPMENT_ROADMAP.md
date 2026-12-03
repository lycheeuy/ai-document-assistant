# AI Document Assistant --- Development Roadmap

## Delivery Principles

-   Build a working vertical slice before adding every advanced feature.
-   Keep modules independently testable.
-   Record decisions and configuration.
-   Establish a baseline before optimizing.
-   Do not claim quality improvements without evaluation evidence.
-   Each phase ends with tests, documentation, and a short learning
    review.

## Phase 0 --- Project Discovery and Architecture

**Status:** In progress

### Tasks

-   Define problem, users, goals, and non-goals.
-   Define functional and non-functional requirements.
-   Design ingestion and query pipelines.
-   Select provisional technology stack.
-   Define data contracts and module boundaries.
-   Record risks and open decisions.

### Deliverables

-   `PROJECT_SPEC.md`
-   `ARCHITECTURE.md`
-   `DEVELOPMENT_ROADMAP.md`

### Exit criteria

-   Requirements and architecture are documented.
-   Open technical decisions are explicit.
-   The project scope is agreed.

## Phase 1 --- Environment and Document Ingestion Foundation

### Tasks

1.  Create the Python project and virtual environment.
2.  Pin compatible dependencies.
3.  Add configuration and environment-variable handling.
4.  Implement PDF upload validation.
5.  Implement page-aware text extraction with PyMuPDF.
6.  Add extraction diagnostics and optional OCR fallback.
7.  Normalize extracted text without damaging numbers or units.
8.  Define document/page data models.
9.  Add structured logging and exception handling.

### Tests

-   Valid text-based PDF.
-   Scanned PDF and OCR fallback.
-   Corrupt or empty PDF.
-   Incorrect file type.
-   Oversized file.
-   Multiple PDFs where one fails.
-   Page number and document identity preservation.

### Deliverables

-   Working ingestion module.
-   Sample test PDFs.
-   Unit tests and setup instructions.

### Exit criteria

-   Supported PDFs produce page-level text records.
-   Invalid files fail safely with actionable errors.
-   Per-file ingestion status is visible.
-   Tests pass.

## Phase 2 --- Chunking and Embedding Engineering

### Tasks

1.  Implement configurable chunk size and overlap.
2.  Preserve page and document metadata in each chunk.
3.  Inspect chunk boundaries on representative documents.
4.  Integrate a multilingual embedding model.
5.  Add batch embedding and error handling.
6.  Record model ID, dimension, and preprocessing configuration.
7.  Benchmark candidate embedding models on a small labeled dataset.

### Tests

-   Chunk size and overlap behavior.
-   Metadata preservation.
-   Empty-page handling.
-   Stable embedding dimensions.
-   Same model used for document and query embeddings.

### Deliverables

-   Chunking module.
-   Embedding provider.
-   Chunk inspection utility.
-   Initial embedding benchmark.

### Exit criteria

-   Chunks are traceable to source pages.
-   Embeddings are reproducible and validated.
-   Chunking configuration is documented.

## Phase 3 --- Vector Store and Baseline Retrieval

### Tasks

1.  Build and persist a FAISS index.
2.  Store chunk metadata separately and map it reliably to vector IDs.
3.  Implement query embedding.
4.  Implement dense similarity search.
5.  Expose Top-K and score information.
6.  Add index loading, validation, and rebuild behavior.

### Tests

-   Relevant chunk appears for known queries.
-   Returned IDs map to correct metadata.
-   Index can be saved and reloaded.
-   Incompatible embedding manifests are rejected.

### Deliverables

-   FAISS vector store.
-   Baseline dense retriever.
-   Retrieval inspection output.

### Exit criteria

-   Dense retrieval works on the evaluation set.
-   Source provenance survives persistence and reload.

## Phase 4 --- Advanced Retrieval

### Tasks

1.  Implement BM25 sparse retrieval.
2.  Implement dense and sparse candidate retrieval.
3.  Implement Reciprocal Rank Fusion.
4.  Integrate a cross-encoder reranker.
5.  Add optional metadata filters.
6.  Compare dense-only, sparse-only, hybrid, and hybrid-plus-reranking
    results.

### Metrics

-   Recall@K.
-   Precision@K.
-   MRR.
-   nDCG@K.
-   Retrieval latency.

### Deliverables

-   BM25 retriever.
-   Hybrid retriever.
-   RRF fusion.
-   Re-ranker.
-   Comparative evaluation report.

### Exit criteria

-   Each retrieval stage can be inspected independently.
-   Quality and latency trade-offs are documented.
-   The chosen pipeline is supported by evaluation evidence.

## Phase 5 --- LLM Integration and Grounded Answering

### Tasks

1.  Define a replaceable LLM provider interface.
2.  Select a model based on quality, latency, cost, and availability.
3.  Design prompts with explicit evidence boundaries.
4.  Construct context under a token budget.
5.  Return structured answer data.
6.  Validate output with Pydantic.
7.  Implement evidence-aware abstention.
8.  Generate citations from retrieved chunk metadata.
9.  Validate that citations map to real sources.

### Tests

-   Answer supported by one passage.
-   Answer requiring multiple passages.
-   Unsupported question triggers abstention.
-   Citation points to correct document/page.
-   Malformed model output is handled.
-   Retrieved prompt-injection text is treated as untrusted data.

### Deliverables

-   LLM provider.
-   Answer generation pipeline.
-   Citation and abstention logic.

### Exit criteria

-   Answers are grounded in retrieved context.
-   Citations resolve to source pages.
-   Unsupported questions do not receive fabricated factual answers.

## Phase 6 --- Query Understanding and Conversation

### Tasks

1.  Add optional query rewriting.
2.  Preserve the original user question.
3.  Resolve follow-up references using conversation state.
4.  Re-run retrieval for follow-up questions.
5.  Keep conversation context separate from source evidence.
6.  Add session reset and document-scope controls.

### Tests

-   Follow-up question resolves the intended reference.
-   New topic does not inherit irrelevant context.
-   Conversation history cannot override document evidence.
-   Session reset clears expected state.

### Deliverables

-   Query understanding module.
-   Conversation manager.
-   Follow-up question support.

### Exit criteria

-   Multi-turn questions work without weakening grounding.

## Phase 7 --- Evaluation and Optimization

### Tasks

1.  Create a manually reviewed question-and-evidence dataset.
2.  Record a baseline for retrieval and generation.
3.  Evaluate chunking alternatives.
4.  Compare embedding models.
5.  Compare retrieval and reranking configurations.
6.  Evaluate faithfulness, answer relevance, and citation correctness.
7.  Measure latency, resource usage, and cost.
8.  Document failure cases and limitations.

### Deliverables

-   Evaluation dataset.
-   Evaluation scripts.
-   Results report.
-   Selected configuration with rationale.

### Exit criteria

-   Results are repeatable.
-   Quality claims are supported by measurements.
-   Known failure modes are documented.

## Phase 8 --- Streamlit Application and User Experience

### Tasks

1.  Build document upload and library views.
2.  Show per-file processing status.
3.  Build chat interface.
4.  Show citations and retrieved evidence.
5.  Add document filters and management.
6.  Add retrieval/debug view for development.
7.  Add clear empty, loading, and error states.
8.  Add export if useful.

### Deliverables

-   Complete Streamlit application.
-   User guide.
-   Screenshots for portfolio.

### Exit criteria

-   A user can upload documents, ask questions, inspect sources, and
    manage the session without developer intervention.

## Phase 9 --- Deployment and Portfolio Readiness

### Tasks

1.  Add Docker configuration.
2.  Add environment and secrets documentation.
3.  Add health checks and startup validation.
4.  Run tests in a clean environment.
5.  Document setup, architecture, limitations, and evaluation.
6.  Prepare demo documents and example questions.
7.  Record a short product demonstration.
8.  Review licensing and data privacy implications.

### Deliverables

-   Dockerized application.
-   Complete README.
-   Architecture diagram.
-   Evaluation report.
-   Demo and portfolio case study.

### Exit criteria

-   A new developer can reproduce the environment from documentation.
-   The demo works from a clean setup.
-   Limitations and evaluation results are presented honestly.

## Suggested Milestone Summary

  Milestone   Outcome
  ----------- -----------------------------------------------
  M0          Specification and architecture approved
  M1          PDFs reliably become page-aware text records
  M2          Traceable chunks and embeddings
  M3          Persistent dense retrieval
  M4          Hybrid retrieval and reranking
  M5          Grounded answers and citations
  M6          Multi-turn query support
  M7          Measured RAG quality
  M8          Complete Streamlit experience
  M9          Reproducible deployment and portfolio release

## Working Agreement

At the end of each phase: 1. Review the code and architecture. 2. Run
the relevant automated tests. 3. Inspect representative outputs
manually. 4. Record bugs and technical debt. 5. Update the
documentation. 6. Write concise learning notes explaining what was
built, why it was built, and what alternatives exist.

A phase is not complete merely because the application runs once. It is
complete when its acceptance criteria are met and the behavior is
tested.
