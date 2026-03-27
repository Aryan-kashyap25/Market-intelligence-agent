import os
import sys
from dotenv import load_dotenv
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv()

from crew.crew import run_research_crew

try:
    print("Testing crew sync run...")
    result = run_research_crew("Startups")
    print("SUCCESS", result[:100])
except Exception as e:
    print("FATAL ERROR:", str(e))
