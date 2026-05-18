from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    OPENAI_API_KEY: str = ""
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    VECTOR_DB_PATH: str = "./data/vector_store"
    UPLOAD_DIR: str = "./data/uploads"
    LLM_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/contracts.db"
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000
    CHROMA_PERSIST_DIR: str = "./data/chroma"

    class Config:
        env_file = ".env"


settings = Settings()
