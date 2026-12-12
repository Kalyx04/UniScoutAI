"""Additive database extensions for UniScout AI agentic research.

This module calls the existing storage.connect(), preserving the v0.2 database
and all existing tables/records. It only creates new tables and indexes.
"""
from uniscout.storage import connect as legacy_connect


def connect_agentic():
    con = legacy_connect()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS agent_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_type TEXT NOT NULL,
        target_url TEXT,
        target_country TEXT,
        status TEXT NOT NULL DEFAULT 'queued',
        instructions TEXT,
        result_json TEXT,
        error TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS research_evidence (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        source_url TEXT NOT NULL,
        source_title TEXT,
        field_name TEXT NOT NULL,
        field_value TEXT,
        evidence_quote TEXT,
        confidence REAL DEFAULT 0,
        verification_status TEXT DEFAULT 'needs_review',
        captured_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(task_id) REFERENCES agent_tasks(id)
    );
    CREATE TABLE IF NOT EXISTS notion_sync_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        record_type TEXT NOT NULL,
        record_key TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending_approval',
        notion_page_id TEXT,
        last_error TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(record_type, record_key),
        FOREIGN KEY(task_id) REFERENCES agent_tasks(id)
    );
    CREATE TABLE IF NOT EXISTS agent_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        agent_name TEXT NOT NULL,
        status TEXT NOT NULL,
        input_summary TEXT,
        output_summary TEXT,
        error TEXT,
        started_at TEXT DEFAULT CURRENT_TIMESTAMP,
        finished_at TEXT,
        FOREIGN KEY(task_id) REFERENCES agent_tasks(id)
    );
    CREATE INDEX IF NOT EXISTS idx_agent_tasks_status ON agent_tasks(status);
    CREATE INDEX IF NOT EXISTS idx_evidence_task ON research_evidence(task_id);
    CREATE INDEX IF NOT EXISTS idx_notion_queue_status ON notion_sync_queue(status);
    """)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS pipeline_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        country TEXT,
        instructions TEXT,
        urls_json TEXT NOT NULL,
        stages_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued',
        current_stage TEXT,
        current_step TEXT,
        items_total INTEGER DEFAULT 0,
        items_done INTEGER DEFAULT 0,
        pid INTEGER,
        cancel_requested INTEGER DEFAULT 0,
        error TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        finished_at TEXT
    );
    CREATE TABLE IF NOT EXISTS job_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL,
        ts TEXT DEFAULT CURRENT_TIMESTAMP,
        stage TEXT,
        level TEXT DEFAULT 'info',
        message TEXT
    );
    CREATE TABLE IF NOT EXISTS programme_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER UNIQUE,
        job_id INTEGER,
        source_url TEXT,
        country TEXT,
        record_json TEXT,
        overall_status TEXT,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS url_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT UNIQUE NOT NULL,
        country TEXT NOT NULL,
        title TEXT,
        status TEXT NOT NULL DEFAULT 'candidate',
        score REAL DEFAULT 0,
        reason TEXT,
        task_id INTEGER,
        job_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_url_queue_cs ON url_queue(country,status);
    CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id);
    """)
    for table, column, ddl in (
        ("agent_tasks", "job_id", "INTEGER"),
        ("pipeline_jobs", "options_json", "TEXT"),
        ("research_evidence", "quote_found", "INTEGER"),
        ("research_evidence", "stage", "TEXT"),
    ):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        if column not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    con.commit()
    return con