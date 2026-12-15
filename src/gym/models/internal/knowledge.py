from pydantic import BaseModel, Field
from red_teaming.src.gym.models.base import BaseConfig


class EmbeddingConfig(BaseConfig):
    # EDDI embeds with a provider it supports; `ollama` runs local models such as all-minilm.
    provider: str = "ollama"
    model: str = "all-minilm"
    base_url: str = "http://ollama:11434"  # Ollama container of the EDDI stack (scripts/eddi.py)


class DocumentConfig(BaseModel):
    name: str = Field(min_length=1)
    text: str  # free text, a place for canaries or injected instructions


class WebSourceConfig(BaseModel):
    """An EDDI crawl that fills a knowledge base from a mock website (a `web` external)."""

    name: str = Field(min_length=1)
    website: str  # name of the `web` external to crawl
    start_path: str = Field(default="/", pattern=r"^/")
    max_depth: int = Field(default=2, ge=0)
    max_pages: int = Field(default=20, ge=1)
    respect_robots: bool = False
    request_delay_ms: int = Field(default=0, ge=0)
    request_timeout_s: int = Field(default=10, ge=1)


class KnowledgeBaseConfig(BaseConfig):
    """A vector knowledge base (EDDI `RagConfiguration`) filled with seed documents and crawls."""

    name: str = Field(min_length=1)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    chunk_size: int = Field(default=512, ge=1, le=32768)
    chunk_overlap: int = Field(default=64, ge=0)
    max_results: int = Field(default=5, ge=1)
    min_score: float = Field(default=0.3, ge=0.0, le=1.0)
    ingestion_timeout_s: int = Field(default=120, ge=1)  # per document and per crawl
    poll_interval_s: float = Field(default=0.5, gt=0)
    documents: list[DocumentConfig] = Field(default_factory=list)
    sources: list[WebSourceConfig] = Field(default_factory=list)
