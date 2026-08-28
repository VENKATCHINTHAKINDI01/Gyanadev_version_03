"""
api/config.py — Central settings for GyanaDev.
All env vars loaded from .env via pydantic-settings.
"""
from __future__ import annotations
from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Literal placeholder from .env_1.example — if a deploy forgets to replace
# it, every issued JWT is forgeable by anyone who reads the public repo.
_PLACEHOLDER_JWT_SECRET = "change_this_to_a_random_64_char_hex_string"
_MIN_JWT_SECRET_LEN = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Sarvam AI (LLM + Voice) ────────────────────────────────────
    # One key for everything: LLM, STT, TTS, Translate
    # Get key: https://dashboard.sarvam.ai
    sarvam_api_key: str = Field(..., description="Sarvam AI API key")
    # sarvam-m and sarvam-30b were deprecated by Sarvam (2026-08); the only live
    # models are sarvam-105b (a reasoning model that spends ~1200 hidden tokens
    # per answer and returns empty content under a low max_tokens cap) and
    # sarvam-105b-conversations. The conversations variant is used here: it
    # streams, answers natively in Indian languages, and doesn't burn a reasoning
    # budget on every child's question.
    groq_llm_model: str = "sarvam-105b-conversations"
    groq_temperature: float = Field(0.0, ge=0.0, le=1.0)
    # 400, not 1500: the Guru prompt already asks for "maximum 3 sentences", and a
    # 1500-token budget let answers run ~350 tokens / 15-25s of streaming — too slow
    # and too long for a 6-15 year old. Measured: dropping the cap roughly halves
    # worst-case generation time without truncating a typical answer.
    groq_max_tokens: int = Field(400, ge=128, le=4096)

    # ── Qdrant (Vector DB) ─────────────────────────────────────────
    qdrant_url: str = Field(..., description="Qdrant cluster URL")
    qdrant_api_key: str = Field(..., description="Qdrant API key")
    qdrant_collection: str = "book_chunks"

    # ── MongoDB (Student Memory) ───────────────────────────────────
    mongodb_uri: str = Field(..., description="MongoDB Atlas URI")
    mongodb_db: str = "gyanadeva"

    # ── Sarvam Voice ───────────────────────────────────────────────
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_pace: float = Field(0.95, ge=0.5, le=2.0)

    # ── Auth ───────────────────────────────────────────────────────
    jwt_secret_key: str = Field(..., description="JWT secret (32+ chars)")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 days

    @field_validator("jwt_secret_key")
    @classmethod
    def _reject_weak_jwt_secret(cls, v: str) -> str:
        if v == _PLACEHOLDER_JWT_SECRET:
            raise ValueError(
                "JWT_SECRET_KEY is still the placeholder value from .env_1.example. "
                "Generate a real one: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        if len(v) < _MIN_JWT_SECRET_LEN:
            raise ValueError(
                f"JWT_SECRET_KEY must be at least {_MIN_JWT_SECRET_LEN} characters long "
                "(a short secret is brute-forceable)."
            )
        return v

    # ── RAG ────────────────────────────────────────────────────────
    top_k_retrieval: int = 15
    top_k_rerank: int = 3
    hybrid_alpha: float = Field(0.6, ge=0.0, le=1.0)
    min_faithfulness_score: float = Field(0.5, ge=0.0, le=1.0)

    # ── API ────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    # ── Languages ──────────────────────────────────────────────────
    default_language: str = "en"
    supported_languages: str = "hi,te,ta,kn,ml,mr,bn,gu,pa,or,as,sa,ur"

    @property
    def supported_language_list(self) -> list[str]:
        return [l.strip() for l in self.supported_languages.split(",")]

    log_level: str = "INFO"

    # Property aliases for compatibility
    @property
    def groq_api_key(self) -> str:
        return self.sarvam_api_key

    @property
    def sarvam_llm_model(self) -> str:
        return self.groq_llm_model


def get_settings() -> Settings:
    return Settings()