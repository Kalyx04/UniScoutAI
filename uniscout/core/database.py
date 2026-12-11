
"""SQLite connection and safe, additive v0.3 migrations.

Existing v0.2 rows and tables are retained. This module only creates
new objects or adds columns. It never drops or rebuilds existing tables.
"""

from pathlib import Path
import os
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "uniscout.db"


def database_path() -> Path:
    configured = os.environ.get("UNISCOUT_DB_PATH")

    if configured:
        return Path(configured).expanduser()

    return DEFAULT_DB_PATH


def connect(read_only: bool = False) -> sqlite3.Connection:
    path = database_path()

    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(path), timeout=30)
    else:
        if not path.exists():
            raise FileNotFoundError(
                f"UniScout database not found at {path}. "
                "Run the existing CLI init command first."
            )

        connection = sqlite3.connect(
            f"file:{path.as_posix()}?mode=ro",
            uri=True,
            timeout=30
        )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


def _columns(connection, table):
    return {
        row["name"]
        for row in connection.execute(
            f"PRAGMA table_info({table})"
        )
    }


def _add_column(connection, table, column, definition):
    if column not in _columns(connection, table):
        connection.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def ensure_v03_schema(connection=None):
    """Apply safe additive migrations and return the open connection."""

    con = connection or connect()

    required = {
        "pages",
        "universities",
        "course_candidates",
        "crawl_runs"
    }

    existing_tables = {
        row["name"]
        for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }

    missing = required - existing_tables

    if missing:
        raise RuntimeError(
            "The database does not look like a UniScout v0.2 database. "
            f"Missing tables: {', '.join(sorted(missing))}. "
            "Run the original 'python -m uniscout.cli init' command first."
        )

    # Institution classification.
    _add_column(
        con, "universities",
        "institution_type",
        "TEXT DEFAULT 'UNKNOWN'"
    )

    _add_column(
        con, "universities",
        "classification_confidence",
        "REAL DEFAULT 0"
    )

    _add_column(
        con, "universities",
        "verification_status",
        "TEXT DEFAULT 'UNVERIFIED'"
    )

    _add_column(
        con, "universities",
        "canonical_domain",
        "TEXT"
    )

    _add_column(
        con, "universities",
        "alias_of",
        "INTEGER"
    )

    _add_column(
        con, "universities",
        "review_notes",
        "TEXT"
    )

    # Page classification.
    _add_column(
        con, "pages",
        "page_type",
        "TEXT DEFAULT 'UNKNOWN'"
    )

    _add_column(
        con, "pages",
        "page_class_confidence",
        "REAL DEFAULT 0"
    )

    # Programme candidate classification.
    _add_column(
        con, "course_candidates",
        "page_type",
        "TEXT DEFAULT 'UNKNOWN'"
    )

    _add_column(
        con, "course_candidates",
        "score_evidence",
        "TEXT"
    )

    # New shortlist table.
    con.executescript("""
        CREATE TABLE IF NOT EXISTS shortlist (
            id INTEGER PRIMARY KEY,
            course_candidate_id INTEGER NOT NULL UNIQUE,
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(course_candidate_id)
                REFERENCES course_candidates(id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_universities_country
            ON universities(country);

        CREATE INDEX IF NOT EXISTS idx_course_candidates_country_score
            ON course_candidates(country, relevance_score DESC);

        CREATE INDEX IF NOT EXISTS idx_pages_country_type
            ON pages(country, page_type);
    """)

    con.commit()

    return con
