from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from httpx import ConnectError
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field, ValidationError
from typing import Literal
from typing import Dict, Any
import logging
import asyncio
import hashlib
import re
import time
from contextlib import asynccontextmanager

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db import save_report, get_all_reports, get_report
from backend.pdf_generator import render_report_pdf
from backend.report_answers import answer_from_report
from backend.report_exports import html_pdf, report_html, report_markdown
from backend.research_graph import chart_metrics, execute_graph, source_registry
from backend.research_jobs import ResearchJob, TopicChanged
from backend.research_sources import MAX_UPLOAD, document_segments, normalize_url
from backend import research_store
from backend.research_pipeline import run_market_research, PipelineError
from backend.config import OPENROUTER_API_KEY, SERPER_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(watch_loop()) if OPENROUTER_API_KEY else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="Agentic Market Research Squad", lifespan=lifespan)

logger = logging.getLogger("market-research-api")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

# Add CORS Middleware to allow requests from the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", 
                   "http://localhost:5174", 
                   "http://127.0.0.1:5173", 
                   "http://127.0.0.1:5174", 
                   "https://market-intelligence-agent-ui.onrender.com"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ResearchRequest(BaseModel):
    topic: str = Field(max_length=300)


class GraphRequest(ResearchRequest):
    companies: list[str] = Field(default_factory=list, max_length=3)
    urls: list[str] = Field(default_factory=list, max_length=6)
    refresh: bool = False


class ResearchAction(BaseModel):
    action: Literal["pause", "resume", "clarify", "approve"]
    topic: str | None = Field(default=None, max_length=300)
    answers: dict[str, str] = Field(default_factory=dict, max_length=3)
    selected_urls: list[str] = Field(default_factory=list, max_length=12)
    custom_urls: list[str] = Field(default_factory=list, max_length=6)


class WatchRequest(BaseModel):
    report_id: str
    hours: int = Field(default=168, ge=24, le=720)


class ReportQuestion(BaseModel):
    question: str = Field(max_length=800)
    previous_question: str = Field(default="", max_length=800)

import uuid
from datetime import UTC, datetime

temporary_reports: list[Dict[str, Any]] = []
research_jobs: dict[str, ResearchJob] = {}
research_tasks: set[asyncio.Task] = set()

MOCK_REPORTS = [
    {
        "id": "mock-123",
        "topic": "Mock Report (No API Keys Found)",
        "report_content": "# Mock Market Report\n\nThis is a mock report generated because no API keys were found in the `.env` file.\n\n## Executive Summary\nThe market is experiencing significant growth.\n\n## SWOT Analysis\n- **Strengths:** Great product.\n- **Weaknesses:** None.\n- **Opportunities:** Global expansion.\n- **Threats:** Competitors.\n\n*Set `OPENROUTER_API_KEY` and `SERPER_API_KEY` in `.env` to generate reports.*",
        "created_at": "2026-03-07T12:00:00Z"
    }
]

def validate_research_topic(topic: str) -> str:
    topic = topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic is required.")

    logger.info("Received /research request. topic=%s", topic)

    if not OPENROUTER_API_KEY or not SERPER_API_KEY:
        raise HTTPException(
            status_code=400,
            detail="Set OPENROUTER_API_KEY and SERPER_API_KEY in the project .env file.",
        )

    return topic


async def persist_research_result(topic: str, pipeline_result: dict) -> dict:
    report_content = pipeline_result["report_content"]
    call_budget = pipeline_result["call_budget"]
    report_record: Dict[str, Any] = {
        "id": f"generated-{uuid.uuid4()}",
        "topic": topic,
        "report_content": report_content,
        "created_at": datetime.now(UTC).isoformat(),
    }

    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        try:
            insert_response = await asyncio.to_thread(save_report, topic, report_content)
            call_budget["supabase_inserts"] += 1
            inserted_rows = getattr(insert_response, "data", None) or []
            if inserted_rows:
                report_record = inserted_rows[0]
        except (ConnectError, APIError) as e:
            if isinstance(e, APIError) and e.code != "PGRST205":
                raise
            logger.warning("Could not save report to Supabase: %s", e)
            storage_issue = "The Supabase reports table is missing" if isinstance(e, APIError) else "Supabase is unreachable"
            report_record["storage_warning"] = f"{storage_issue}. This report is available until the backend restarts."
    else:
        report_record["storage_warning"] = "Supabase is not configured. This report is available until the backend restarts."

    if "storage_warning" in report_record:
        temporary_reports.insert(0, report_record)

    return {
        "status": "success",
        "message": "Research completed successfully.",
        "report": report_record,
        "call_budget": call_budget,
        "sources": pipeline_result["sources"],
    }


@app.post("/research")
async def start_research(request: ResearchRequest):
    """
    Start the lean agentic research pipeline and return the generated report.
    """
    topic = validate_research_topic(request.topic)

    try:
        pipeline_result = await asyncio.to_thread(
            run_market_research,
            topic,
            OPENROUTER_API_KEY,
            SERPER_API_KEY,
            1
        )

        return await persist_research_result(topic, pipeline_result)
    except PipelineError as e:
        logger.exception("Research pipeline failed for topic=%s", topic)
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.exception("Unexpected error in /research for topic=%s", topic)
        raise HTTPException(status_code=500, detail=f"Unexpected failure: {str(e)}")


async def save_graph_report(state: dict) -> dict:
    sources = source_registry(state["sources"])
    result = await persist_research_result(state["topic"], {**state, "sources": [item["url"] for item in sources if item.get("url")]})
    report = result["report"]
    if "storage_warning" in report:
        report["storage_warning"] = "Saved on this server while Supabase is unavailable."
    report.update(
        sources=sources, executive_brief=state["executive_brief"], failed_sources=state["failures"],
        research_scope=state.get("scope", {}), companies=state.get("companies", []), approved_urls=state["approved"],
        claims=[item["claim"] for item in state["review"]["claims"]],
        metrics=chart_metrics(state["review"], sources),
        can_watch=bool(state["approved"] and not state.get("documents")),
    )
    await asyncio.to_thread(research_store.save_local_report, report, state.get("cache_key"))
    return report


async def run_research_job(job: ResearchJob, resume: dict | None = None) -> None:
    while True:
        topic, revision = job.current_topic()
        try:
            result = await asyncio.to_thread(
                execute_graph, f"{job.id}:{revision}", job.inputs, resume,
                openrouter_key=OPENROUTER_API_KEY, serper_key=SERPER_API_KEY,
                checkpoint=lambda stage: job.checkpoint(revision, stage),
            )
            if result.get("__interrupt__"):
                pending = result["__interrupt__"][0].value
                await asyncio.to_thread(research_store.save_pending, job.id, {
                    "topic": topic, "revision": revision, "inputs": job.inputs, "pending": pending, "stage": job.stage,
                })
                await asyncio.to_thread(job.wait_for_input, revision, pending)
                return
            await asyncio.to_thread(job.checkpoint, revision, "saving")
            report = dict(result["cached"], reused=True) if result.get("cached") else await save_graph_report(result)
            job.complete(report)
            return
        except TopicChanged:
            resume = None
            await asyncio.to_thread(research_store.clear_pending, job.id)
            continue
        except Exception as error:
            logger.exception("Research job %s failed", job.id)
            message = str(error) if isinstance(error, PipelineError) else "Research could not finish. Please retry."
            try:
                await asyncio.to_thread(job.fail, revision, message)
                return
            except TopicChanged:
                resume = None
                continue


def normalized_urls(urls: list[str]) -> list[str]:
    try:
        if any(len(url) > 2000 for url in urls):
            raise ValueError("URLs must be 2,000 characters or fewer.")
        return list(dict.fromkeys(normalize_url(url) for url in urls))
    except (ValueError, UnicodeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def launch_job(job: ResearchJob, resume: dict | None = None):
    task = asyncio.create_task(run_research_job(job, resume))
    research_tasks.add(task)
    task.add_done_callback(research_tasks.discard)


def create_job(request: GraphRequest, documents: list[dict] | None = None):
    topic = validate_research_topic(request.topic)
    names = {name.strip().casefold(): name.strip() for name in request.companies if name.strip()}
    if request.companies and (len(names) < 2 or any(len(name) > 100 for name in names.values())):
        raise HTTPException(status_code=422, detail="Enter two or three distinct company names, up to 100 characters each.")
    active = sum(job.status in {"running", "paused", "saving"} for job in research_jobs.values())
    if active >= 4:
        raise HTTPException(status_code=429, detail="Four research runs are already open. Resume or finish one first.")
    if len(research_jobs) >= 100:
        oldest = next((key for key, job in research_jobs.items() if job.status in {"completed", "failed", "waiting"}), None)
        if oldest:
            del research_jobs[oldest]

    job = ResearchJob(topic, {
        "topic": topic, "companies": list(names.values()), "urls": normalized_urls(request.urls),
        "documents": documents or [], "refresh": request.refresh,
    })
    research_jobs[job.id] = job
    launch_job(job)
    return job.snapshot()


@app.post("/research/jobs", status_code=202)
async def create_research_job(request: GraphRequest):
    return create_job(request)


@app.post("/research/jobs/with-documents", status_code=202)
async def create_document_job(request: str = Form(), files: list[UploadFile] = File()):
    if not 1 <= len(files) <= 4:
        raise HTTPException(status_code=422, detail="Upload between one and four documents.")
    try:
        spec = GraphRequest.model_validate_json(request)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail="Invalid research request.") from error
    documents = []
    for file in files:
        title = (file.filename or "Document").replace("\\", "/").split("/")[-1][:180]
        try:
            contents = await file.read(MAX_UPLOAD + 1)
            sections = await asyncio.to_thread(document_segments, title, contents)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=f"{title}: {error}") from error
        except Exception as error:
            raise HTTPException(status_code=422, detail=f"{title}: Could not read the document.") from error
        finally:
            await file.close()
        documents.append({"title": title, "digest": hashlib.sha256(contents).hexdigest(), "segments": sections})
    return create_job(spec, documents)


async def find_job(job_id: str) -> ResearchJob:
    job = research_jobs.get(job_id)
    if job is None:
        saved = await asyncio.to_thread(research_store.load_pending, job_id)
        job = research_jobs.get(job_id)
        if saved and job is None:
            job = ResearchJob(saved["topic"], saved["inputs"])
            job.id, job.stage, job.revision = job_id, saved["stage"], saved["revision"]
            job.status, job.pending = "waiting", saved["pending"]
            research_jobs[job_id] = job
    if job is None:
        raise HTTPException(status_code=404, detail="This research run is no longer available. Start a new one.")
    return job


@app.get("/research/jobs/{job_id}")
async def research_job_status(job_id: str):
    return (await find_job(job_id)).snapshot()


@app.patch("/research/jobs/{job_id}")
async def update_research_job(job_id: str, request: ResearchAction):
    job = await find_job(job_id)
    if request.action == "pause":
        changed = job.pause()
    elif request.action == "resume":
        topic = validate_research_topic(request.topic) if request.topic is not None else None
        changed = job.resume(topic)
    else:
        pending = job.snapshot().get("pending") or {}
        kind = "clarification" if request.action == "clarify" else "approval"
        if pending.get("kind") != kind:
            raise HTTPException(status_code=409, detail="This input has already been submitted or the run has moved on.")
        if kind == "clarification":
            answers = {item["id"]: request.answers.get(item["id"], "").strip() for item in pending["questions"]}
            if any(not value or len(value) > 200 for value in answers.values()):
                raise HTTPException(status_code=422, detail="Answer each question in 200 characters or fewer.")
            payload = {"answers": answers}
        else:
            selected = normalized_urls(request.selected_urls)
            custom = normalized_urls(request.custom_urls)
            allowed = {item["url"] for item in pending["sources"]}
            if set(selected) - allowed or len(set([*selected, *custom])) > 12:
                raise HTTPException(status_code=422, detail="Choose discovered sources and add up to 12 approved URLs in total.")
            if not (selected or custom or pending["documents"]):
                raise HTTPException(status_code=422, detail="Approve at least one source or include a document.")
            payload = {"selected_urls": selected, "custom_urls": custom}
        active = sum(item.status in {"running", "paused", "saving"} for item in research_jobs.values())
        if active >= 4:
            raise HTTPException(status_code=429, detail="Four runs are already active. Finish one first.")
        changed = job.accept_input(kind)
        if changed:
            await asyncio.to_thread(research_store.clear_pending, job.id)
            launch_job(job, payload)
    if not changed:
        raise HTTPException(status_code=409, detail="The run has moved to another stage. Refresh its status and try again.")
    return job.snapshot()


async def find_report(report_id: str) -> dict:
    stored = await asyncio.to_thread(research_store.local_report, report_id)
    if stored:
        return stored
    for report in temporary_reports:
        if report["id"] == report_id:
            return report
    if not (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY):
        for report in MOCK_REPORTS:
            if report["id"] == report_id:
                return report
    else:
        try:
            uuid.UUID(report_id)
        except ValueError:
            pass
        else:
            try:
                saved = await asyncio.to_thread(get_report, report_id)
            except (ConnectError, APIError) as error:
                raise HTTPException(status_code=503, detail="Saved reports are temporarily unavailable.") from error
            if saved:
                return saved
    raise HTTPException(status_code=404, detail="Report not found.")


@app.get("/reports/{report_id}/download")
async def download_report(report_id: str, format: Literal["pdf", "md", "html", "brief"] = "pdf"):
    report = await find_report(report_id)
    name = re.sub(r"[^a-zA-Z0-9]+", "-", report["topic"]).strip("-").lower()[:100] or "market-report"
    extension = "md" if format == "brief" else format
    suffix = "-executive-brief" if format == "brief" else ""
    headers = {"Content-Disposition": f'attachment; filename="{name}{suffix}.{extension}"'}
    if format in {"md", "brief"}:
        return Response(report_markdown(report, brief=format == "brief"), media_type="text/markdown", headers=headers)
    if format == "html":
        return Response(report_html(report), media_type="text/html", headers=headers)
    try:
        pdf = await asyncio.to_thread(html_pdf, report)
        headers["X-Signal-PDF-Renderer"] = "playwright"
    except Exception:
        logger.exception("HTML PDF renderer unavailable")
        pdf = await asyncio.to_thread(render_report_pdf, report_markdown(report), report["topic"])
        headers["X-Signal-PDF-Renderer"] = "reportlab-fallback"
    return Response(pdf, media_type="application/pdf", headers=headers)


@app.post("/reports/{report_id}/questions")
async def ask_report(report_id: str, request: ReportQuestion):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Enter a question about the report.")
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=503, detail="Set OPENROUTER_API_KEY in the root .env file.")
    report = await find_report(report_id)
    try:
        return await asyncio.to_thread(answer_from_report, report, question, request.previous_question, OPENROUTER_API_KEY)
    except PipelineError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.get("/watchlist")
async def watchlist():
    watches = await asyncio.to_thread(research_store.list_watches)
    for watch in watches:
        report = await asyncio.to_thread(research_store.local_report, watch["report_id"])
        watch["topic"] = report["topic"] if report else "Report unavailable"
    return watches


@app.post("/watchlist", status_code=201)
async def schedule_watch(request: WatchRequest):
    report = await find_report(request.report_id)
    if not report.get("can_watch"):
        raise HTTPException(status_code=422, detail="Schedule a report that has approved public sources and no uploaded documents.")
    watch_id = str(uuid.uuid4())
    await asyncio.to_thread(research_store.add_watch, watch_id, request.report_id, request.hours)
    return {"id": watch_id}


@app.delete("/watchlist/{watch_id}", status_code=204)
async def remove_watch(watch_id: str):
    if not await asyncio.to_thread(research_store.delete_watch, watch_id):
        raise HTTPException(status_code=404, detail="Watch not found.")
    return Response(status_code=204)


def watch_diff(previous: dict, current: dict) -> str:
    def indexed(report):
        return {" ".join(re.findall(r"\w+", claim.casefold())): claim for claim in report.get("claims", [])}

    old, new = indexed(previous), indexed(current)
    added = [claim for key, claim in new.items() if key not in old][:3]
    removed = [claim for key, claim in old.items() if key not in new][:2]
    lines = [*(f"New or updated: {claim}" for claim in added), *(f"No longer reported: {claim}" for claim in removed)]
    return "\n".join(lines) or "No changes in the reviewed claims."


async def watch_loop():
    while True:
        watch = None
        try:
            watch = await asyncio.to_thread(research_store.claim_watch)
            if watch:
                previous = await asyncio.to_thread(research_store.local_report, watch["report_id"])
                if not previous:
                    raise PipelineError("The watch's baseline report is unavailable.")
                state = await asyncio.to_thread(
                    execute_graph, f"watch:{watch['id']}:{time.time_ns()}",
                    {"topic": previous["topic"], "companies": previous.get("companies", []),
                     "scope": previous.get("research_scope", {}), "urls": previous["approved_urls"],
                     "refresh": True, "unattended": True}, None,
                    openrouter_key=OPENROUTER_API_KEY, serper_key=SERPER_API_KEY,
                )
                current = await save_graph_report(state)
                summary = watch_diff(previous, current)
                await asyncio.to_thread(research_store.finish_watch, watch, current["id"], summary)
        except Exception as error:
            logger.exception("Watchlist run failed")
            if watch:
                message = str(error) if isinstance(error, PipelineError) else "Scheduled research could not finish."
                try:
                    await asyncio.to_thread(research_store.finish_watch, watch, watch["report_id"], watch["summary"], message)
                except Exception:
                    logger.exception("Could not store watchlist failure")
        await asyncio.sleep(20)


def merge_library(primary: list[dict], secondary: list[dict]) -> list[dict]:
    items = {row["id"]: row for row in [*primary, *secondary]}
    return sorted(items.values(), key=lambda row: row.get("created_at") or "", reverse=True)


@app.get("/reports")
async def fetch_reports():
    """
    Endpoint to fetch all stored reports.
    """
    local = await asyncio.to_thread(research_store.local_reports)
    try:
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            return {
                "status": "success",
                "data": merge_library([*temporary_reports, *MOCK_REPORTS], local),
            }

        reports = await asyncio.to_thread(get_all_reports)
        return {"status": "success", "data": merge_library([*temporary_reports, *reports], local)}
    except (ConnectError, APIError) as e:
        if isinstance(e, APIError) and e.code != "PGRST205":
            raise HTTPException(status_code=500, detail=str(e)) from e
        logger.warning("Could not load reports from Supabase: %s", e)
        storage_issue = "The Supabase reports table is missing" if isinstance(e, APIError) else "Supabase is unreachable"
        return {
            "status": "success",
            "data": merge_library(temporary_reports, local),
            "warning": f"{storage_issue}. Saved reports are temporarily unavailable.",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "Agentic Market Research Squad API"}
