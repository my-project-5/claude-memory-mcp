import sqlite3
import json
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional
from models import Memory, MemoryType


DB_PATH = Path(__file__).parent / "memory.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                content TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                consolidated INTEGER NOT NULL DEFAULT 0,
                source_episodic_ids TEXT NOT NULL DEFAULT '[]'
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_type ON memories(type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_consolidated ON memories(consolidated)")
        conn.commit()


def _row_to_memory(row: sqlite3.Row) -> Memory:
    return Memory(
        id=row["id"],
        type=MemoryType(row["type"]),
        name=row["name"],
        description=row["description"],
        content=row["content"],
        tags=json.loads(row["tags"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        consolidated=bool(row["consolidated"]),
        source_episodic_ids=json.loads(row["source_episodic_ids"]),
    )


def store_memory(memory: Memory) -> Memory:
    now = datetime.utcnow().isoformat()
    if memory.id is None:
        memory.id = str(uuid.uuid4())
        memory.created_at = now
    memory.updated_at = now

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO memories (id, type, name, description, content, tags, created_at, updated_at, consolidated, source_episodic_ids)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                description=excluded.description,
                content=excluded.content,
                tags=excluded.tags,
                updated_at=excluded.updated_at,
                consolidated=excluded.consolidated,
                source_episodic_ids=excluded.source_episodic_ids
        """, (
            memory.id,
            memory.type.value,
            memory.name,
            memory.description,
            memory.content,
            json.dumps(memory.tags),
            memory.created_at if isinstance(memory.created_at, str) else memory.created_at.isoformat(),
            memory.updated_at,
            int(memory.consolidated),
            json.dumps(memory.source_episodic_ids),
        ))
        conn.commit()
    return memory


def get_memory(memory_id: str) -> Optional[Memory]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
    return _row_to_memory(row) if row else None


def find_memories(query: str, memory_type: Optional[MemoryType] = None, include_consolidated: bool = False) -> list[Memory]:
    """Search memories by matching query against name, description, and tags."""
    query_lower = query.lower()

    with get_connection() as conn:
        if memory_type:
            rows = conn.execute(
                "SELECT * FROM memories WHERE type = ? AND consolidated = ?",
                (memory_type.value, int(include_consolidated))
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memories WHERE consolidated = ?",
                (int(include_consolidated),)
            ).fetchall()

    results = []
    for row in rows:
        memory = _row_to_memory(row)
        # Match against name, description, and tags
        searchable = " ".join([
            memory.name.lower(),
            memory.description.lower(),
            " ".join(t.lower() for t in memory.tags)
        ])
        if query_lower in searchable or any(query_lower in tag.lower() for tag in memory.tags):
            results.append(memory)

    # Sort: semantic first, then by updated_at descending
    results.sort(key=lambda m: (m.type != MemoryType.SEMANTIC, m.updated_at), reverse=False)
    return results


def delete_memory(memory_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        conn.commit()
    return cursor.rowcount > 0


def get_consolidation_candidates(min_shared_tags: int = 5, min_cluster_size: int = 3) -> list[list[Memory]]:
    """
    Find clusters of non-consolidated episodic memories that share enough tags
    to be worth consolidating into a semantic memory.
    Uses union-find on tag overlap: two memories are connected if they share >= min_shared_tags tags.
    Returns clusters of size >= min_cluster_size.
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM memories WHERE type = ? AND consolidated = 0",
            (MemoryType.EPISODIC.value,)
        ).fetchall()

    memories = [_row_to_memory(row) for row in rows]
    if len(memories) < min_cluster_size:
        return []

    tag_sets = [set(t.lower() for t in m.tags) for m in memories]
    n = len(memories)

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        parent[find(x)] = find(y)

    for i in range(n):
        for j in range(i + 1, n):
            if len(tag_sets[i] & tag_sets[j]) >= min_shared_tags:
                union(i, j)

    components: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        components[find(i)].append(i)

    return [
        [memories[i] for i in indices]
        for indices in components.values()
        if len(indices) >= min_cluster_size
    ]


def consolidate(episodic_ids: list[str], name: str, description: str, content: str, tags: list[str]) -> Memory:
    """Create a semantic memory from episodic ones and mark episodes as consolidated."""
    semantic = Memory(
        type=MemoryType.SEMANTIC,
        name=name,
        description=description,
        content=content,
        tags=tags,
        source_episodic_ids=episodic_ids,
    )
    store_memory(semantic)

    with get_connection() as conn:
        for ep_id in episodic_ids:
            conn.execute("UPDATE memories SET consolidated = 1 WHERE id = ?", (ep_id,))
        conn.commit()

    return semantic