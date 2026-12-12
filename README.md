# UniScout AI

A local-first tool for finding and researching university programmes. It has two layers:

1. **Crawler (Phase 1):** polite same-domain crawler that stores pages and course-page candidates in SQLite.
2. **Agentic research:** fetches an official programme page through a CDP browser (Obscura) and extracts structured, evidence-bound programme details with an **NVIDIA-hosted Nemotron** model.

A Streamlit dashboard sits on top of both. No local AI model is needed.

## Requirements
- Python 3.10+
- Internet connection
- An NVIDIA API key (https://build.nvidia.com)
- Obscura (CDP browser) running on `127.0.0.1:9222`. This is only needed for agentic page research, not for the crawler or dashboard.

## Setup (Windows PowerShell)
```powershell
cd UniScout-AI
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a `.env` file in the project root (see `.env.example`):
```env
NVIDIA_KEY="nvapi-..."
NVIDIA_MODEL="nvidia/nemotron-3-ultra-550b-a55b"
# Optional, for Notion sync:
# NOTION_API_KEY=...
# NOTION_DATABASE_ID=...
```
`.env` holds secrets. Never commit it or paste the key anywhere public.

## Start the project

**1. Dashboard (main entry point)**
```powershell
streamlit run app.py
```
This opens the UniScout AI dashboard in your browser. The *Agentic Research* page shows whether the NVIDIA model is reachable.

**Dashboard workflow (recommended, country-wise):** choose a country, then **D** crawls portals and seeded universities into the local SQLite DB and an LLM picks programme pages into the URL queue; **A/B/C** then take URLs from that queue. Notion: add `NOTION_API_KEY`, then either share a database with the integration and set `NOTION_DATABASE_ID`, or create one from the *Notion* tab.

**Details:** open *Research Pipeline* in the sidebar, paste programme URLs, choose stages and press *Start pipeline*. The job runs in a background process; the *Live monitor* tab shows stage status, progress and an event log, and *Results* / *Notion queue* show the output.

- **Stage A (Extract):** fetch each page (Obscura, with plain-HTTP fallback) and extract every detail with evidence.
- **Stage B (Enrich):** follow admissions, fees, deadlines and scholarship links and merge the extra evidence.
- **Stage C (Notion):** queue merged records; verified ones sync automatically, the rest wait for approval. Needs `NOTION_API_KEY` / `NOTION_DATABASE_ID` in `.env` and `notion.enabled: true`.

Each field is `verified` only when its quote is found in the fetched page text and confidence is high; otherwise `needs_review`; absent values are `not_found`.

**2. Legacy crawler CLI (optional, no longer in the dashboard)**
```powershell
python -m uniscout.cli init
python -m uniscout.cli crawl --max-pages 30
python -m uniscout.cli report
```

**3. Agent CLI**
```powershell
python -m uniscout.agent_cli init       # create agentic tables (legacy data preserved)
python -m uniscout.agent_cli doctor     # check NVIDIA API connection and config
python -m uniscout.agent_cli research-page --url "https://university.example/programme" --country Poland
```
Start Obscura on port 9222 first for `research-page`.

## Configuration
- `.env`: `NVIDIA_KEY`, `NVIDIA_MODEL` (and optional Notion keys).
- `config/agentic.yaml`: LLM base URL, timeout, temperature and max tokens; browser CDP URL; research limits; Notion settings. `NVIDIA_MODEL` in `.env` overrides the model named here.
- `config/profile.yaml`: academic search profile; edit before large discovery runs.
- `config/sources.yaml`: official portals and university seeds.

## Tests
```powershell
python -m pytest tests
```

## Operating rules
- Crawl only public pages. Respect robots.txt, terms, rate limits and access controls.
- Do not bypass login walls, CAPTCHAs or anti-bot controls.
- Keep requests slow (default: one request every 2 seconds).
- A portal page is a discovery lead, not admissions evidence. Verify facts on the university's own official pages.
- The agent extracts only what the page text supports. It does not invent missing facts, send emails or submit applications.

## Project layout
- `app.py`, `ui/`: Streamlit dashboard.
- `uniscout/cli.py`, `crawler.py`, `storage.py`, `extract.py`: crawler and CLI.
- `uniscout/agent_cli.py`, `services/agentic_service.py`: agentic research.
- `uniscout/llm/nvidia_client.py`: NVIDIA-hosted LLM client.
- `uniscout/browser/`: Obscura CDP client.
- `uniscout/integrations/`: Notion sync.
- `data/`: local database and snapshots (created at runtime).
