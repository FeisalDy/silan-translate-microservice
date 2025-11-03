import sys
sys.path.insert(0, r'./')
from dataclasses import dataclass, asdict, fields
from typing import Dict, List

from .config import Config


@dataclass
class NovelTranslationConfig(Config):
    """Configuration schema for novel, volume, and chapter translation payloads."""

    qas_id: str
    entity_type: str
    entity_id: str
    source_translation_id: str
    source_lang: str
    target_lang: str
    title: str
    description: str = ""
    content: str = ""
    metadata: Dict[str, str] = None

    def __post_init__(self) -> None:
        if self.metadata is None:
            self.metadata = {}
        # Ensure optional text fields default to empty strings to simplify downstream handling.
        self.description = self.description or ""
        self.content = self.content or ""
        # Pre-populate commonly used metadata keys if they are not already defined.
        self.metadata.setdefault("entity_type", self.entity_type)
        self.metadata.setdefault("entity_id", self.entity_id)

    @property
    def __repr__(self) -> str:
        preview_bits = [
            f"Example: {self.qas_id}",
            f"Entity: {self.entity_type} ({self.entity_id})",
            f"Lang: {self.source_lang} -> {self.target_lang}",
        ]
        if self.title:
            preview_bits.append(f"Title: {self.title[:60]}")
        if self.description:
            preview_bits.append(f"Description: {self.description[:60]}")
        if self.content:
            preview_bits.append(f"Content: {self.content[:60]}")
        return " | ".join(preview_bits)

    @property
    def get_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def get_keys(cls) -> List[str]:
        return [field.name for field in fields(cls)]
