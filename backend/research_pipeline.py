import json
import logging
import time
from typing import Any, Dict, List, Tuple

import requests
from bs4 import BeautifulSoup


logger = logging.getLogger("market-research-pipeline")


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


def researcher_step(topic: str, serper_api_key: str, call_budget: Dict[str, int]) -> Dict[str, Any]:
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


def _call_groq_with_backoff(prompt: str, groq_api_key: str, call_budget: Dict[str, int], max_retries: int = 3) -> str:
    endpoint = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {groq_api_key}",
        "Content-Type": "application/json"
    }

    delay_seconds = 2
    for attempt in range(max_retries + 1):
        payload = {
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
            "max_tokens": 4096,
        }

        response = requests.post(endpoint, headers=headers, json=payload, timeout=45)
        call_budget["groq_calls"] += 1

        if response.status_code == 429:
            if attempt == max_retries:
                raise PipelineError("Groq rate limit exceeded after retries (HTTP 429).")
            logger.warning("Groq 429 encountered. retry_attempt=%s wait_seconds=%s", attempt + 1, delay_seconds)
            time.sleep(delay_seconds)
            delay_seconds *= 2
            continue

        if response.status_code >= 400:
            raise PipelineError(f"Groq API failed with status {response.status_code}: {response.text}")

        payload_json = response.json()
        choices = payload_json.get("choices", [])
        if not choices:
            raise PipelineError("Groq API returned no choices.")

        text_output = choices[0].get("message", {}).get("content", "")
        if not text_output.strip():
            raise PipelineError("Groq API returned an empty response.")

        return text_output.strip()

    raise PipelineError("Groq call failed unexpectedly.")


def analyst_step(topic: str, researcher_payload: Dict[str, Any], groq_api_key: str, call_budget: Dict[str, int]) -> str:
    logger.info("[Analyst] running Groq analysis")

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

    return _call_groq_with_backoff(prompt, groq_api_key, call_budget)


def writer_step(topic: str, analyst_output: str, groq_api_key: str, call_budget: Dict[str, int]) -> str:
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
        "Write a comprehensive, highly detailed report containing AT LEAST 600 words. Ensure the words 'Market', 'SWOT', and 'Conclusion' explicitly appear in the text. Include extensive details and numbers where available.\n\n"
        f"Topic: {topic}\n\n"
        "Analysis Input:\n"
        f"{analyst_output}"
    )

    return _call_groq_with_backoff(prompt, groq_api_key, call_budget)


def validate_report(report_content: str) -> Tuple[bool, List[str]]:
    logger.info("[Validator] validating report")

    errors: List[str] = []
    words = report_content.split()
    if len(words) <= 250:
        errors.append("report length must be greater than 250 words")

    report_lower = report_content.lower()
    if "swot" not in report_lower:
        errors.append("report must contain SWOT")
    if "conclusion" not in report_lower:
        errors.append("report must contain Conclusion")
    if "market" not in report_lower:
        errors.append("report must contain Market")

    return len(errors) == 0, errors


def run_market_research(topic: str, groq_api_key: str, serper_api_key: str, validation_retries: int = 1) -> Dict[str, Any]:
    if not groq_api_key:
        raise PipelineError("GROQ_API_KEY is required for analysis and report generation.")
    if not serper_api_key:
        raise PipelineError("SERPER_API_KEY is required for web search.")

    last_validation_errors: List[str] = []
    call_budget = {
        "serper_api_calls": 0,
        "scrape_http_calls": 0,
        "groq_calls": 0,
        "supabase_inserts": 0,
    }

    for attempt in range(validation_retries + 1):
        researcher_payload = researcher_step(topic, serper_api_key, call_budget)
        analyst_output = analyst_step(topic, researcher_payload, groq_api_key, call_budget)
        report_content = writer_step(topic, analyst_output, groq_api_key, call_budget)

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
