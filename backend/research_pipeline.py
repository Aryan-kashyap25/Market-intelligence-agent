import json
import logging
import time
from collections.abc import Callable
from typing import Any, Dict, List, Tuple

import requests
from bs4 import BeautifulSoup
from langchain_openai import ChatOpenAI
from openai import APIConnectionError, APIStatusError

from backend.llm import create_openrouter_chat


logger = logging.getLogger("market-research-pipeline")
REPORT_COMPLETION_TOKENS = 4096


class PipelineError(Exception):
    pass


def _clean_text(text: str) -> str:
    normalized = " ".join(text.split())
    return normalized[:6000]


def _extract_top_urls(search_payload: Dict[str, Any], limit: int = 3) -> List[str]:
    urls: List[str] = []
    for item in search_payload.get("organic", []):
        link = item.get("link")
        if not link or not link.startswith("http"):
            continue
        if link in urls:
            continue
        urls.append(link)
        if len(urls) >= limit:
            break
    return urls


def researcher_step(
    topic: str, serper_api_key: str, call_budget: Dict[str, int], checkpoint: Callable[[str], None] | None = None
) -> Dict[str, Any]:
    logger.info("[Researcher] search started topic=%s", topic)
    search_url = "https://google.serper.dev/search"
    payload = {"q": topic, "num": 5}
    headers = {
        "X-API-KEY": serper_api_key,
        "Content-Type": "application/json",
    }

    response = requests.post(search_url, headers=headers, data=json.dumps(payload), timeout=20)
    response.raise_for_status()
    call_budget["serper_api_calls"] += 1

    search_data = response.json()
    urls = _extract_top_urls(search_data, limit=3)
    if not urls:
        raise PipelineError("No usable URLs found from Serper search results.")

    scraped_documents: List[Dict[str, str]] = []
    for url in urls:
        if checkpoint:
            checkpoint("searching")
        logger.info("[Researcher] scraping url=%s", url)
        page_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }
        try:
            call_budget["scrape_http_calls"] += 1
            page_response = requests.get(url, headers=page_headers, timeout=15)
            page_response.raise_for_status()

            soup = BeautifulSoup(page_response.content, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()

            cleaned_text = _clean_text(soup.get_text(separator=" ", strip=True))
            if cleaned_text:
                scraped_documents.append({"url": url, "content": cleaned_text})
        except requests.RequestException as scrape_err:
            logger.warning("[Researcher] scraping failed url=%s error=%s", url, str(scrape_err))
            continue

    if not scraped_documents:
        raise PipelineError("Scraping completed but no readable content was extracted.")

    return {
        "topic": topic,
        "sources": urls,
        "documents": scraped_documents,
    }


def _call_openrouter_with_backoff(
    prompt: Any, llm: ChatOpenAI, call_budget: Dict[str, int], max_retries: int = 3,
    checkpoint: Callable[[], None] | None = None,
) -> str:
    delay_seconds = 2
    max_tokens = REPORT_COMPLETION_TOKENS
    for attempt in range(max_retries + 1):
        if checkpoint:
            checkpoint()
        call_budget["openrouter_calls"] += 1
        try:
            response = llm.invoke(prompt, max_tokens=max_tokens)
        except APIConnectionError as error:
            raise PipelineError("Could not reach the OpenRouter API.") from error
        except APIStatusError as error:
            status = error.status_code
            if status not in (429, 502, 503, 504):
                raise PipelineError(f"OpenRouter API request failed (HTTP {status}).") from error
            if attempt == max_retries:
                raise PipelineError(
                    f"OpenRouter is temporarily unavailable after retries (HTTP {status}). Try again shortly."
                ) from error
            logger.warning("OpenRouter HTTP %s. retry_attempt=%s wait_seconds=%s", status, attempt + 1, delay_seconds)
            time.sleep(delay_seconds)
            delay_seconds *= 2
            continue

        finish_reason = response.response_metadata.get("finish_reason")
        if finish_reason == "length":
            if max_tokens == REPORT_COMPLETION_TOKENS and attempt < max_retries:
                max_tokens *= 2
                logger.warning("OpenRouter reached the completion token limit. Retrying with %s tokens.", max_tokens)
                continue
            raise PipelineError("OpenRouter reached the response length limit before completing the report.")
        if finish_reason not in (None, "stop"):
            logger.warning("OpenRouter returned an incomplete response. finish_reason=%s", finish_reason)
            raise PipelineError("OpenRouter did not complete the response.")
        text = response.text.strip()
        if not text:
            raise PipelineError("OpenRouter API returned no report text.")
        return text

    raise PipelineError("OpenRouter call failed unexpectedly.")


def analyst_step(topic: str, researcher_payload: Dict[str, Any], llm: ChatOpenAI, call_budget: Dict[str, int], checkpoint=None) -> str:
    logger.info("[Analyst] running OpenRouter analysis")

    source_preview = []
    for doc in researcher_payload["documents"]:
        source_preview.append(f"Source URL: {doc['url']}\nContent:\n{doc['content'][:1800]}")

    prompt = (
        "You are a market strategy analyst. Analyze the research data and extract:\n"
        "1) key competitors\n"
        "2) concrete statistics\n"
        "3) market trends\n"
        "4) SWOT insights\n\n"
        f"Topic: {topic}\n\n"
        "Research Data:\n"
        + "\n\n---\n\n".join(source_preview)
    )

    return _call_openrouter_with_backoff(prompt, llm, call_budget, checkpoint=checkpoint)


def writer_step(topic: str, analyst_output: str, llm: ChatOpenAI, call_budget: Dict[str, int], checkpoint=None) -> str:
    logger.info("[Writer] generating report")

    prompt = (
        "You are a professional market research writer. Create a polished markdown report using the analysis below. "
        "The report must include the exact sections:\n"
        "- Executive Summary\n"
        "- Market Overview\n"
        "- Key Competitors\n"
        "- SWOT Analysis\n"
        "- Market Trends\n"
        "- Conclusion\n\n"
        "Write 550 to 700 words in concise, factual language. Include numbers where available.\n\n"
        f"Topic: {topic}\n\n"
        "Analysis Input:\n"
        f"{analyst_output}"
    )

    return _call_openrouter_with_backoff(prompt, llm, call_budget, checkpoint=checkpoint)


def validate_report(report_content: str) -> Tuple[bool, List[str]]:
    logger.info("[Validator] validating report")

    errors: List[str] = []
    words = report_content.split()
    if len(words) <= 500:
        errors.append("report length must be greater than 500 words")

    report_lower = report_content.lower()
    if "swot" not in report_lower:
        errors.append("report must contain SWOT")
    if "conclusion" not in report_lower:
        errors.append("report must contain Conclusion")
    if "market" not in report_lower:
        errors.append("report must contain Market")

    return len(errors) == 0, errors


def run_market_research(
    topic: str, openrouter_api_key: str, serper_api_key: str, validation_retries: int = 1,
    *, checkpoint: Callable[[str], None] | None = None,
) -> Dict[str, Any]:
    if not openrouter_api_key:
        raise PipelineError("OPENROUTER_API_KEY is required for analysis and report generation.")
    if not serper_api_key:
        raise PipelineError("SERPER_API_KEY is required for web search.")

    llm = create_openrouter_chat(openrouter_api_key, max_retries=0, timeout=120)
    last_validation_errors: List[str] = []
    call_budget = {
        "serper_api_calls": 0,
        "scrape_http_calls": 0,
        "openrouter_calls": 0,
        "supabase_inserts": 0,
    }

    for attempt in range(validation_retries + 1):
        if checkpoint:
            checkpoint("searching")
        researcher_payload = researcher_step(topic, serper_api_key, call_budget, checkpoint)
        analyst_output = analyst_step(
            topic, researcher_payload, llm, call_budget, (lambda: checkpoint("analyzing")) if checkpoint else None
        )
        report_content = writer_step(
            topic, analyst_output, llm, call_budget, (lambda: checkpoint("writing")) if checkpoint else None
        )

        if checkpoint:
            checkpoint("validating")
        is_valid, errors = validate_report(report_content)
        if is_valid:
            return {
                "report_content": report_content,
                "sources": researcher_payload["sources"],
                "call_budget": call_budget,
            }

        last_validation_errors = errors
        logger.warning("[Validator] validation failed attempt=%s errors=%s", attempt + 1, errors)

    raise PipelineError("Validation failed after retry: " + "; ".join(last_validation_errors))
