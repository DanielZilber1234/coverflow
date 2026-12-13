import io
from pathlib import Path

from pypdf import PdfWriter
import pytest

from app.database import get_conn, init_db
from app.pdf_service import extract_pdf_pages


def test_init_db_creates_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "test_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))

    init_db()

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('policies', 'audit_logs');"
        ).fetchall()
        table_names = {row["name"] for row in rows}

    assert table_names == {"policies", "audit_logs"}


def test_extract_pdf_pages_rejects_empty_and_invalid_pdf() -> None:
    with pytest.raises(ValueError):
        extract_pdf_pages(b"")

    with pytest.raises(ValueError):
        extract_pdf_pages(b"not a valid pdf file")


def test_extract_pdf_pages_rejects_blank_pdf_without_text() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)

    with pytest.raises(ValueError):
        extract_pdf_pages(buf.getvalue())

