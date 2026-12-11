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
    con.commit()
    return con