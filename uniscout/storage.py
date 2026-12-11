
from pathlib import Path
import sqlite3

DB_PATH = Path("data/uniscout.db")


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    con.execute("PRAGMA foreign_keys = ON")

    con.executescript("""
    CREATE TABLE IF NOT EXISTS pages (
        id INTEGER PRIMARY KEY,
        url TEXT UNIQUE NOT NULL,
        domain TEXT NOT NULL,
        country TEXT,
        source_type TEXT NOT NULL,
        title TEXT,
        description TEXT,
        text_content TEXT,
        status_code INTEGER,
        fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS universities (
        id INTEGER PRIMARY KEY,
        country TEXT NOT NULL,
        name TEXT NOT NULL,
        homepage TEXT UNIQUE NOT NULL,
        domain TEXT NOT NULL,
        discovered_from TEXT,
        discovery_anchor TEXT,
        review_status TEXT DEFAULT 'Discovered - review identity',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS course_candidates (
        id INTEGER PRIMARY KEY,
        page_url TEXT UNIQUE NOT NULL,
        country TEXT,
        university_domain TEXT,
        title TEXT,
        matched_terms TEXT,
        relevance_score INTEGER DEFAULT 0,
        decision TEXT DEFAULT 'Filtered',
        review_status TEXT DEFAULT 'Needs review',
        FOREIGN KEY(page_url) REFERENCES pages(url)
    );

    CREATE TABLE IF NOT EXISTS crawl_runs (
        id INTEGER PRIMARY KEY,
        started_at TEXT DEFAULT CURRENT_TIMESTAMP,
        finished_at TEXT,
        portals_attempted INTEGER DEFAULT 0,
        pages_saved INTEGER DEFAULT 0,
        universities_discovered INTEGER DEFAULT 0,
        universities_crawled INTEGER DEFAULT 0,
        candidates_found INTEGER DEFAULT 0,
        notes TEXT
    );
    """)

    # Migration support for your existing v0.1 database.
    existing = {
        row["name"]
        for row in con.execute(
            "PRAGMA table_info(course_candidates)"
        )
    }

    migrations = {
        "university_domain":
            "ALTER TABLE course_candidates ADD COLUMN university_domain TEXT",

        "relevance_score":
            "ALTER TABLE course_candidates ADD COLUMN relevance_score INTEGER DEFAULT 0",

        "decision":
            "ALTER TABLE course_candidates ADD COLUMN decision TEXT DEFAULT 'Filtered'"
    }

    for column, statement in migrations.items():
        if column not in existing:
            con.execute(statement)

    con.commit()

    return con


def save_page(con, record):

    con.execute("""
    INSERT INTO pages (
        url, domain, country, source_type,
        title, description, text_content, status_code
    )
    VALUES (
        :url, :domain, :country, :source_type,
        :title, :description, :text_content, :status_code
    )

    ON CONFLICT(url) DO UPDATE SET
        title = excluded.title,
        description = excluded.description,
        text_content = excluded.text_content,
        status_code = excluded.status_code,
        fetched_at = CURRENT_TIMESTAMP
    """, record)

    con.commit()


def save_university(
    con,
    country,
    name,
    homepage,
    domain,
    source,
    anchor
):

    con.execute("""
    INSERT OR IGNORE INTO universities (
        country,
        name,
        homepage,
        domain,
        discovered_from,
        discovery_anchor
    )
    VALUES (?, ?, ?, ?, ?, ?)
    """, (
        country,
        name,
        homepage,
        domain,
        source,
        anchor
    ))

    con.commit()


def save_candidate(
    con,
    url,
    country,
    domain,
    title,
    terms,
    score,
    minimum
):

    decision = (
        "Relevant"
        if score >= minimum
        else "Filtered"
    )

    con.execute("""
    INSERT INTO course_candidates (
        page_url,
        country,
        university_domain,
        title,
        matched_terms,
        relevance_score,
        decision
    )
    VALUES (?, ?, ?, ?, ?, ?, ?)

    ON CONFLICT(page_url) DO UPDATE SET
        title = excluded.title,
        matched_terms = excluded.matched_terms,
        relevance_score = excluded.relevance_score,
        decision = excluded.decision
    """, (
        url,
        country,
        domain,
        title,
        ", ".join(terms),
        score,
        decision
    ))

    con.commit()
