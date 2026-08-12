"""Environment-driven configuration. Every knob has a safe default except secrets."""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # database
    postgres_user: str = "smg"
    postgres_password: str = ""
    postgres_db: str = "smg"
    postgres_host: str = "localhost"
    postgres_port: int = 55433

    # auth
    root_token: str = ""

    # embeddings
    voyage_api_key: str = ""
    voyage_model: str = "voyage-4"
    embed_dim: int = 1024
    voyage_max_tokens_per_run: int = 50_000_000

    # extraction
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-4-5"
    # opt-in: entity/fact extraction makes a paid Claude call per chunk, so it
    # is off unless explicitly enabled with a key present. Ingest stays keyless
    # by default and never surprises the operator with an external API call.
    extraction_enabled: bool = False

    # retrieval
    rrf_k: int = 60
    lanes: str = "vector,lexical,fuzzy,graph,literal"
    # cross-encoder rerank of the fused top candidates: scores query-document
    # pairs directly, catching fine relevance cosine blurs. Needs the Voyage
    # key; off by default so keyless/CI runs are unaffected.
    rerank_enabled: bool = False
    rerank_model: str = "rerank-2.5"
    rerank_top_n: int = 30  # how many fused candidates to send to the reranker
    # skip the reranker when fusion is already confident: if the top hit's
    # cosine is at least this, the expensive per-query rerank call is not made.
    # 0 = always rerank. Cuts latency on easy queries, keeps the boost on hard.
    rerank_skip_above_cosine: float = 0.0

    log_level: str = "INFO"

    @property
    def dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def enabled_lanes(self) -> list[str]:
        return [lane.strip() for lane in self.lanes.split(",") if lane.strip()]


@lru_cache
def settings() -> Settings:
    return Settings()
