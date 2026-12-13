import io
from pypdf import PdfReader


def extract_pdf_pages(file_bytes: bytes) -> tuple[str, int]:
    """Extract text page by page from PDF bytes with Hebrew page markers."""
    if not file_bytes:
        raise ValueError("קובץ ה-PDF שהועלה ריק.")

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ValueError("לא ניתן לקרוא את קובץ ה-PDF. יש לוודא שהקובץ תקין.") from exc

    page_count = len(reader.pages)
    formatted_pages: list[str] = []

    for idx, page in enumerate(reader.pages, start=1):
        raw_page_text = page.extract_text() or ""
        cleaned_text = raw_page_text.strip()
        if cleaned_text:
            formatted_pages.append(f"--- [עמוד {idx}] ---\n{cleaned_text}")

    if not formatted_pages:
        raise ValueError(
            "לא נמצא טקסט ניתן לחילוץ בקובץ ה-PDF (ייתכן שמדובר בקובץ סרוק או ריק)."
        )

    return "\n\n".join(formatted_pages), page_count

