import os
import requests
import json
from crewai.tools import BaseTool
from pydantic import Field, ConfigDict

class SerperSearchTool(BaseTool):
    # Specify the name explicitly
    name: str = "Google Search via Serper"
    
    # Description tells the agent when/how to use this tool
    description: str = "Search the internet for news, articles, and data on a given query."
    
    # Use ConfigDict to pass configuration if needed
    model_config = ConfigDict(arbitrary_types_allowed=True)

    def _run(self, query: str) -> str:
        """
        Executes a search query using the Serper API.
        """
        api_key = os.getenv("SERPER_API_KEY")
        if not api_key:
            return "Error: SERPER_API_KEY environment variable is missing."

        url = "https://google.serper.dev/search"
        payload = json.dumps({"q": query, "num": 5})
        headers = {
            'X-API-KEY': api_key,
            'Content-Type': 'application/json'
        }

        try:
            response = requests.request("POST", url, headers=headers, data=payload)
            response.raise_for_status()
            results = response.json()
            
            snippets = []
            if "organic" in results:
                for item in results["organic"]:
                    snippet = f"Title: {item.get('title')}\nLink: {item.get('link')}\nSnippet: {item.get('snippet')}\n---"
                    snippets.append(snippet)
            
            if not snippets:
                return f"No results found for query: {query}. Try modifying the search query."
                
            return "\n".join(snippets)

        except requests.exceptions.RequestException as e:
            return f"Failed to execute search due to network error: {e}"
        except Exception as e:
            return f"Failed to execute search: {e}"
