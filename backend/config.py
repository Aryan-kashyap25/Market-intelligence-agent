import os
from dotenv import load_dotenv
from pathlib import Path

# Always load .env from the project root (one level up from backend/)
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path, override=True)

# API Keys
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
SERPER_API_KEY = os.getenv("SERPER_API_KEY")

# Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

# Make sure they are set (optional runtime check)
if not OPENROUTER_API_KEY:
    print("Warning: OPENROUTER_API_KEY not set")
if not SERPER_API_KEY:
    print("Warning: SERPER_API_KEY not set")
if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    print("Warning: Supabase credentials not fully set")
