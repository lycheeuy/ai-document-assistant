"""Minimal Streamlit UI for Phase 1 PDF ingestion and extraction inspection."""

import streamlit as st

from src.config import get_settings
from src.ingestion.service import IngestionService
from src.logging_config import configure_logging, get_logger
from src.models.document import BatchIngestionResult, IngestionStatus

logger = get_logger(__name__)


def _render_batch_results(batch_result: BatchIngestionResult) -> None:
    """Render batch metrics, per-file errors, and extracted page text."""
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Files", batch_result.total_files)
    col2.metric("Processed", batch_result.processed_count)
    col3.metric("Failed", batch_result.failed_count)

    for item in batch_result.results:
        if item.status == IngestionStatus.FAILED:
            st.error(
                f"**{item.filename}** could not be processed: {item.error_message}"
            )
            continue

        doc = item.document
        assert doc is not None
        with st.expander(
            f"{doc.filename} — {doc.page_count} page(s) | ID: {doc.document_id}",
            expanded=True,
        ):
            st.write(
                f"**Document ID:** `{doc.document_id}` | "
                f"**SHA-256:** `{doc.content_hash[:16]}...` | "
                f"**Size:** {doc.size_bytes:,} bytes | "
                f"**OCR pages:** {doc.ocr_pages_count}"
            )
            for warning in doc.warnings:
                st.warning(warning)

            for page in doc.pages:
                st.markdown(
                    f"**Page {page.page_number}** "
                    f"(`{page.extraction_method.value}`, "
                    f"{page.cleaned_char_count} chars)"
                )
                st.text_area(
                    label=f"Page {page.page_number} text",
                    value=page.text,
                    height=150,
                    key=f"{doc.document_id}_p{page.page_number}",
                    label_visibility="collapsed",
                )


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    st.set_page_config(
        page_title=settings.app_name,
        page_icon="📄",
        layout="wide",
    )

    st.title(settings.app_name)
    st.caption("Phase 1 — PDF Validation, PyMuPDF Extraction, and OCR Fallback")

    with st.sidebar:
        st.header("Ingestion Configuration")
        st.write(f"**Max file size:** {settings.max_upload_size_mb} MB")
        st.write(f"**Max pages:** {settings.max_pdf_pages}")
        st.write(f"**OCR enabled:** {settings.ocr_enabled}")
        st.write(f"**OCR language:** `{settings.ocr_language}`")
        st.write(f"**OCR min text threshold:** {settings.ocr_min_text_chars} chars")

    uploaded_files = st.file_uploader(
        "Upload one or more PDF documents",
        type=["pdf"],
        accept_multiple_files=True,
    )

    if not uploaded_files:
        st.info("Upload PDF files to validate and inspect page-level extracted text.")
        return

    if st.button("Process Uploaded PDFs", type="primary"):
        try:
            service = IngestionService.from_settings(settings=settings)
            payload = [(f.name, f.getvalue()) for f in uploaded_files]
            batch_result = service.ingest_batch(payload)
        except Exception:
            logger.exception("Unexpected error during batch PDF processing")
            st.error(
                "An unexpected error occurred while processing the uploaded files. "
                "Please check the application logs."
            )
            return

        _render_batch_results(batch_result)


if __name__ == "__main__":
    main()
