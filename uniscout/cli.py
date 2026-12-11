
import argparse
import yaml

from .storage import (
    connect,
    save_university
)

from .crawler import PoliteCrawler

from .extract import domain_of


def load_yaml(path):

    with open(
        path,
        "r",
        encoding="utf-8"
    ) as file:

        return yaml.safe_load(file) or {}


def cmd_init(args):

    connect()

    print(
        "Initialised UniScout v0.2 database"
    )


def cmd_crawl(args):

    sources = load_yaml(
        "config/sources.yaml"
    )

    profile = load_yaml(
        "config/profile.yaml"
    )

    con = connect()

    config = sources.get(
        "crawler",
        {}
    )

    delay = (
        args.delay
        if args.delay is not None
        else float(
            config.get("delay_seconds", 2)
        )
    )

    crawler = PoliteCrawler(
        con,
        profile,
        delay=delay
    )

    cursor = con.execute(
        "INSERT INTO crawl_runs DEFAULT VALUES"
    )

    run_id = cursor.lastrowid

    portals = sources.get(
        "discovery_portals",
        []
    )

    seeds = sources.get(
        "university_seeds",
        []
    )

    # Stage 1: Discover from education portals
    for item in portals:

        print(
            f"\n=== PORTAL: {item['name']} ==="
        )

        crawler.crawl_domain(
            item["url"],
            item["country"],
            "discovery_portal",
            args.max_pages or int(
                config.get(
                    "portal_pages_per_source",
                    30
                )
            )
        )

    # Add manually verified university seeds
    for item in seeds:

        save_university(
            con,
            item["country"],
            item["name"],
            item["url"],
            domain_of(item["url"]),
            "manual seed",
            item["name"]
        )

    # Stage 2: Crawl discovered university domains
    rows = con.execute("""
        SELECT country, name, homepage,
               domain, discovered_from
        FROM universities
        ORDER BY country, name
    """).fetchall()

    per_country = {}

    crawled = 0

    max_total = (
        args.max_universities
        or int(
            config.get(
                "max_total_universities",
                24
            )
        )
    )

    per_limit = int(
        config.get(
            "max_universities_per_country",
            8
        )
    )

    for row in rows:

        if crawled >= max_total:
            break

        if (
            per_country.get(
                row["country"],
                0
            ) >= per_limit
        ):
            continue

        print(
            f"\n=== UNIVERSITY CANDIDATE: "
            f"{row['name']} ==="
        )

        crawler.crawl_domain(
            row["homepage"],
            row["country"],
            "university_site",
            int(
                config.get(
                    "university_pages_per_domain",
                    25
                )
            ),
            row["discovered_from"]
        )

        per_country[row["country"]] = (
            per_country.get(
                row["country"],
                0
            ) + 1
        )

        crawled += 1

    con.execute("""
        UPDATE crawl_runs
        SET finished_at = CURRENT_TIMESTAMP,
            portals_attempted = ?,
            pages_saved = ?,
            universities_discovered = ?,
            universities_crawled = ?,
            candidates_found = ?
        WHERE id = ?
    """, (
        len(portals),
        crawler.pages_saved,
        crawler.universities_found,
        crawled,
        crawler.candidates_found,
        run_id
    ))

    con.commit()

    print("\n=== CRAWL COMPLETED ===")

    print(
        f"Pages saved: {crawler.pages_saved}"
    )

    print(
        f"University records found: {len(rows)}"
    )

    print(
        f"University domains crawled: {crawled}"
    )


def cmd_report(args):

    con = connect()

    print("\n=== DATABASE SUMMARY ===")

    for table in (
        "pages",
        "universities",
        "course_candidates"
    ):

        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(
            f"{table}: {count}"
        )

    print(
        "\n=== RELEVANT CANDIDATE PAGES ==="
    )

    rows = con.execute("""
        SELECT country, title, page_url,
               relevance_score, matched_terms
        FROM course_candidates
        WHERE decision = 'Relevant'
        ORDER BY relevance_score DESC
        LIMIT 50
    """).fetchall()

    for row in rows:

        print(
            f"\n[{row['country']}] "
            f"SCORE {row['relevance_score']} | "
            f"{row['title']}"
        )

        print(row["page_url"])

        print(
            f"Matched: {row['matched_terms']}"
        )


def cmd_universities(args):

    con = connect()

    rows = con.execute("""
        SELECT country, name, homepage,
               review_status
        FROM universities
        ORDER BY country, name
    """).fetchall()

    for row in rows:

        print(
            f"[{row['country']}] "
            f"{row['name']} | "
            f"{row['homepage']}"
        )

    print(
        f"\nTotal university candidates: {len(rows)}"
    )


def cmd_candidates(args):

    con = connect()

    rows = con.execute("""
        SELECT country, title, page_url,
               relevance_score, decision,
               matched_terms
        FROM course_candidates
        WHERE relevance_score >= ?
        ORDER BY relevance_score DESC
    """, (
        args.min_score,
    )).fetchall()

    for row in rows:

        print(
            f"\n[{row['decision']}] "
            f"{row['country']} | "
            f"Score: {row['relevance_score']}"
        )

        print(row["title"])
        print(row["page_url"])
        print(row["matched_terms"])

    print(
        f"\nDisplayed {len(rows)} records"
    )


def main():

    parser = argparse.ArgumentParser(
        prog="uniscout"
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True
    )

    init = sub.add_parser("init")
    init.set_defaults(func=cmd_init)

    crawl = sub.add_parser("crawl")

    crawl.add_argument(
        "--max-pages",
        type=int,
        default=None
    )

    crawl.add_argument(
        "--max-universities",
        type=int,
        default=None
    )

    crawl.add_argument(
        "--delay",
        type=float,
        default=None
    )

    crawl.set_defaults(func=cmd_crawl)

    report = sub.add_parser("report")
    report.set_defaults(func=cmd_report)

    universities = sub.add_parser(
        "universities"
    )

    universities.set_defaults(
        func=cmd_universities
    )

    candidates = sub.add_parser(
        "candidates"
    )

    candidates.add_argument(
        "--min-score",
        type=int,
        default=3
    )

    candidates.set_defaults(
        func=cmd_candidates
    )

    args = parser.parse_args()

    args.func(args)


if __name__ == "__main__":
    main()
