from contextlib import contextmanager
import os
import sqlite3
from typing import Iterator


def get_database_path() -> str:
    """Return the configured SQLite database path."""
    return os.getenv("DATABASE_PATH", "./coverflow.db")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory and automatic commit."""
    conn = sqlite3.connect(get_database_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize required SQLite tables if they do not exist."""
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                page_count INTEGER NOT NULL,
                raw_text TEXT NOT NULL,
                identity_json TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                endpoint TEXT NOT NULL,
                policy_id INTEGER,
                latency_ms INTEGER NOT NULL,
                confidence_score REAL,
                decision_summary TEXT,
                input_tokens INTEGER DEFAULT 0,
                output_tokens INTEGER DEFAULT 0,
                estimated_cost_usd REAL DEFAULT 0.0,
                is_offline_fallback INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(audit_logs);").fetchall()
        }
        migrations = {
            "input_tokens": "INTEGER DEFAULT 0",
            "output_tokens": "INTEGER DEFAULT 0",
            "estimated_cost_usd": "REAL DEFAULT 0.0",
            "is_offline_fallback": "INTEGER DEFAULT 0",
        }
        for col_name, col_def in migrations.items():
            if col_name not in existing_cols:
                conn.execute(
                    f"ALTER TABLE audit_logs ADD COLUMN {col_name} {col_def};"
                )

