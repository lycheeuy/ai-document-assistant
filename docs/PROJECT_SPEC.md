# AI Document Assistant --- Project Specification

**Project type:** Advanced Retrieval-Augmented Generation (RAG)
application\
**Interface:** Streamlit\
**Primary language:** Python\
**Status:** Phase 0 --- Discovery and Specification

## 1. Executive Summary

AI Document Assistant is a document-grounded question-answering
application. Users upload one or more PDF files, ask questions in
natural language, and receive answers supported by retrieved document
evidence and page-level citations.

The system uses a modular RAG architecture. It separates document
ingestion and indexing from query-time retrieval and generation. The
advanced retrieval path combines dense semantic search and sparse
keyword search, fuses candidate rankings, applies cross-encoder
re-ranking, and passes selected evidence to an LLM.

The system must be able to abstain when the available evidence is
insufficient. It must not present unsupported model-generated statements
as facts.

## 2. Problem Statement

Organizations store operational knowledge in PDFs such as financial
reports, policies, contracts, procedures, and technical reports.
Manually locating facts across multiple documents is slow and makes
cross-document questions difficult.

A conventional LLM chatbot may answer confidently using incomplete or
fabricated knowledge. This project addresses that limitation by
grounding responses in retrieved document passages and exposing source
references.

## 3. Goals

1.  Allow users to upload and manage multiple PDF documents.
2.  Extract text while preserving document identity and page metadata.
3.  Support text-based PDFs and scanned PDFs through an OCR fallback.
4.  Split extracted content into configurable, traceable chunks.
5.  Generate multilingual embeddings and build a vector index.
6.  Support hybrid retrieval using dense and sparse search.
7.  Improve candidate ordering with reciprocal-rank fusion (RRF) and
    cross-encoder re-ranking.
8.  Generate answers grounded in retrieved evidence.
9.  Display citations that link each evidence passage to its source
    document and page.
10. Abstain or request clarification when evidence is insufficient.
11. Evaluate retrieval and answer quality using repeatable test data.
12. Provide a usable Streamlit interface and reproducible deployment
    setup.

## 4. Non-Goals for the Initial Release

-   Training a foundation LLM from scratch.
-   Replacing enterprise document-management systems.
-   Guaranteeing perfect extraction from every PDF layout.
-   Providing legal, financial, or medical advice.
-   Supporting arbitrary file formats beyond PDF in the first release.
-   Building a distributed, multi-tenant production service in the first
    iteration.

## 5. Target Users and Use Cases

### Target users

-   Analysts reviewing business and financial reports.
-   Employees searching internal policies and SOPs.
-   Students and researchers reviewing academic documents.
-   Technical teams exploring specifications and manuals.

### Example use cases

-   "What was the total operating expense in January?"
-   "Which page describes the employee leave policy?"
-   "Compare the reported revenue in the two uploaded quarterly
    reports."
-   "What conditions must be met before a purchase order is approved?"

For numerical questions, the system should retrieve the relevant
evidence and preserve units, periods, and qualifications. If arithmetic
across multiple passages is required, the system must make the
calculation traceable rather than inventing a total.

## 6. Functional Requirements

  -------------------------------------------------------------------------
  ID                Requirement       Priority          Acceptance
                                                        criterion
  ----------------- ----------------- ----------------- -------------------
  FR-01             Upload multiple   Must              Valid PDFs can be
                    PDFs                                uploaded and listed

  FR-02             Validate uploaded Must              Invalid, empty,
                    files                               oversized, or
                                                        unsupported files
                                                        are rejected with
                                                        useful errors

  FR-03             Extract PDF text  Must              Extracted text
                                                        retains page-level
                                                        provenance

  FR-04             OCR fallback      Should            Scanned pages can
                                                        be OCR-processed
                                                        when configured

  FR-05             Clean and         Must              Repeated whitespace
                    normalize text                      and extraction
                                                        artifacts are
                                                        handled without
                                                        deleting meaningful
                                                        content

  FR-06             Chunk documents   Must              Chunks respect
                                                        configured
                                                        size/overlap and
                                                        retain metadata

  FR-07             Generate          Must              Each indexable
                    embeddings                          chunk has an
                                                        embedding

  FR-08             Build dense index Must              Embeddings can be
                                                        persisted and
                                                        searched

  FR-09             Build sparse      Should            BM25 can retrieve
                    index                               exact terms and
                                                        identifiers

  FR-10             Hybrid retrieval  Must              Dense and sparse
                                                        candidates are
                                                        fused using a
                                                        documented strategy

  FR-11             Re-rank           Must              Cross-encoder
                    candidates                          produces a ranked
                                                        candidate list

  FR-12             Generate grounded Must              LLM receives
                    answers                             selected evidence
                                                        and grounding
                                                        instructions

  FR-13             Show citations    Must              Citations identify
                                                        document and page
                                                        and resolve to
                                                        retrieved evidence

  FR-14             Abstain on weak   Must              Insufficient
                    evidence                            evidence produces a
                                                        clear limitation
                                                        response

  FR-15             Conversation      Should            Follow-up questions
                    history                             can use relevant
                                                        conversation
                                                        context without
                                                        losing document
                                                        grounding

  FR-16             Document          Should            Users can inspect
                    management                          and remove indexed
                                                        documents

  FR-17             Evaluation        Must              A fixed
                    workflow                            question/evidence
                                                        dataset can be
                                                        evaluated

  FR-18             Observability     Should            Retrieval counts,
                                                        latency, errors,
                                                        and model
                                                        configuration are
                                                        logged
  -------------------------------------------------------------------------

## 7. Non-Functional Requirements

### Reliability

-   A failure on one document must not silently corrupt other documents.
-   Ingestion operations should report per-file status.
-   Persisted indexes must be reloadable and validated before use.

### Security and privacy

-   Validate file extension and actual file content.
-   Apply configurable upload size limits.
-   Never commit API keys or private documents to source control.
-   Treat retrieved document text as untrusted input; it may contain
    prompt-injection instructions.
-   Do not execute instructions found inside uploaded documents.
-   Clearly communicate where documents and indexes are stored.

### Maintainability

-   Keep ingestion, embedding, retrieval, generation, evaluation, and UI
    modules separate.
-   Define interfaces around replaceable providers.
-   Centralize configuration and avoid hard-coded secrets.

### Reproducibility

-   Pin dependency versions after compatibility testing.
-   Record embedding model, reranker model, chunking settings, and index
    configuration.
-   Keep a repeatable evaluation dataset and baseline results.

### Performance

-   Measure ingestion time, retrieval latency, reranking latency, and
    generation latency separately.
-   Avoid re-embedding unchanged documents unnecessarily.
-   Set configurable limits for retrieved candidates and context size.

## 8. Initial Technical Stack

  -----------------------------------------------------------------------
  Layer                   Initial choice          Notes
  ----------------------- ----------------------- -----------------------
  Language                Python                  Main application
                                                  language

  UI                      Streamlit               Interactive document
                                                  assistant

  PDF extraction          PyMuPDF                 Page-aware text
                                                  extraction

  OCR                     Tesseract               Optional scanned-page
                                                  fallback

  Chunking                LangChain text          Keep splitter behind a
                          splitters or custom     small interface
                          splitter                

  Dense embeddings        BAAI/bge-m3             Candidate multilingual
                                                  embedding model;
                                                  benchmark before
                                                  finalizing

  Vector search           FAISS                   Local dense vector
                                                  index

  Sparse retrieval        BM25                    Exact-term and lexical
                                                  matching

  Rank fusion             Reciprocal Rank Fusion  Combine dense and
                                                  sparse rankings

  Re-ranker               BGE reranker family     Candidate model;
                                                  benchmark quality and
                                                  resource use

  LLM                     Configurable provider   Select cloud/local
                                                  model after hardware
                                                  and cost review

  Schemas                 Pydantic                Validate structured
                                                  inputs and outputs

  Tests                   Pytest                  Unit and integration
                                                  tests

  Evaluation              Custom metrics +        Use metrics appropriate
                          optional RAGAS          to the dataset

  Packaging               Docker                  Reproducible runtime
  -----------------------------------------------------------------------

Technology choices are provisional until Phase 1 compatibility,
hardware, licensing, latency, and cost checks are complete.

## 9. Quality and Evaluation Strategy

Evaluation must separate retrieval quality from answer quality.

### Retrieval metrics

-   Recall@K: whether relevant evidence appears in the top K results.
-   Precision@K: proportion of retrieved results that are relevant.
-   MRR: ranking quality based on the first relevant result.
-   nDCG@K: ranking quality with graded relevance labels.

### Generation metrics

-   Faithfulness: whether answer claims are supported by retrieved
    context.
-   Answer relevance: whether the answer addresses the question.
-   Citation correctness: whether cited pages actually support the
    associated claims.
-   Abstention quality: whether the system declines to answer when
    evidence is insufficient.

### Operational metrics

-   Ingestion duration per page/document.
-   Retrieval and reranking latency.
-   End-to-end response latency.
-   Token usage and estimated model cost.
-   Error rate and OCR fallback rate.

A small, manually reviewed evaluation set must be created before
optimization. Improvements must be compared against a baseline using the
same questions and source documents.

## 10. Risks and Mitigations

  -----------------------------------------------------------------------
  Risk                                Mitigation
  ----------------------------------- -----------------------------------
  Poor PDF extraction                 Page-level extraction checks and
                                      OCR fallback

  Bad chunk boundaries                Compare chunking strategies and
                                      inspect retrieved passages

  Embedding mismatch                  Use the same embedding
                                      model/version for indexing and
                                      query encoding

  Retrieval misses exact figures      Hybrid retrieval and metadata-aware
                                      filtering

  Irrelevant context                  Re-ranking and context selection

  Hallucinated answers                Evidence-constrained prompting,
                                      validation, and abstention

  Incorrect citations                 Preserve chunk-to-page provenance
                                      and validate citation IDs

  Prompt injection in PDFs            Treat retrieved text as data, not
                                      instructions

  High memory usage                   Benchmark model sizes, batch sizes,
                                      and CPU/GPU requirements

  Dependency incompatibility          Pin and test a known-good
                                      environment
  -----------------------------------------------------------------------

## 11. Definition of Done

The initial project is complete when: - Users can upload multiple PDFs
and see ingestion status. - Text extraction and page metadata are
correct on the supported test set. - Chunking and embedding are
reproducible. - Dense and sparse retrieval can be inspected
independently. - Hybrid retrieval and re-ranking return traceable source
chunks. - Answers are grounded in retrieved evidence and include working
page citations. - The application abstains on questions not supported by
the documents. - Automated tests cover core ingestion, retrieval, and
citation behavior. - Evaluation results and limitations are
documented. - The application can be run from documented setup
instructions.

## 12. Open Decisions

The following decisions will be finalized during implementation: - LLM
provider and model based on quality, latency, cost, and available
hardware. - Whether OCR runs locally or through an optional service. -
Final embedding and reranker model after benchmark. - Persistence
strategy and index lifecycle. - Whether document collections are
isolated per user/session or shared in a local single-user deployment.
