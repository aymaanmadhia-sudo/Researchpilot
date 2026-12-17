"""Centralized configuration for ResearchPilot backend."""
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "ResearchPilot API"
    app_version: str = "0.1.0"

    # Paths
    base_dir: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"
    storage_dir: Path = Path(__file__).resolve().parent.parent / "data" / "storage"
    faiss_dir: Path = Path(__file__).resolve().parent.parent / "data" / "faiss"
    sqlite_path: Path = Path(__file__).resolve().parent.parent / "data" / "researchpilot.db"

    # External AI / DB Keys (never exposed to frontend)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3-flash-preview"

    # Optional Supabase integration
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "research-papers"

    # Optional GROBID endpoint
    grobid_url: str = ""

    # Academic API configuration
    openalex_email: str = "researchpilot@example.org"
    semantic_scholar_api_key: str = ""

    # ML model names
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    cross_encoder_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    nli_model_name: str = "cross-encoder/nli-deberta-v3-small"
    scibert_model_name: str = "allenai/scibert_scivocab_uncased"
    spacy_model_name: str = "en_core_web_sm"

    # Upload limits
    max_upload_bytes: int = 25 * 1024 * 1024  # 25 MB
    default_user_id: str = "demo-student-001"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    class Config:
        env_file = str(Path(__file__).resolve().parent.parent / ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.storage_dir.mkdir(parents=True, exist_ok=True)
settings.faiss_dir.mkdir(parents=True, exist_ok=True)
