"""Shared app settings: BigQuery region and Vertex endpoint are independent."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv()

PROJECT_ID = os.getenv("GCP_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "fd-analytics-ai-spsg26"
BQ_LOCATION = os.getenv("BQ_LOCATION") or os.getenv("GCP_LOCATION") or "asia-south1"
VERTEX_LOCATION = os.getenv("VERTEX_LOCATION") or os.getenv("GOOGLE_CLOUD_LOCATION") or "global"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_LOCATION = os.getenv("EMBEDDING_LOCATION", "asia-south1")
EMBEDDING_DIMENSION = 768
MAX_BYTES_BILLED = 1_000_000_000
