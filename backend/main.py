from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from httpx import ConnectError
from postgrest.exceptions import APIError
from pydantic import BaseModel
from typing import Dict, Any
import logging
import asyncio

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db import save_report, get_all_reports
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
    topic: str

import uuid
from datetime import datetime

temporary_reports: list[Dict[str, Any]] = []

MOCK_REPORTS = [
    {
        "id": "mock-123",
        "topic": "Mock Report (No API Keys Found)",
        "report_content": "# Mock Market Report\n\nThis is a mock report generated because no API keys were found in the `.env` file.\n\n## Executive Summary\nThe market is experiencing significant growth.\n\n## SWOT Analysis\n- **Strengths:** Great product.\n- **Weaknesses:** None.\n- **Opportunities:** Global expansion.\n- **Threats:** Competitors.\n\n*Set `OPENROUTER_API_KEY` and `SERPER_API_KEY` in `.env` to generate reports.*",
        "created_at": "2026-03-07T12:00:00Z"
    }
]

@app.post("/research")
async def start_research(request: ResearchRequest):
    """
    Start the lean agentic research pipeline and return the generated report.
    """
    topic = request.topic
    if not topic.strip():
        raise HTTPException(status_code=400, detail="Topic is required.")

    logger.info("Received /research request. topic=%s", topic)

    if not OPENROUTER_API_KEY or not SERPER_API_KEY:
        raise HTTPException(
            status_code=400,
            detail="Set OPENROUTER_API_KEY and SERPER_API_KEY in the project .env file.",
        )

    try:
        pipeline_result = await asyncio.to_thread(
            run_market_research,
            topic,
            OPENROUTER_API_KEY,
            SERPER_API_KEY,
            1
        )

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
    except PipelineError as e:
        logger.exception("Research pipeline failed for topic=%s", topic)
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.exception("Unexpected error in /research for topic=%s", topic)
        raise HTTPException(status_code=500, detail=f"Unexpected failure: {str(e)}")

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
