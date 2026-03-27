from crewai import Agent
from tools.search_tools import SerperSearchTool
from tools.scrape_tools import BeautifulSoupScrapeTool

def create_researcher_agent(llm):
    search_tool = SerperSearchTool()
    scrape_tool = BeautifulSoupScrapeTool()

    return Agent(
        role='Senior Market Researcher',
        goal='Collect comprehensive, accurate, and up-to-date data from the internet about the given topic. Extract key insights and ensure the data is highly relevant.',
        backstory=(
            "You are an expert market researcher with years of experience navigating the web "
            "to find the most hidden, valuable, and accurate data. You know how to search efficiently, "
            "scrape the right resources, and synthesize complex technical documents and articles."
            "If search results are insufficient, you autonomously rethink your query and search again."
        ),
        verbose=True,
        allow_delegation=False,
        tools=[search_tool, scrape_tool],
        llm=llm
    )
