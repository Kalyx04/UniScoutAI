# UniScout AI - Agent Context and Project Guide

> **Purpose:** Portable project context for any AI agent or developer
> working on UniScout AI. Read this file before proposing changes or
> executing commands.
>
> **Last updated:** 11 December 2026 (NVIDIA migration)\
> **Project stage:** Working local prototype, progressing from
> single-page research to reliable multi-country discovery.

## 1. Project overview

**UniScout AI** is a local-first research assistant for discovering,
evaluating, and tracking English-taught Master's programmes for an
Indian applicant targeting **Fall 2027**.

Initial target countries: - Poland - Netherlands - France - United
Kingdom

The system should discover universities and programmes, retrieve
official programme information, extract structured details, attach
evidence to every extracted field, validate those details, store them
locally, and synchronise approved records to Notion.

It must not invent missing facts, treat discovery leads as verified
universities, or mark unsupported fields as verified.

### Current applicant research profile

  -----------------------------------------------------------------------
  Attribute                           Current value
  ----------------------------------- -----------------------------------
  Applicant context                   India

  Target intake                       Fall 2027

  Target countries                    Poland, Netherlands, France, UK

  Degree                              Master's

  Academic background                 BTech Computer Engineering

  CGPA                                8.65

  GRE                                 302

  Preferred language                  English-taught

  Subject interests                   Computer Science, AI, Data Science,
                                      Machine Learning, Software
                                      Engineering, Computer Vision,
                                      Cybersecurity, Robotics

  Tuition budget                      Not yet specified

  IELTS/TOEFL scores                  Not yet specified
  -----------------------------------------------------------------------

Do not assume missing applicant details. Confirm them with the user when
they materially affect research.

## 2. Product goals

1.  Discover relevant universities and Master's programmes in the four
    target countries.
2.  Prefer official university pages and official national study
    portals.
3.  Retrieve permitted pages, including JavaScript-rendered content
    where necessary.
4.  Extract programme details into a stable schema.
5.  Preserve evidence for every extracted value: source URL, exact
    supporting quote, retrieval timestamp, and confidence.
6.  Validate deterministically. The LLM proposes facts; Python
    validation decides whether evidence is acceptable.
7.  Classify records as verified, needs review, not found, or another
    explicit unresolved state.
8.  Store records in SQLite as the system of record.
9.  Present findings and review workflows in Streamlit.
10. Synchronise to Notion automatically for genuinely verified records;
    uncertain records require manual approval.
11. Later, support university enquiry email drafting and reply
    summarisation, with user approval before sending.

### Constraints and non-goals

-   Prefer free and local tools. Ask before adding paid services.
-   Do not bypass robots.txt, access controls, paywalls, CAPTCHAs, or
    anti-bot protections.
-   Do not claim a university, programme, deadline, fee, or requirement
    is verified based only on an LLM assertion.
-   Do not silently overwrite or rebuild the existing database.
-   Do not send emails, submit applications, or make external
    commitments without explicit user approval.

## 3. Agreed architecture

``` text
                 Streamlit Dashboard
                         |
                  Research Orchestrator
                         |
          +--------------+---------------+
          |                              |
   Nemotron (NVIDIA-hosted API)     Obscura Browser
   reasoning /                     self-hosted browser
   extraction / classification    retrieval / rendered text
          |                              |
          +--------------+---------------+
                         |
                Evidence & Validation
                deterministic Python
                         |
              +----------+----------+
              |                     |
          SQLite DB              Notion
       local system of       research workspace
          record             approved sync only
```

### Decisions already made

  -----------------------------------------------------------------------
  Area                                Decision
  ----------------------------------- -----------------------------------
  LLM                                 NVIDIA Nemotron via NVIDIA-hosted
                                      OpenAI-compatible API
                                      (changed from local Ollama on
                                      11 Dec 2026)

  Nemotron deployment                 Hosted (key in `.env`:
                                      `NVIDIA_KEY`, `NVIDIA_MODEL`)

  Browser                             Obscura, self-hosted

  Browser connection                  Chromium CDP, configured as
                                      `http://127.0.0.1:9222`

  UI                                  Streamlit

  Database                            SQLite

  Notion                              Automatic for verified records;
                                      manual approval for uncertain
                                      records

  Canonical source of truth           SQLite

  Robots policy                       Fail closed if permission cannot be
                                      established

  Initial confidence threshold        `0.85`

  Applicant target                    Fall 2027
  -----------------------------------------------------------------------

### Component responsibilities

-   **Nemotron:** plans, classifies, extracts, and interprets page
    content. It is not the final authority on verification.
-   **Obscura:** retrieves permitted web content, including rendered
    pages. No stealth or evasion.
-   **Python validation:** checks structure, evidence, confidence, and
    policy rules. It determines record status.
-   **SQLite:** canonical local persistence.
-   **Notion:** research workspace, not the canonical database.
-   **Streamlit:** dashboard and human review interface.

## 4. Technology stack

  --------------------------------------------------------------------------
  Layer                   Technology                Status / role
  ----------------------- ------------------------- ------------------------
  Language                Python                    Main application
                                                    language

  Environment             Windows, PowerShell,      User development
                          `.venv`                   environment

  Python version          Python 3.14 path observed Check package
                                                    compatibility

  LLM runtime             NVIDIA hosted API         `https://integrate.api.nvidia.com/v1`

  Model                   `nvidia/nemotron-3-ultra-550b-a55b`
                                                    From `NVIDIA_MODEL`; live
                                                    call verified

  Browser                 Obscura                   Installed; server
                                                    reported running

  Browser protocol        Chromium CDP              Configured at
                                                    `127.0.0.1:9222`

  Browser automation      Playwright 1.66.0         Installed in project
                                                    virtual environment

  HTTP client             `requests`                NVIDIA API calls and
                                                    legacy retrieval

  HTML parsing            Requests / BeautifulSoup  Legacy discovery crawler

  UI                      Streamlit                 Dashboard downloaded and
                                                    executed

  Database                SQLite                    Existing database
                                                    preserved; agentic
                                                    tables added

  Configuration           YAML + environment        `config/agentic.yaml`,
                          variables                 `.env` pattern

  Notion                  Notion REST API           Client and queue
                                                    scaffolded; credentials
                                                    not configured
  --------------------------------------------------------------------------

Do not confuse installed, implemented, tested, and planned features.

## 5. Environment and project layout

Known project path:

``` text
C:\Projects\UniSearch\UniScout-AI
```

PowerShell activation:

``` powershell
.\.venv\Scripts\Activate.ps1
```

Representative layout based on files introduced or discussed. Inspect
the actual working tree before assuming every file exists:

``` text
UniScout-AI/
├── .venv/
├── config/
│   ├── profile.yaml
│   ├── sources.yaml
│   └── agentic.yaml
├── data/
│   ├── uniscout.db
│   └── debug_last_model_response.txt
├── uniscout/
│   ├── storage.py
│   ├── discovery.py
│   ├── extract.py
│   ├── crawler.py
│   ├── cli.py
│   ├── agent_cli.py
│   ├── core/
│   │   ├── agentic_db.py
│   │   ├── config.py
│   │   ├── database.py
│   │   └── settings.py
│   ├── llm/nvidia_client.py
│   ├── browser/obscura_client.py
│   ├── agents/prompts.py
│   ├── validation/evidence.py
│   ├── services/
│   │   ├── agentic_service.py
│   │   └── dashboard_data.py
│   ├── integrations/notion/
│   │   ├── client.py
│   │   └── queue.py
│   └── ui/agentic_research.py
├── ui/
│   ├── dashboard.py
│   ├── universities.py
│   ├── programmes.py
│   ├── shortlist.py
│   ├── crawl_manager.py
│   └── settings.py
├── app.py
├── requirements.txt
(requirements-agentic.txt does not exist; use requirements.txt)
```

The original v0.2 source and later dashboard/agentic additions may not
all be merged in exactly this layout. Inspect the repository.

## 6. Current implementation status

### 6.1 Legacy discovery and storage (v0.2)

Previously implemented: - Requests / BeautifulSoup crawler and discovery
pipeline. - YAML applicant profile and source configuration. - SQLite
tables: `pages`, `universities`, `course_candidates`, `crawl_runs`. -
CLI commands previously used:

``` powershell
python -m uniscout.cli init
python -m uniscout.cli crawl --max-pages 30 --max-universities 8
python -m uniscout.cli universities
python -m uniscout.cli candidates
python -m uniscout.cli report
```

Known limitations: - Heuristic discovery produced false positives,
including non-university pages, scholarship pages, social media, and
undergraduate UCAS pages. - A global maximum combined with alphabetical
ordering caused an earlier crawl to focus on France rather than
distribute work across countries. - Requests/BeautifulSoup struggles
with JavaScript-heavy pages and dynamic catalogues. - StudyFinder /
official Poland study portal and Study in NL should receive dedicated
adapters. - UCAS should not be the sole primary source for UK
postgraduate discovery. - Discovery leads must be distinguished from
verified universities and programmes.

Earlier test counts (220 fetched pages, 124 raw detections, 144
cumulative university records, 135 candidates) are historical only,
include false positives, and may no longer reflect the database.

### 6.2 Streamlit dashboard

The user has downloaded and executed the Streamlit dashboard.

Dashboard modules previously supplied: - Overview - Universities -
Programmes - Shortlist - Crawl manager - Settings

The dashboard launch has been reported by the user. Do not assume every
page, control, query, or crawl action has been acceptance-tested.

Known caution: - The earlier Crawl Manager UI may display a `--delay`
CLI option that the legacy CLI may not support. Inspect
`uniscout/cli.py` and correct any mismatch. - Dashboard database code
was designed around additive migrations. Check the actual schema before
changing queries. - A robust background job runner and live progress
reporting remain future work.

### 6.3 Agentic research pipeline

Components created: - NVIDIA-hosted LLM client (`nvidia_client.py`; replaced the Ollama client). - Obscura CDP browser
client. - Extraction and planner prompts. - Structured extraction
schema. - Evidence validation module. - Single-page research service. -
Agentic SQLite tables. - Notion API client and sync queue scaffold. -
Agent CLI (`init`, `doctor`, `research-page`). - Optional Streamlit
agentic research UI module.

The agentic tables are intended to be additive. Preserve legacy v0.2
tables.

### 6.4 Successful end-to-end single-page test

**Successful test on 11 December 2026.**

Official target page:

``` text
https://www.utwente.nl/en/education/master/programmes/computer-science/
```

Command:

``` powershell
python -m uniscout.agent_cli research-page `
  --url "https://www.utwente.nl/en/education/master/programmes/computer-science/" `
  --country "Netherlands" `
  --instructions "Extract programme name, degree, duration, language, admission requirements, Fall 2027 deadlines, tuition fees, required documents and official application URL. Include exact evidence quotes. Do not guess missing information."
```

Observed: - Obscura retrieved the page (`HTTP 200`). - Nemotron returned
a complete structured response. - Ollama metadata: `done: True`,
`done_reason: stop`, `requested_num_ctx: 8192`,
`requested_num_predict: 4096`. - Extraction: - Programme: Computer
Science - Institution: University of Twente - Degree: MSc - Subject:
Computer Science - Language: English - Duration: 2 years - Intake dates:
1 February 2027 and 1 September 2027 - Double-degree note for Cyber
Security or Data Science & Technology via the EIT Digital Master's
Double Degree option - Tuition, deadline, entry requirements, required
documents, and application URL were not reliably established from this
page extraction. - Validation returned `valid: true`, but
`overall_status: needs_review`.

This proves a working **single-page retrieval and extraction path**, not
production readiness, multi-country discovery, or live Notion sync.

## 7. Current configuration

The reported `config/agentic.yaml` was approximately:

``` yaml
llm:
  provider: nvidia
  base_url: https://integrate.api.nvidia.com/v1
  model: "nvidia/nemotron-3-ultra-550b-a55b"   # NVIDIA_MODEL in .env overrides
  timeout_seconds: 180
  temperature: 0.1
  max_tokens: 4096

browser:
  provider: obscura_cdp
  cdp_url: http://127.0.0.1:9222
  timeout_ms: 30000
  max_text_chars: 30000
  user_agent: "UniScoutAIResearchBot/0.3 (educational programme research)"

research:
  minimum_confidence_for_verified: 0.85
  max_pages_per_task: 5
  delay_seconds: 2
  require_robots_allowed: true

notion:
  enabled: false
  api_base: https://api.notion.com/v1
  api_version: "2022-06-28"
  database_id_env: NOTION_DATABASE_ID
  api_key_env: NOTION_API_KEY
  auto_sync_verified: true
  approval_required_for_uncertain: true
```

`NvidiaClient` (`uniscout/llm/nvidia_client.py`) posts to
`/chat/completions` with `temperature`, `top_p=0.95`, `max_tokens=4096`
and `chat_template_kwargs.enable_thinking=False`. JSON output uses
`response_format: json_object`; the extraction schema is appended to the
system prompt (the hosted API has no Ollama-style `format` schema).
`NVIDIA_KEY` and `NVIDIA_MODEL` are read from the environment or `.env`.
The YAML `max_tokens` and `temperature` are not yet all passed by every
caller; check `agentic_service.py` before claiming YAML controls them.
Never log or commit the API key.

Notion is **not configured** based on the last reported doctor check.
The client and queue are scaffolding, not a completed live integration.

## 8. Known defects and immediate priorities

### Priority 0: Make evidence trustworthy

A critical semantic weakness was observed in the successful Twente
test: - The model returned string values such as `"null"` for missing
tuition, fee currency, deadline, and required documents. - Some received
confidence `1.0` and were marked `verified`. - This is incorrect.
Missing values are not verified facts.

Required fixes: 1. Normalise JSON `null`, empty strings, `"null"`,
`"N/A"`, `"not found"`, and equivalent placeholders to a true missing
state. 2. Add explicit field states, such as `verified`, `needs_review`,
`not_found`, and `not_applicable`. 3. Never mark a missing value as
verified. 4. Verify every evidence quote against the retrieved source
text, using appropriate whitespace and Unicode normalisation. 5. If a
quote cannot be found in source text, mark the field `needs_review` or
invalid. 6. Keep model confidence separate from evidence validity. High
confidence is not proof. 7. Store source URL and retrieval timestamp
with each evidence item. 8. Require official-source provenance for fees,
deadlines, entry requirements, and application links. 9. Add automated
tests for missing values, malformed evidence, quote mismatch, low
confidence, and successful verification.

### Priority 1: Improve extraction and source coverage

-   Do not ask the model to infer missing values.
-   Separate programme-page facts from university-wide admissions facts.
-   Follow official links for admissions, fees, deadlines, and required
    documents when the programme page lacks them.
-   Preserve provenance per page. A value from a second page must cite
    that second page.
-   Do not assume current intake dates apply to Fall 2027 unless the
    source supports it.
-   Do not treat generic "Start application" text as a verified
    application URL. Capture and validate the actual destination URL.

### Priority 2: Improve discovery reliability

-   Implement country-balanced round-robin discovery.
-   Separate discovery leads, universities, programme candidates, and
    verified programmes.
-   Add dedicated adapters for official national study directories,
    including Poland's StudyFinder / official national portal and Study
    in NL.
-   Identify strong official sources for France and UK postgraduate
    programmes.
-   Do not rely solely on UCAS for UK postgraduate discovery.
-   Add deduplication and canonical URL/domain handling.
-   Retain source-specific rate limits and fail-closed robots policy.

### Priority 3: Workflow and user experience

-   Integrate agentic research into Streamlit.
-   Add task state, progress, error visibility, retry controls, and
    logs.
-   Add a human review screen for uncertain evidence.
-   Enable safe Notion sync only after validation and approval rules are
    enforced.
-   Add a proper background job mechanism before long-running research
    is launched from the dashboard.
-   Ensure dashboard crawl controls match actual CLI capabilities.

### Priority 4: Email workflow (later)

-   Draft university enquiry emails using the approved applicant
    profile.
-   Require explicit user approval before sending.
-   Track recipients, sent messages, replies, and source references.
-   Summarise replies while preserving original email references.
-   Do not send application documents or sensitive information without
    explicit approval.

## 9. Data model and lifecycle principles

Legacy tables: - `pages` - `universities` - `course_candidates` -
`crawl_runs`

Agentic tables previously created: - `agent_tasks` -
`research_evidence` - `notion_sync_queue` - `agent_runs`

Dashboard work also introduced or planned additive fields and a
shortlist table. Inspect the actual schema before writing migrations or
queries.

Intended lifecycle:

``` text
Discovered lead
     |
     v
Candidate university / programme
     |
     v
Official source retrieved
     |
     v
Structured extraction
     |
     v
Evidence validation
     |
     +---- incomplete / uncertain ---> Needs human review
     |
     +---- evidence sufficient ------> Verified
                                           |
                                +----------+----------+
                                |                     |
                           SQLite saved         Notion auto-sync
```

Data integrity rules: - SQLite is canonical. - Use additive migrations
only unless the user explicitly authorises destructive changes. - Back
up the database before migrations. - Record `retrieved_at`,
`source_url`, `source_host`, and extraction/model metadata. - Keep
model-generated values separate from deterministic validation
outcomes. - Use stable identifiers; do not merge programmes solely
because titles look similar. - Preserve historical evidence when pages
change. Add observations rather than silently erasing old evidence.

## 10. Research and compliance rules

1.  Official sources first: university programme pages, admissions
    pages, and official national portals.
2.  If robots permission is denied or cannot be established, do not
    crawl the page.
3.  No stealth browser plugins, proxy rotation, CAPTCHA solving,
    fingerprint spoofing, or anti-bot bypass.
4.  Respect site terms and rate limits. Stop if a site requests that
    automated access cease.
5.  Missing means missing. Never fill gaps with guesses.
6.  Each material field needs a source URL and exact supporting quote.
7.  Verify quotes against retrieved source text before marking a field
    verified.
8.  Distinguish university-wide facts from programme-specific facts.
9.  Deadlines, fees, and intake availability are time-sensitive. Record
    retrieval date and academic cycle.
10. Uncertain records require human review before Notion sync.
11. Never send emails or submit forms without explicit user
    authorisation.
12. Use only necessary applicant details; do not expose credentials or
    secrets in logs.

## 11. Useful commands

Run from the project root with `.venv` active.

Environment checks:

``` powershell
python --version
python -m pip show playwright
# (Ollama no longer used)
```

Agentic health check:

``` powershell
python -m uniscout.agent_cli doctor
```

`doctor` now lists NVIDIA models and checks the configured one. Run it
once to confirm; earlier healthy checks were against Ollama. Notion was
not configured.

Initialise agentic tables:

``` powershell
python -m uniscout.agent_cli init
```

Single-page research test:

``` powershell
python -m uniscout.agent_cli research-page `
  --url "https://www.utwente.nl/en/education/master/programmes/computer-science/" `
  --country "Netherlands" `
  --instructions "Extract programme name, degree, duration, language, admission requirements, Fall 2027 deadlines, tuition fees, required documents and official application URL. Include exact evidence quotes. Do not guess missing information."
```

Syntax check example:

``` powershell
python -m py_compile .\uniscout\llm\nvidia_client.py
```

Legacy CLI commands previously used:

``` powershell
python -m uniscout.cli init
python -m uniscout.cli crawl --max-pages 30 --max-universities 8
python -m uniscout.cli universities
python -m uniscout.cli candidates
python -m uniscout.cli report
```

`--delay` is now supported by `uniscout/cli.py` (verified in code).

Dashboard launch from project root:

``` powershell
python -m streamlit run app.py
```

Check actual `app.py` if the entry point has changed.

## 12. Debugging history

### Nemotron JSON truncation

Initial attempts ended mid-JSON. Metadata showed `done_reason: length`,
prompt token count around 2,760, and roughly 1,300 generated tokens. The
Ollama client was updated to send `num_ctx=8192` and `num_predict=4096`.
(Historical: the project now uses the NVIDIA API with `max_tokens`; check
`finish_reason` instead of `done_reason`.)

After the change, the Twente test completed with: -
`done_reason: stop` - `prompt_eval_count: 2760` - `eval_count: 1759` -
Valid structured extraction.

Inspect `done_reason`, `prompt_eval_count`, and `eval_count` before
changing prompts or parsers. Not every JSON error is a parser defect.

### Migration to NVIDIA-hosted LLM (11 Dec 2026)

Ollama was removed. `ollama_client.py` was replaced by `nvidia_client.py`;
`agentic_service.py`, `agent_cli.py`, `ui/agentic_research.py` and
`config/agentic.yaml` were updated. One live chat call succeeded. The full
Twente `research-page` run has **not** been re-run on the new model, so
extraction quality and JSON validity are unverified.

### Obscura frame extraction

The first browser implementation used
`page.locator("body").inner_text()` and hit a Playwright strict-mode
error because multiple body elements were found across frames. It was
changed to iterate through `page.frames` and use:

``` python
frame.locator("body").first.inner_text(...)
```

### Windows curses import

A temporary edit accidentally introduced:

``` python
from curses import raw
```

This failed on Windows with
`ModuleNotFoundError: No module named '_curses'`. The import was
removed. `raw` is a local string variable returned by the model client
and does not need importing.

### Debug output

The extraction service writes the latest raw model response and
diagnostics to:

``` text
data/debug_last_model_response.txt
```

Treat it as potentially sensitive. Do not commit it or expose secrets
from it.

## 13. Working agreement for future agents

### Code changes

-   When changing an existing file, provide the **complete replacement
    file**, not snippets, unless the user asks for a patch.
-   Keep files separate. Do not package code into ZIP files unless
    requested.
-   Give copy/paste-ready PowerShell commands.
-   Make one focused change at a time and ask the user to run a clear
    test.
-   Before editing, inspect the current version if it may have changed.
-   Preserve existing functionality and imports.
-   Run syntax checks and focused smoke tests.
-   Do not claim code was tested if it was only drafted.
-   Do not assume a file or feature exists because it appears in this
    guide. Verify the working tree.

### Communication

-   Use clear, practical Indian English.
-   Explain why a change is needed, then give exact steps.
-   Keep debugging focused. Ask for one useful output at a time.
-   Clearly label implemented, tested, planned, and unverified items.
-   Avoid bundling unrelated tasks.

### Architecture

-   Preserve the local-first architecture unless the user approves a
    change.
-   Ask before adding paid services or changing deployment approach.
-   Prefer simple, maintainable components over unnecessary agent
    frameworks.
-   Keep LLM reasoning separate from deterministic validation.
-   Prioritise traceability and reliability before scaling discovery.

## 13a. Staged pipeline (12 Dec 2026)

Implemented and smoke-tested (Twente, stages A+B) in `uniscout/pipeline/`:
`runner.py` (worker process, `python -m uniscout.pipeline.runner JOB_ID`),
`jobs.py` (job/event tables, subprocess launch, cancel, stale detection),
`links.py` (Stage B link scoring), `merge.py` (best evidence per field into
`programme_records`), `notion_stage.py` (Stage C). Dashboard page
`ui/pipeline.py` ("Research Pipeline") shows live stage status, progress and
log. Milestone A is done in `validation/evidence.py` (placeholder
normalisation, quote-in-source check, verified/needs_review/not_found,
`tests/test_evidence.py`). The legacy crawl page was removed from the
dashboard; legacy modules and CLI remain. Policy change: explicit robots
Disallow is still honoured, but a missing/unreachable robots.txt is allowed
(`research.robots_unreachable_policy`), low-confidence/indirect values are
kept as `needs_review`, and an HTTP fallback is used if Obscura is down.
Notion Stage C is untested against a real workspace.

Update 12 Dec 2026 (country-wise flow): Stage D (`pipeline/discover.py`)
crawls with the legacy `PoliteCrawler` (now best-first and treating an
unknown robots.txt as allowed), stores pages in SQLite, LLM-triages stored
pages into `url_queue`; Stage A picks URLs from that queue. Seeds for four
countries were added to `config/sources.yaml` from general knowledge and
should be verified. Notion: key valid; `NOTION_DATABASE_ID` was missing, so
Stage C has not pushed a real page yet. `integrations/notion/setup.py`
checks the connection, creates the database and maps fields to columns.

## 13b. Next steps (as of 11 Dec 2026; A and dashboard items now done, see 13a)

1. **Re-run the Twente test** on the NVIDIA model and inspect
   `data/debug_last_model_response.txt`. Confirm JSON parses and
   `finish_reason` is `stop`.
2. **Milestone A (not started in code):** `validation/evidence.py` is
   43 lines; it has no null/placeholder normalisation, no `not_found`
   state and no check of quotes against source text. Fix this first.
3. Add tests in `tests/` for validation rules (none exist yet).
4. Rotate the NVIDIA API key (it was pasted in chat and is in
   `agetns_config.py`); delete that file.
5. Milestone B: follow admissions/fees links, per-page provenance.
6. Milestone C: country-balanced discovery and national portal adapters.
7. Milestone D: Notion credentials, review UI, background jobs.

## 13c. University directory (12 Dec 2026)

Architecture change requested by the user: collect as many universities as
possible into Notion, then match them to the profile with Claude or ChatGPT
connected to that database. Default dashboard mode "University directory":

-   `pipeline/directory.py`: list from the ROR registry download (cached in
    `data/cache/`; the ROR search API's paging skips entries), then a parallel,
    robots-respecting keyword scan of each site. No LLM calls.
-   `integrations/notion/universities.py`: database "UniScout Universities"
    (`NOTION_UNIVERSITIES_DB_ID`), one row per university, no approval step.
    Every university is kept; `Result` says what was found.
-   Results are leads, not verified facts. "Nothing found" does not prove a
    university lacks computing courses.
-   Master's pages found are queued for the older "Deep programme research"
    mode (run it with Discover unchecked).
-   Tested on a sample of Polish universities only.

## 14. Suggested milestone plan

### Milestone A - Trustworthy evidence

-   [ ] Normalise missing values (`null`, `"null"`, blank, `N/A`).
-   [ ] Add `not_found` / `not_applicable` states.
-   [ ] Check evidence quotes against retrieved source text.
-   [ ] Attach source URL and retrieval timestamp per evidence item.
-   [ ] Add automated tests for validation rules.
-   [ ] Re-run Twente test and confirm missing values are not verified.

### Milestone B - Programme research

-   [ ] Follow official links for admissions, fees, deadlines, and
    documents.
-   [ ] Preserve evidence provenance per page.
-   [ ] Distinguish programme-level and university-level requirements.
-   [ ] Check academic-cycle applicability for Fall 2027.
-   [ ] Test at least one programme per target country.

### Milestone C - Reliable discovery

-   [ ] Country-balanced source selection.
-   [ ] Official national portal adapters.
-   [ ] University and programme deduplication.
-   [ ] Discovery lead vs verified record statuses.
-   [ ] Rate-limit and robots compliance tests.

### Milestone D - Dashboard and Notion

-   [ ] Confirm dashboard pages and queries against the actual database.
-   [x] CLI/UI `--delay` mismatch: `--delay` exists in the CLI (re-verify in UI).
-   [ ] Add agentic task launch and progress view.
-   [ ] Add evidence review and approval UI.
-   [ ] Configure Notion credentials securely.
-   [ ] Test auto-sync only for genuinely verified records.
-   [ ] Test manual approval for uncertain records.

### Milestone E - Communication assistant

-   [ ] Create enquiry email drafts from verified information gaps.
-   [ ] Let the user review recipients and content.
-   [ ] Send only after explicit confirmation.
-   [ ] Track and summarise university replies.

## 15. Instructions to the next AI agent

Before doing any work:

1.  Read this `Agent.md` completely.
2.  Ask for current repository state only when the task depends on
    implementation details not described here.
3.  Treat the Twente run as proof of a working single-page
    retrieval-and-extraction path, not production readiness.
4.  Start with **Milestone A: evidence correctness**, unless the user
    sets another priority.
5.  Inspect these files and the actual SQLite schema before changing
    validation:
    -   `uniscout/validation/evidence.py`
    -   `uniscout/services/agentic_service.py`
    -   `uniscout/agents/prompts.py`
    -   `uniscout/core/agentic_db.py`
6.  Preserve the existing database and use additive migrations only.
7.  Never mark a missing value as verified.
8.  Never claim an evidence quote is valid without checking it against
    retrieved source text.
9.  Provide complete replacement files and one focused test at a time.
10. Report what changed, what was tested, and what remains unverified.

**Immediate engineering objective:** Make the evidence and verification
layer trustworthy before scaling UniScout AI across countries and
programmes.
