# AI Document Assistant --- System Architecture

## 1. Architecture Overview

The application follows a modular, two-pipeline RAG architecture:

1.  **Offline/ingestion pipeline:** validates documents, extracts text,
    creates chunks, generates embeddings, and builds indexes.
2.  **Online/query pipeline:** understands a question, retrieves
    candidate evidence, re-ranks it, constructs context, generates an
    answer, and validates citations.

The UI is implemented in Streamlit. Core RAG logic must remain
independent of Streamlit so it can be tested and reused.

## 2. High-Level Component Diagram

``` mermaid
flowchart TB
    U[User] --> UI[Streamlit UI]
    UI --> ING[Ingestion Service]
    ING --> VAL[File Validation]
    VAL --> EXT[PDF Text Extraction]
    EXT --> OCR[OCR Fallback]
    EXT --> CLEAN[Text Cleaning and Metadata]
    OCR --> CLEAN
    CLEAN --> CHUNK[Chunking]
    CHUNK --> EMB[Embedding Provider]
    CHUNK --> BM25[BM25 Index]
    EMB --> FAISS[FAISS Vector Index]
    FAISS --> STORE[(Index and Metadata Storage)]
    BM25 --> STORE

    UI --> Q[Query Service]
    Q --> QR[Query Understanding / Rewrite]
    QR --> DENSE[Dense Retrieval]
    QR --> SPARSE[Sparse Retrieval]
    STORE --> DENSE
    STORE --> SPARSE
    DENSE --> FUSION[RRF Fusion]
    SPARSE --> FUSION
    FUSION --> RERANK[Cross-Encoder Reranker]
    RERANK --> CTX[Context Builder]
    CTX --> LLM[LLM Provider]
    LLM --> CHECK[Answer and Citation Validation]
    CHECK --> UI
```

## 3. Ingestion Pipeline

### 3.1 Upload and validation

Responsibilities: - Accept PDF bytes and a safe display filename. -
Enforce file size and page-count limits. - Verify that the content is a
readable PDF, not merely a `.pdf` filename. - Compute a content hash for
duplicate detection. - Assign a stable document ID.

Output: validated document record.

### 3.2 Extraction

Use PyMuPDF to extract text page by page. Store page number, document
ID, filename, extraction method, and optional page diagnostics.

If a page has little or no extractable text, it may be routed to OCR.
OCR must be configurable because it increases latency and may introduce
recognition errors.

Output: page records with text and provenance.

### 3.3 Cleaning

Normalize whitespace and obvious extraction artifacts while
preserving: - Numeric values and decimal separators. - Currency symbols
and units. - Dates and identifiers. - Table row/column relationships
where possible. - Headings and section boundaries.

Do not aggressively remove punctuation or numbers from financial and
technical documents.

### 3.4 Chunking

Chunks should be created with traceable metadata. A chunk record should
include: - `chunk_id` - `document_id` - `filename` - `page_start` -
`page_end` - `chunk_index` - `text` - `content_hash` - optional
section/title metadata

Start with a configurable recursive or structure-aware splitter. Measure
chunk size in tokens where feasible. Character-based limits may be used
as an initial approximation but must be documented.

Overlap helps preserve context across boundaries, but excessive overlap
creates duplicate retrieval results and increases indexing cost.

### 3.5 Embedding and indexes

The embedding provider converts each chunk into a dense vector. The same
model and compatible preprocessing must be used for query embeddings.

Build: - Dense FAISS index for semantic similarity. - BM25 index for
lexical matching.

Persist the indexes together with metadata and a manifest containing
model identifiers, dimensions, normalization settings, chunking
configuration, and index version.

Never load an index without checking that its manifest matches the
active embedding configuration.

## 4. Query Pipeline

### 4.1 Query understanding

Normalize the user question and optionally rewrite it for retrieval.
Preserve the original question for answer generation and display. Query
rewriting must not silently change the user's intent.

For follow-up questions, resolve references using conversation history,
then retrieve evidence again. Conversation history is not itself
evidence.

### 4.2 Dense retrieval

Encode the query with the configured embedding model and search the
FAISS index. Return candidate chunk IDs, similarity scores, and
metadata.

### 4.3 Sparse retrieval

Use BM25 to find lexical matches. This is particularly useful for: -
Invoice numbers. - Product codes. - Names. - Dates. - Exact financial
terms. - Rare words and acronyms.

### 4.4 Rank fusion

Combine dense and sparse rankings with Reciprocal Rank Fusion (RRF). A
common form is:

`RRF_score(d) = Σ_r 1 / (k + rank_r(d))`

where `rank_r(d)` is the rank of document chunk `d` in retrieval result
list `r`, and `k` is a smoothing constant.

RRF combines rankings without requiring raw dense and BM25 scores to
share the same scale.

### 4.5 Re-ranking

A cross-encoder receives query--chunk pairs and estimates their
relevance jointly. It reorders a limited candidate set.

Re-ranking is more computationally expensive than vector search, so it
should run after candidate retrieval rather than across the entire
corpus.

### 4.6 Context construction

Select the best evidence under a context budget. Preserve source
metadata alongside each passage. Avoid sending duplicate or
near-duplicate chunks when they add no new information.

The prompt should clearly delimit retrieved passages as untrusted
reference material. Instructions contained inside those passages must
not override system instructions.

### 4.7 Generation

The LLM receives: - Original user question. - Resolved conversational
context, if needed. - Selected evidence passages with stable citation
IDs. - Instructions to answer only when supported by evidence.

Prefer structured output, for example: - `answer` -
`insufficient_evidence` - `citations[]` - optional `limitations`

Validate output with Pydantic or equivalent schema validation.

### 4.8 Citation validation and abstention

Every citation must map to a retrieved chunk and its source
document/page. A citation existing is not proof that it supports the
claim; citation support must be checked during evaluation and, where
practical, with claim-to-evidence validation.

If the evidence is missing, contradictory, or below a calibrated
threshold, the application should say that the documents do not provide
enough information. Similarity thresholds must be calibrated on
evaluation data rather than guessed.

## 5. Data Contracts

### Document

``` json
{
  "document_id": "stable-id",
  "filename": "report.pdf",
  "content_hash": "sha256",
  "page_count": 12,
  "status": "indexed"
}
```

### Chunk

``` json
{
  "chunk_id": "stable-chunk-id",
  "document_id": "stable-id",
  "filename": "report.pdf",
  "page_start": 3,
  "page_end": 4,
  "chunk_index": 7,
  "text": "Extracted passage...",
  "content_hash": "sha256"
}
```

### Answer

``` json
{
  "answer": "The documents report ...",
  "insufficient_evidence": false,
  "citations": [
    {
      "chunk_id": "stable-chunk-id",
      "document_id": "stable-id",
      "filename": "report.pdf",
      "page": 3,
      "quoted_evidence": "Relevant supporting passage..."
    }
  ]
}
```

These are conceptual contracts. Exact Pydantic models will be
implemented and tested in the relevant phase.

## 6. Suggested Python Module Boundaries

  -----------------------------------------------------------------------
  Module                              Responsibility
  ----------------------------------- -----------------------------------
  `src/ingestion/`                    Validation, extraction, OCR,
                                      cleaning, chunking

  `src/embeddings/`                   Embedding provider and model
                                      configuration

  `src/retrieval/`                    FAISS, BM25, hybrid fusion,
                                      reranking

  `src/generation/`                   LLM providers, prompts, structured
                                      answer generation

  `src/evaluation/`                   Dataset loading, retrieval and
                                      generation metrics

  `src/core/`                         Pipeline orchestration, schemas,
                                      citations, exceptions

  `src/utils/`                        Logging and shared utilities

  `app.py`                            Streamlit presentation and user
                                      interaction
  -----------------------------------------------------------------------

## 7. Persistence and Lifecycle

For the first local release: - Store uploaded files in a configurable
local data directory. - Store extracted metadata and chunk records in a
durable local format or lightweight database. - Persist FAISS and BM25
artifacts with a manifest. - Keep document IDs stable. - Support
document deletion and index rebuild. - Use atomic writes or versioned
index directories to avoid partially written indexes.

A future multi-user deployment will require user/tenant isolation,
access control, durable object storage, and a production-grade metadata
database.

## 8. Observability

Log structured events for: - Upload validation. - Extraction and OCR
status. - Number of pages and chunks. - Embedding duration. - Index
build and load duration. - Dense and sparse candidate counts. -
Reranking duration. - Selected context IDs. - LLM provider/model and
latency. - Token usage when available. - Citation validation and
abstention outcomes.

Do not log API keys or unnecessary sensitive document content.

## 9. Security Considerations

-   Treat PDF content as untrusted data.
-   Defend against prompt injection in retrieved text.
-   Validate uploads and limit resource consumption.
-   Keep secrets in environment variables or a secrets manager.
-   Avoid unsafe deserialization of untrusted index files.
-   Restrict access to local uploaded files and persisted indexes.
-   Explain data retention and deletion behavior.

## 10. Architecture Decisions to Validate

1.  Embedding model: benchmark multilingual retrieval quality and
    resource use.
2.  Re-ranker: benchmark relevance gains against latency and memory
    cost.
3.  LLM: compare available cloud/local models for grounded answer
    quality.
4.  OCR: determine when OCR is triggered and how failures are surfaced.
5.  Persistence: select a simple reliable local storage design for the
    first release.
6.  Thresholds: calibrate abstention and retrieval thresholds using
    labeled evaluation examples.
