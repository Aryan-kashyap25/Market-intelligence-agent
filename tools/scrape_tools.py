import requests
from bs4 import BeautifulSoup
from crewai.tools import BaseTool
from pydantic import Field

class BeautifulSoupScrapeTool(BaseTool):
    name: str = "Website Scraper"
    description: str = "Extracts and reads the main text content from a given URL using BeautifulSoup. Provide the full URL."

    def _run(self, url: str) -> str:
        """
        Scrapes a website and returns its main text content.
        """
        if not url.startswith("http"):
            return "Error: Invalid URL. Must start with http or https."

        try:
            # Set a generic user-agent to avoid simple blocks
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove scripts and styles
            for script in soup(["script", "style", "nav", "footer", "header", "aside"]):
                script.decompose()
                
            text = soup.get_text(separator=' ', strip=True)
            
            # Limit the text length to avoid token limits (approx 8000 chars ~ 2000 tokens)
            if len(text) > 8000:
                text = text[:8000] + "... [Content Truncated due to length]"
                
            return text

        except requests.exceptions.Timeout:
            return f"Error: Request to {url} timed out."
        except requests.exceptions.RequestException as e:
            return f"Error: Failed to fetch {url}. Exception: {e}"
        except Exception as e:
            return f"Error: An unexpected error occurred while scraping {url}: {e}"
