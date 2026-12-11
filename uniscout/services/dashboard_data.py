
"""Read models for the UniScout dashboard."""

from uniscout.core.database import ensure_v03_schema


def _scalar(con, sql, params=()):
    row = con.execute(sql, params).fetchone()
    return int(row[0] or 0) if row else 0


def get_overview():
    con = ensure_v03_schema()

    try:
        return {
            "pages": _scalar(
                con, "SELECT COUNT(*) FROM pages"
            ),
            "universities": _scalar(
                con, "SELECT COUNT(*) FROM universities"
            ),
            "programmes": _scalar(
                con, "SELECT COUNT(*) FROM course_candidates"
            ),
            "shortlisted": _scalar(
                con, "SELECT COUNT(*) FROM shortlist"
            ),
            "runs": _scalar(
                con, "SELECT COUNT(*) FROM crawl_runs"
            ),
            "countries": [
                dict(row)
                for row in con.execute("""
                    SELECT country, COUNT(*) AS total
                    FROM universities
                    GROUP BY country
                    ORDER BY country
                """)
            ],
            "recent_runs": [
                dict(row)
                for row in con.execute("""
                    SELECT
                        id,
                        started_at,
                        finished_at,
                        portals_attempted,
                        pages_saved,
                        universities_discovered,
                        universities_crawled,
                        candidates_found
                    FROM crawl_runs
                    ORDER BY id DESC
                    LIMIT 8
                """)
            ],
        }
    finally:
        con.close()


def get_universities(
    country="All",
    institution_type="All",
    verification="All",
    search=""
):
    con = ensure_v03_schema()

    try:
        sql = """
            SELECT
                id,
                country,
                name,
                homepage,
                domain,
                institution_type,
                classification_confidence,
                verification_status,
                review_status,
                discovered_from,
                discovery_anchor
            FROM universities
            WHERE 1=1
        """

        params = []

        if country != "All":
            sql += " AND country = ?"
            params.append(country)

        if institution_type != "All":
            sql += " AND institution_type = ?"
            params.append(institution_type)

        if verification != "All":
            sql += " AND verification_status = ?"
            params.append(verification)

        if search.strip():
            sql += " AND (name LIKE ? OR domain LIKE ?)"
            term = f"%{search.strip()}%"
            params.extend([term, term])

        sql += " ORDER BY country, name COLLATE NOCASE"

        return [
            dict(row)
            for row in con.execute(sql, params)
        ]

    finally:
        con.close()


def get_programmes(
    country="All",
    minimum_score=0,
    search="",
    page_type="All"
):
    con = ensure_v03_schema()

    try:
        sql = """
            SELECT
                c.id,
                c.country,
                c.title,
                c.page_url,
                c.university_domain,
                c.relevance_score,
                c.decision,
                c.review_status,
                c.page_type,
                c.matched_terms,
                c.score_evidence
            FROM course_candidates c
            WHERE c.relevance_score >= ?
        """

        params = [int(minimum_score)]

        if country != "All":
            sql += " AND c.country = ?"
            params.append(country)

        if page_type != "All":
            sql += " AND c.page_type = ?"
            params.append(page_type)

        if search.strip():
            sql += """
                AND (
                    c.title LIKE ?
                    OR c.page_url LIKE ?
                    OR c.university_domain LIKE ?
                )
            """

            term = f"%{search.strip()}%"
            params.extend([term, term, term])

        sql += """
            ORDER BY
                c.relevance_score DESC,
                c.country,
                c.title COLLATE NOCASE
        """

        return [
            dict(row)
            for row in con.execute(sql, params)
        ]

    finally:
        con.close()


def get_shortlist():
    con = ensure_v03_schema()

    try:
        rows = con.execute("""
            SELECT
                s.id AS shortlist_id,
                s.notes,
                s.created_at,
                c.id AS candidate_id,
                c.country,
                c.title,
                c.page_url,
                c.university_domain,
                c.relevance_score,
                c.page_type
            FROM shortlist s
            JOIN course_candidates c
                ON c.id = s.course_candidate_id
            ORDER BY s.created_at DESC
        """)

        return [dict(row) for row in rows]

    finally:
        con.close()


def add_to_shortlist(candidate_id: int, notes=""):
    con = ensure_v03_schema()

    try:
        con.execute(
            """
            INSERT OR IGNORE INTO shortlist(
                course_candidate_id,
                notes
            )
            VALUES (?, ?)
            """,
            (int(candidate_id), notes.strip() or None)
        )

        con.commit()

    finally:
        con.close()


def remove_from_shortlist(shortlist_id: int):
    con = ensure_v03_schema()

    try:
        con.execute(
            "DELETE FROM shortlist WHERE id = ?",
            (int(shortlist_id),)
        )

        con.commit()

    finally:
        con.close()
