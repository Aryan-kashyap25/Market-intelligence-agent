from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from httpx import ConnectError
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field
from typing import Literal
from typing import Dict, Any
import logging
import asyncio
import re

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db import save_report, get_all_reports, get_report
from backend.pdf_generator import render_report_pdf
from backend.report_answers import answer_from_report
from backend.research_jobs import ResearchJob, TopicChanged
from backend.research_pipeline import run_market_research, PipelineError
from backend.config import OPENROUTER_API_KEY, SERPER_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

app = FastAPI(title="Agentic Market Research Squad")

logger = logging.getLogger("market-research-api")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

# Add CORS Middleware to allow requests from the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:5173", "http://127.0.0.1:5174"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ResearchRequest(BaseModel):
    topic: str = Field(max_length=300)


class ResearchAction(BaseModel):
    action: Literal["pause", "resume"]
    topic: str | None = Field(default=None, max_length=300)


class ReportQuestion(BaseModel):
    question: str = Field(max_length=800)
    previous_question: str = Field(default="", max_length=800)

import uuid
from datetime import datetime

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
        "created_at": datetime.utcnow().isoformat() + "Z",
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


async def run_research_job(job: ResearchJob) -> None:
    while True:
        topic, revision = job.current_topic()
        try:
            result = await asyncio.to_thread(
                run_market_research, topic, OPENROUTER_API_KEY, SERPER_API_KEY,
                checkpoint=lambda stage: job.checkpoint(revision, stage),
            )
            await asyncio.to_thread(job.checkpoint, revision, "saving")
            saved = await persist_research_result(topic, result)
            job.complete(saved["report"])
            return
        except TopicChanged:
            continue
        except Exception as error:
            logger.exception("Research job %s failed", job.id)
            message = str(error) if isinstance(error, PipelineError) else "Research could not finish. Please retry."
            try:
                await asyncio.to_thread(job.fail, revision, message)
                return
            except TopicChanged:
                continue


@app.post("/research/jobs", status_code=202)
async def create_research_job(request: ResearchRequest):
    topic = validate_research_topic(request.topic)
    active = sum(job.status in {"running", "paused", "saving"} for job in research_jobs.values())
    if active >= 4:
        raise HTTPException(status_code=429, detail="Four research runs are already open. Resume or finish one first.")
    if len(research_jobs) >= 100:
        oldest = next(key for key, job in research_jobs.items() if job.status in {"completed", "failed"})
        del research_jobs[oldest]

    job = ResearchJob(topic)
    research_jobs[job.id] = job
    task = asyncio.create_task(run_research_job(job))
    research_tasks.add(task)
    task.add_done_callback(research_tasks.discard)
    return job.snapshot()


def find_job(job_id: str) -> ResearchJob:
    job = research_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="This research run is no longer available. Start a new one.")
    return job


@app.get("/research/jobs/{job_id}")
async def research_job_status(job_id: str):
    return find_job(job_id).snapshot()


@app.patch("/research/jobs/{job_id}")
async def update_research_job(job_id: str, request: ResearchAction):
    job = find_job(job_id)
    if request.action == "pause":
        changed = job.pause()
    else:
        topic = validate_research_topic(request.topic) if request.topic is not None else None
        changed = job.resume(topic)
    if not changed:
        raise HTTPException(status_code=409, detail="The run has moved to another stage. Refresh its status and try again.")
    return job.snapshot()


async def find_report(report_id: str) -> dict:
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
async def download_report(report_id: str, format: Literal["pdf", "md"] = "pdf"):
    report = await find_report(report_id)
    name = re.sub(r"[^a-zA-Z0-9]+", "-", report["topic"]).strip("-").lower()[:100] or "market-report"
    headers = {"Content-Disposition": f'attachment; filename="{name}.{format}"'}
    if format == "md":
        return Response(report["report_content"], media_type="text/markdown", headers=headers)
    pdf = await asyncio.to_thread(render_report_pdf, report["report_content"], report["topic"])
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


@app.get("/reports")
async def fetch_reports():
    """
    Endpoint to fetch all stored reports.
    """
    try:
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            return {
                "status": "success",
                "data": [*temporary_reports, *MOCK_REPORTS],
            }

        reports = await asyncio.to_thread(get_all_reports)
        if temporary_reports:
            reports = sorted(
                [*temporary_reports, *reports],
                key=lambda report: report.get("created_at") or "",
                reverse=True,
            )
        return {"status": "success", "data": reports}
    except (ConnectError, APIError) as e:
        if isinstance(e, APIError) and e.code != "PGRST205":
            raise HTTPException(status_code=500, detail=str(e)) from e
        logger.warning("Could not load reports from Supabase: %s", e)
        storage_issue = "The Supabase reports table is missing" if isinstance(e, APIError) else "Supabase is unreachable"
        return {
            "status": "success",
            "data": list(temporary_reports),
            "warning": f"{storage_issue}. Saved reports are temporarily unavailable.",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "Agentic Market Research Squad API"}
