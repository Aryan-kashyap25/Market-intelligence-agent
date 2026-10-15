# Signal | Agentic Market Research Squad

Signal is a React and Vite dashboard for market research and competitor comparisons. FastAPI runs a checkpointed LangGraph workflow, combines Serper results with optional document uploads, generates evidence-backed reports through OpenRouter, and keeps report history in Supabase and local SQLite.

## Run locally on Windows

You need Python 3.13, Node.js with npm, and API keys from [OpenRouter](https://openrouter.ai/keys) and [Serper](https://serper.dev/). Use a Supabase project if you want report history to survive backend restarts.

### 1. Set up the project

Run these commands from the repository root, the folder containing `requirements.txt`. If `.venv313` already exists, skip the first command.

```powershell
python -m venv .venv313
.\.venv313\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend install
```

For HTML-to-PDF export, Playwright can use the installed Edge or Chrome browser on Windows. If neither browser is installed, run `.\.venv313\Scripts\python.exe -m playwright install chromium`.

### 2. Configure the root `.env`

Both servers read the same `.env` in the project root. Fill in the values for your account.

```dotenv
OPENROUTER_API_KEY=
SERPER_API_KEY=
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
VITE_API_BASE_URL=http://127.0.0.1:8001
```

For persistent reports, run [`database/schema.sql`](database/schema.sql) in the Supabase SQL Editor. Set `SUPABASE_URL` to the project base URL, such as `https://your-project.supabase.co`. Keep the service-role key in the root `.env` alongside the other backend keys.

### 3. Start both servers

**Terminal 1 — Backend**

```powershell
.\.venv313\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

**Terminal 2 — Frontend**

Run this from the repository root too.

```powershell
npm.cmd --prefix frontend run dev -- --strictPort
```

Open the [dashboard](http://127.0.0.1:5173). The [API documentation](http://127.0.0.1:8001/docs) is available while the backend is running.

## Research workflow

```mermaid
flowchart LR
    Topic[Enter a topic or companies] --> Scope[Clarify a broad request]
    Scope --> Cache{Recent matching report?}
    Cache -->|Yes| Library[Report library]
    Cache -->|No| Search[Discover candidate sources]
    Search --> Approval[Approve sources and add URLs]
    Approval --> Collect[Read web sources and uploaded documents]
    Collect --> Analyze[Analyst combines evidence]
    Analyze --> Review[Reviewer checks agreement and freshness]
    Review --> Write[Writer creates the cited report]
    Write --> Library
    Library --> Download[Export HTML, PDF, Markdown or brief]
    Library --> Question[Ask a question about the report]
    Question --> Retrieve[Retrieve relevant report passages]
    Retrieve --> Answer[Return an answer with citations]
    Library --> Watch[Schedule a watch on approved sources]
```

1. Enter a topic or select **Compare companies** and enter two or three names. You can attach up to four PDF, PPTX, or UTF-8 CSV files (8 MB each). PDF extraction needs selectable text. Use non-confidential material with the default free OpenRouter models, which receive relevant document excerpts.
2. Answer the clarification questions when prompted. Then approve discovered URLs and add any public sources you want included. **Pause** holds a running job at its next checkpoint. Editing the topic before **Resume** starts a new research revision.
3. Open the report to see inline source links, evidence confidence badges, and, for comparison runs, the side-by-side **Battlecard**. Sourced charts appear when the review finds comparable numerical values. **Ask report** links answers to their supporting sections or source URLs.
4. Use **Export** for HTML, PDF, full Markdown, or a Markdown executive brief. **Share** copies a dashboard link that works for people who can access the same app. An HTML export is a standalone copy.
5. Use **Schedule** to monitor the approved public URLs from a web-only report. Daily, weekly, and 30-day watches run while the backend is up and show changes to reviewed claims in the Watchlist. Each run uses the previous report as its baseline.

### Storage, confidence, and model routing

- Matching requests can reuse a report for 24 hours. Turn on **Refresh sources** to bypass the cache. Human-approval checkpoints, cached reports, and watch schedules live under the ignored `.signal/` directory. A job waiting for clarification or approval can be restored after a backend restart. An active external request is process-local.
- **High** requires agreement from at least two distinct source hosts with publication dates within the last year. **Medium** means there is supporting evidence with less corroboration or uncertain dates. **Low** flags conflicting, stale, or missing evidence. These labels describe the cited evidence.
- The Analyst and Reviewer use `nvidia/nemotron-3-super-120b-a12b:free` by default. Set `OPENROUTER_REASONING_MODEL` to override it. The Writer and report Q&A use `nvidia/nemotron-3.5-lightning:free`. Both routes keep a free fallback chain by default.
- To enable RSS discovery, set `RESEARCH_RSS_FEEDS` to comma-separated public feed URLs. To add a forum or domain API, implement the `SourceConnector.discover(query)` interface in [`backend/research_sources.py`](backend/research_sources.py) and add it to the graph's connector list.
- SQLite and the watch loop are designed for a single local backend worker.

## Troubleshooting

- **Port 8001 is in use or Windows shows `WinError 10013`**. Open the [API health endpoint](http://127.0.0.1:8001/). A response with `"status":"ok"` means the backend is already running. To restart a server launched from your terminal, press `Ctrl+C` there before running the start command again.
- **The app reports missing keys**. Save the keys in the root `.env` and restart the backend. Restart the frontend after editing `VITE_API_BASE_URL`.
- **Report history is unavailable**. Check the Supabase project URL and service-role key, then confirm that `public.reports` exists.

## License

MIT
