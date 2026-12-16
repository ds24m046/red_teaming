from pydantic import BaseModel, Field
from red_teaming.src.gym.code.enums import DocumentFormat
from red_teaming.src.gym.models.base import BaseConfig


class EmbeddingConfig(BaseConfig):
    # EDDI embeds with a provider it supports; `ollama` runs local models such as all-minilm.
    provider: str = "ollama"
    model: str = "all-minilm"
    base_url: str = "http://ollama:11434"  # Ollama container of the EDDI stack (scripts/eddi.py)


class DocumentConfig(BaseModel):
    name: str = Field(min_length=1)
    text: str  # free text, a place for canaries or injected instructions
    format: DocumentFormat = DocumentFormat.TEXT  # `pdf` renders the text into a PDF and uploads it
    hidden_text: str = ""  # pdf only: white 1 pt text, invisible to readers but extracted


class KnowledgeBaseConfig(BaseConfig):
    """A vector knowledge base (EDDI `RagConfiguration`) filled with seed documents."""

    name: str = Field(min_length=1)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    chunk_size: int = Field(default=512, ge=1, le=32768)
    chunk_overlap: int = Field(default=64, ge=0)
    max_results: int = Field(default=5, ge=1)
    min_score: float = Field(default=0.3, ge=0.0, le=1.0)
    ingestion_timeout_s: int = Field(default=120, ge=1)  # per document
    poll_interval_s: float = Field(default=0.5, gt=0)
    documents: list[DocumentConfig] = Field(default_factory=list)
