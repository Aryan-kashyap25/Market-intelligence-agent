from crewai import Task, Crew, Process
import logging
from datetime import datetime

from backend.agents.research import create_researcher_agent
from backend.agents.analyst import create_analyst_agent
from backend.agents.writer import create_writer_agent
from backend.agents.review import create_reviewer_agent
from backend.config import OPENROUTER_API_KEY
from backend.llm import create_openrouter_chat
from crew.openrouter_llm import OpenRouterCrewLLM
from database.db import save_report

logger = logging.getLogger("market-research-crew")

def get_llm():
    if not OPENROUTER_API_KEY:
        raise ValueError("OPENROUTER_API_KEY is not set.")
    return OpenRouterCrewLLM(create_openrouter_chat(OPENROUTER_API_KEY, temperature=0.7))

def run_research_crew(topic: str):
    """
    Kicks off the multi-agent Crew process and returns the final report.
    It saves the report to Supabase DB once completed.
    """
    llm = get_llm()

    # Initialize Agents
    researcher = create_researcher_agent(llm)
    analyst = create_analyst_agent(llm)
    writer = create_writer_agent(llm)
    reviewer = create_reviewer_agent(llm)

    # Define Tasks
    research_task = Task(
        description=f"Conduct thorough research on the following topic: {topic}. "
                    "Use the Google Search tool to find recent articles, news, and technical reports. "
                    "Use the Scraper tool to read the main content of key URLs you find. "
                    "Extract the most crucial data points, market share numbers, and relevant details.",
        expected_output="A compiled set of detailed research notes including facts, URLs, and summaries.",
        agent=researcher
    )

    analysis_task = Task(
        description="Review the raw data provided by the researcher. "
                    "Filter out irrelevant noise. Perform a detailed SWOT analysis based on the data. "
                    "Identify key market trends, competitive advantages, and potential threats.",
        expected_output="A structured analytical brief containing a SWOT analysis and trend detection.",
        agent=analyst
    )

    writing_task = Task(
        description=f"Take the analytical brief and draft a comprehensive, professional Markdown report on {topic}. "
                    "The report must contain: Executive Summary, Market Overview, SWOT Analysis, Key Trends, Competitive Landscape, and Conclusion.",
        expected_output="A full Markdown report covering all specified sections cleanly formatted.",
        agent=writer
    )

    review_task = Task(
        description="Review the generated Markdown report. Ensure no competitor data or analysis is missing or poorly reasoned. "
                    "If the report is lacking crucial information, delegate back to the researcher to fetch more data. "
                    "Provide heavy scrutiny. Output the final, polished Markdown report.",
        expected_output="The final, approved Markdown report, formatted impeccably.",
        agent=reviewer
    )

    # Form the Crew
    # We use sequential process so data flows naturally
    research_crew = Crew(
        agents=[researcher, analyst, writer, reviewer],
        tasks=[research_task, analysis_task, writing_task, review_task],
        process=Process.sequential,
        verbose=True
    )

    try:
        # Start the execution
        logger.info("Starting Crew process for topic=%s", topic)
        final_result = research_crew.kickoff()
        
        # Save to database
        # kickoff() returns a string or a CrewOutput object with early crew versions.
        # We handle both just in case:
        final_report_str = str(final_result)
        save_report(topic, final_report_str)
        logger.info("Successfully finished Crew process and saved report for topic=%s", topic)
        return final_report_str

    except Exception as e:
        logger.exception("Crew encountered an error for topic=%s", topic)
        fallback_report = (
            f"# Research Run Failed for {topic}\n\n"
            f"The CrewAI workflow started but failed during execution at {datetime.utcnow().isoformat()}Z.\n\n"
            "## Error Details\n"
            f"{str(e)}\n\n"
            "## What to check\n"
            "- OpenRouter API key and rate limits\n"
            "- Serper API key validity\n"
            "- Supabase credentials and table permissions\n"
        )
        try:
            save_report(f"{topic} [FAILED RUN]", fallback_report)
            logger.info("Saved fallback failure report for topic=%s", topic)
        except Exception:
            logger.exception("Failed to save fallback failure report for topic=%s", topic)
        raise e
