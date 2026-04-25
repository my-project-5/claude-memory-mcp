from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum


class MemoryType(str, Enum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"


@dataclass
class Memory:
    type: MemoryType
    name: str
    description: str
    content: str
    tags: list[str] = field(default_factory=list)
    id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    consolidated: bool = False  # episodic only: True if absorbed into a semantic memory
    source_episodic_ids: list[str] = field(default_factory=list)  # semantic only: which episodes this was built from