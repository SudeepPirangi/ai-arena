from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openai_api_key: str
    opneai_embedding_model: str = "text-embedding-3-small"
    database_url: str
    collection_name: str = "langgraph_rag"
    allowed_origins: list[str] = ["http:localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
