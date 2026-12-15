import sqlite3

from uniscout.pipeline import jobs


def test_log_refreshes_the_heartbeat(tmp_path, monkeypatch):
    path = tmp_path / "t.db"

    def connect():
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        return con

    con = connect()
    con.executescript(
        "CREATE TABLE pipeline_jobs(id INTEGER, updated_at TEXT);"
        "CREATE TABLE job_events(job_id INTEGER, stage TEXT, level TEXT, message TEXT);"
        "INSERT INTO pipeline_jobs VALUES(1, '2000-01-01 00:00:00');")
    con.commit()
    monkeypatch.setattr(jobs, "_con", connect)
    jobs.log(1, "D", "saved 25 pages")
    assert connect().execute("SELECT updated_at FROM pipeline_jobs").fetchone()[0] > "2001"
