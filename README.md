# AI Document Assistant

Phase 1 foundation for a document-grounded RAG assistant: PDF upload validation, page-by-page PyMuPDF text extraction, configurable Tesseract OCR fallback, and a Streamlit inspection UI.

## Architecture Summary

- **`src/config.py`**: Pydantic-validated environment configuration (`Settings`, `get_settings`) with `pathlib.Path` storage directories and backward-compatible aliases.
- **`src/models/document.py`**: Strict Pydantic schemas (`ValidatedDocument`, `PageRecord`, `DocumentRecord`, `DocumentIngestionResult`, `BatchIngestionResult`) with model-level integrity checks.
- **`src/ingestion/validator.py`**: `PDFValidator` enforcing `.pdf` extension, non-empty bytes, size limits, `%PDF-` header, password-protection rejection, and page-count limits.
- **`src/ingestion/ocr.py`**: `TesseractOCR` provider with per-instance language resolution caching, graceful missing-language fallback/skipping, and no permanent caching of transient executable errors.
- **`src/ingestion/extractor.py`**: `PDFExtractor` extracting digital text via PyMuPDF, falling back to OCR when extracted text is below `OCR_MIN_TEXT_CHARS`, and deduplicating overlapping digital/OCR text.
- **`src/ingestion/cleaner.py`**: Whitespace and hyphenation normalization while preserving numbers, currency symbols, units, and dates.
- **`src/ingestion/service.py`**: `IngestionService` orchestrating validation and extraction with per-file error isolation and sanitized UI error messages.
- **`src/chunking/splitter.py` & `src/chunking/service.py`**: Phase 2A `RecursiveCharacterSplitter` and `ChunkingService` splitting extracted pages independently into `DocumentChunk` objects with deterministic IDs and page-level provenance.
- **`src/logging_config.py`**: Idempotent structured JSON logging (`JsonFormatter`, `configure_logging`) compatible with Streamlit and pytest.
- **`app.py`**: Minimal Streamlit UI for uploading PDFs and inspecting page-level extraction results.

## Prerequisites

- **OS**: Windows 10/11 (or Linux/macOS with minor path adjustments)
- **Python**: 3.11 or newer (tested on Python 3.12)
- **Tesseract OCR** (optional, required only for scanned/image-based PDF OCR fallback)

## Windows Installation

### 1. Virtual Environment Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Dependency Installation

Install runtime dependencies:

```powershell
pip install -r requirements.txt
```

Or install runtime + development/test dependencies:

```powershell
pip install -r requirements-dev.txt
```

Alternatively, using `pyproject.toml`:

```powershell
pip install -e ".[dev]"
```

### 3. Tesseract Installation

1. Download and install Tesseract OCR for Windows (e.g., UB Mannheim installer) to `C:\Program Files\Tesseract-OCR\`.
2. Ensure `tesseract.exe` is at `C:\Program Files\Tesseract-OCR\tesseract.exe` (or set `TESSERACT_CMD` in `.env`).
3. Verify installation:

```powershell
tesseract --version
tesseract --list-langs
```

### 4. OCR Language Configuration

Set `OCR_LANGUAGE` in `.env` using Tesseract language codes (e.g., `eng` for English, `ind` for Indonesian, or `eng+ind` for both). Ensure the corresponding `.traineddata` files are installed in Tesseract's `tessdata` directory. If a requested language is missing, the application logs a warning and falls back to available languages or skips OCR gracefully.

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `AI Document Assistant` | Application title shown in Streamlit |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `MAX_UPLOAD_SIZE_MB` | `25` | Maximum uploaded PDF size in MB (legacy alias: `MAX_FILE_SIZE_MB`) |
| `MAX_PDF_PAGES` | `200` | Maximum allowed pages per PDF (legacy alias: `MAX_PAGE_COUNT`) |
| `DATA_DIR` | `data` | Base data directory (`pathlib.Path`) |
| `UPLOAD_DIR` | `data/uploads` | Upload directory (defaults to `<DATA_DIR>/uploads`) |
| `PROCESSED_DIR` | `data/processed` | Processed output directory (defaults to `<DATA_DIR>/processed`) |
| `OCR_ENABLED` | `true` | Enable/disable OCR fallback |
| `OCR_MIN_TEXT_CHARS` | `50` | Minimum digital characters per page before OCR fallback triggers |
| `OCR_DPI` | `200` | Rendering DPI for OCR page rasterization (`72`–`600`) |
| `OCR_LANGUAGE` | `eng` | Tesseract language code(s), `+`-separated |
| `TESSERACT_CMD` | `C:\Program Files\Tesseract-OCR\tesseract.exe` | Path to `tesseract` executable |
| `CHUNK_SIZE` | `1000` | Target maximum chunk size in characters (`>= 1`) |
| `CHUNK_OVERLAP` | `150` | Character overlap between adjacent chunks (`>= 0`, `< CHUNK_SIZE`) |

## Document Chunking (Phase 2A)

- **What chunking is**: Document chunking splits long extracted page text into smaller, self-contained `DocumentChunk` units while preserving document ID, filename, 1-based `page_number`, `chunk_index`, and extraction metadata.
- **Why chunking is needed in RAG**: Full PDF pages or documents are often too large and noisy for embedding models and LLM context windows. Smaller chunks improve retrieval precision so relevant passages (and exact page citations) can be surfaced without diluting semantic similarity.
- **Chunk size and overlap**: `RecursiveCharacterSplitter` splits text hierarchically—preferring paragraph (`\n\n`), line (`\n`), sentence (`. `, `? `, `! `), whitespace (` `), and finally character boundaries—without mixing text across different PDF pages. `CHUNK_SIZE` (default `1000` characters) caps chunk length, while `CHUNK_OVERLAP` (default `150` characters) repeats trailing context from the previous chunk at the start of the next chunk so sentences or facts near a boundary are not severed.

## Running the Streamlit Application

```powershell
streamlit run app.py
```

### Manual UI Verification Procedure

1. Start the app with `streamlit run app.py` and open the displayed local URL in a browser.
2. Confirm the sidebar displays the configured limits and OCR settings, and the empty state prompts to upload PDF files.
3. Upload a valid text PDF and a scanned/image PDF, click **Process Uploaded PDFs**, and verify page-level text, extraction methods (`pymupdf` / `ocr`), and OCR page counts render as expected.
4. Upload an invalid file (e.g., a `.txt` file renamed to `.pdf` or an empty file) alongside a valid PDF and verify per-file error isolation: the invalid file displays an error while the valid PDF still processes.

## Running Tests

Run unit tests (independent of Tesseract installation):

```powershell
pytest -m "not integration"
```

Run chunking tests only:

```powershell
pytest tests/test_chunking.py
```

Run the full test suite (including optional real Tesseract integration tests, which skip automatically if Tesseract or language data is unavailable):

```powershell
pytest
```

Run with coverage report:

```powershell
pytest -m "not integration" --cov=src --cov-report=term-missing
```
