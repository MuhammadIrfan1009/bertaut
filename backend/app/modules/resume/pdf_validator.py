from __future__ import annotations

from dataclasses import dataclass

import fitz  # PyMuPDF
from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError

ALLOWED_PDF_MIME_TYPES = frozenset({"application/pdf", "application/x-pdf"})


@dataclass(frozen=True)
class ValidatedPDF:
    page_count: int
    file_size: int


def validate_pdf_bytes(
    data: bytes,
    content_type: str | None,
    settings: Settings,
) -> ValidatedPDF:
    if not data:
        raise AppError(
            code="EMPTY_FILE",
            message="Berkas yang diunggah kosong.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(data) > settings.max_upload_size_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message="Ukuran berkas melebihi batas maksimal 5 MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            details={"max_bytes": settings.max_upload_size_bytes, "actual_bytes": len(data)},
        )

    if content_type and content_type.lower().split(";")[0].strip() not in ALLOWED_PDF_MIME_TYPES:
        raise AppError(
            code="INVALID_PDF",
            message="Tipe berkas harus application/pdf.",
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"content_type": content_type},
        )

    # Check PDF magic header within first 1024 bytes (per PDF spec)
    if b"%PDF-" not in data[:1024]:
        raise AppError(
            code="INVALID_PDF",
            message="Berkas tidak memiliki signature PDF yang valid.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise AppError(
            code="INVALID_PDF",
            message="Berkas PDF rusak atau tidak dapat dibaca.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc

    try:
        if doc.needs_pass or doc.is_encrypted:
            raise AppError(
                code="ENCRYPTED_PDF",
                message=(
                    "PDF terenkripsi atau terkunci kata sandi tidak dapat diproses. "
                    "Buka proteksi PDF atau gunakan jalur isi manual."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        page_count = doc.page_count
        if page_count <= 0:
            raise AppError(
                code="INVALID_PDF",
                message="PDF tidak memiliki halaman yang dapat dibaca.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if page_count > settings.max_pdf_pages:
            raise AppError(
                code="TOO_MANY_PAGES",
                message=f"Jumlah halaman PDF ({page_count}) melebihi batas maksimal {settings.max_pdf_pages} halaman.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                details={"max_pages": settings.max_pdf_pages, "page_count": page_count},
            )
    finally:
        doc.close()

    return ValidatedPDF(page_count=page_count, file_size=len(data))
