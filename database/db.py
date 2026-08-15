import os
from supabase import create_client, Client
from backend.config import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise ValueError("Supabase URL and Key must be provided.")
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

def save_report(topic: str, report_content: str, pdf_filename: str = None):
    """Saves a generated report to the Supabase database."""
    supabase = get_supabase_client()
    data = {
        "topic": topic,
        "report_content": report_content,
        "pdf_filename": pdf_filename
    }
    response = supabase.table("reports").insert(data).execute()
    return response

def get_all_reports():
    """Fetches all stored reports from the database."""
    supabase = get_supabase_client()
    response = supabase.table("reports").select("*").order('created_at', desc=True).execute()
    return response.data


def get_report(report_id: str):
    response = get_supabase_client().table("reports").select("*").eq("id", report_id).limit(1).execute()
    return response.data[0] if response.data else None
