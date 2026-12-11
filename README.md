# UniScout AI — Phase 1 starter

A local-first university discovery and website-crawling scaffold. It stores pages and course-page candidates in SQLite. It does **not** yet use an LLM or write to Notion; those are later milestones after the crawl pipeline is reliable.

## Requirements
- Python 3.10+
- Internet connection
- 16 GB RAM is sufficient for Phase 1. No local AI model is needed yet.

## Setup (Windows PowerShell)
```powershell
cd UniScout-AI
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run
```powershell
python -m uniscout.cli init
python -m uniscout.cli crawl --max-pages 30
python -m uniscout.cli report
```

The first run uses the official discovery portals configured in `config/sources.yaml`.
Add university official domains and programme/admissions URLs to that file as we build the shortlist.

## Important operating rules
- Crawl only public pages. Respect each site's robots.txt, terms, rate limits and access controls.
- Do not bypass login walls, CAPTCHAs or anti-bot controls.
- Keep requests slow. The default is one request every 2 seconds per run.
- A portal page is a discovery lead, not final admissions evidence. Admission facts must ultimately be checked against the university's own official pages.
- Dates are stored as extracted text until a later validation stage can distinguish exact dates, rolling admissions, and unpublished deadlines.
- This MVP does not send emails, submit applications, or infer missing admission facts.

## Project layout
- `config/profile.yaml`: academic search profile; edit before large discovery runs.
- `config/sources.yaml`: official portals and university seeds.
- `uniscout/crawler.py`: polite same-domain crawler and sitemap reader.
- `uniscout/storage.py`: SQLite storage.
- `uniscout/extract.py`: lightweight keyword-based course-page candidate detection.
- `uniscout/cli.py`: command-line interface.
- `data/`: local database and crawl snapshots (created at runtime).

## Next milestones
1. Add a search/discovery adapter for portal results and official university directories.
2. Add course/admissions page classification and structured extraction.
3. Add source-level evidence, dates checked, and confidence/verification status.
4. Connect Notion using a dedicated integration token stored in `.env`.
5. Add a local Streamlit dashboard after CLI behaviour is stable.
