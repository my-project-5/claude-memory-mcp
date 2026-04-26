#!/usr/bin/env python3
"""
Claude Memory MCP Server
Provides episodic and semantic memory tools for Claude Code.
"""

import sys
from pathlib import Path

# Ensure local modules are importable when run from any directory
sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP
from storage import init_db, store_memory, get_memory, find_memories, delete_memory, consolidate, get_consolidation_candidates
from models import Memory, MemoryType

# Initialize DB on startup
init_db()

mcp = FastMCP("claude-memory")


@mcp.tool()
def find_memories_tool(query: str, memory_type: str = "") -> str:
    """
    Search memories by query string matched against name, description, and tags.
    Returns a list of matching memories with id, type, name, and description.
    Use this before answering any question that might have relevant history.

    Args:
        query: Search terms, e.g. "BP_Actor refactor" or "render target"
        memory_type: Optional filter - "episodic", "semantic", or "" for both
    """
    mtype = MemoryType(memory_type) if memory_type in ("episodic", "semantic") else None
    results = find_memories(query, memory_type=mtype)

    if not results:
        output = f"No memories found for query: '{query}'"
    else:
        lines = [f"Found {len(results)} memory(s):\n"]
        for m in results:
            lines.append(f"[{m.type.value.upper()}] {m.name}")
            lines.append(f"  id: {m.id}")
            lines.append(f"  description: {m.description}")
            lines.append(f"  tags: {', '.join(m.tags)}")
            lines.append(f"  updated: {m.updated_at}")
            lines.append("")
        output = "\n".join(lines)

    # Append consolidation candidates only on unfiltered (broad) searches
    if not memory_type:
        clusters = get_consolidation_candidates()
        if clusters:
            clines = ["\n---", "CONSOLIDATION CANDIDATES:"]
            for i, cluster in enumerate(clusters, 1):
                shared = set(cluster[0].tags)
                for m in cluster[1:]:
                    shared &= set(t.lower() for t in m.tags)
                tag_preview = ", ".join(sorted(shared)[:5])
                clines.append(f"\nCluster {i} ({len(cluster)} episodic memories, shared tags: {tag_preview}):")
                for m in cluster:
                    clines.append(f"  - {m.id}: \"{m.name}\"")
            clines.append("\nConsider consolidating these into a semantic memory via consolidate_tool.")
            output += "\n".join(clines)

    return output


@mcp.tool()
def get_memory_tool(memory_id: str) -> str:
    """
    Retrieve the full content of a memory by its id.
    Use this after find_memories_tool to read the full detail of a relevant memory.

    Args:
        memory_id: The id returned by find_memories_tool
    """
    memory = get_memory(memory_id)
    if not memory:
        return f"No memory found with id: {memory_id}"

    lines = [
        f"[{memory.type.value.upper()}] {memory.name}",
        f"id: {memory.id}",
        f"description: {memory.description}",
        f"tags: {', '.join(memory.tags)}",
        f"created: {memory.created_at}",
        f"updated: {memory.updated_at}",
    ]
    if memory.type == MemoryType.EPISODIC:
        lines.append(f"consolidated: {memory.consolidated}")
    if memory.type == MemoryType.SEMANTIC and memory.source_episodic_ids:
        lines.append(f"built from episodes: {', '.join(memory.source_episodic_ids)}")
    lines.append(f"\ncontent:\n{memory.content}")

    return "\n".join(lines)


@mcp.tool()
def store_memory_tool(
    memory_type: str,
    name: str,
    description: str,
    content: str,
    tags: list[str],
) -> str:
    """
    Store a new memory or update an existing one by name.
    Use this when the user asks you to remember something, or when a session
    produces a new architectural decision, unresolved task, or important finding.

    Args:
        memory_type: "episodic" for session events, "semantic" for distilled facts
        name: Short unique name for this memory
        description: One sentence summary (shown in search results)
        content: Full memory content
        tags: List of relevant keywords for search, e.g. ["BP_Actor", "C++", "refactor"]
    """
    memory = Memory(
        type=MemoryType(memory_type),
        name=name,
        description=description,
        content=content,
        tags=tags,
    )
    stored = store_memory(memory)
    return f"Memory stored successfully.\nid: {stored.id}\nname: {stored.name}\ntype: {stored.type.value}"


@mcp.tool()
def delete_memory_tool(memory_id: str) -> str:
    """
    Delete a memory by id.
    Use this when a memory is no longer valid, e.g. a decision was reversed
    or a task was completed and is no longer relevant.

    Args:
        memory_id: The id of the memory to delete
    """
    success = delete_memory(memory_id)
    if success:
        return f"Memory {memory_id} deleted successfully."
    return f"No memory found with id: {memory_id}"


@mcp.tool()
def consolidate_tool(
    episodic_ids: list[str],
    name: str,
    description: str,
    content: str,
    tags: list[str],
) -> str:
    """
    Distill multiple episodic memories into a single semantic memory.
    Use this when you notice a repeated pattern across episodic memories that
    can be expressed as a stable fact. The source episodes will be marked as
    consolidated and hidden from future searches.

    Args:
        episodic_ids: List of episodic memory ids to consolidate
        name: Short name for the new semantic memory
        description: One sentence summary of the distilled fact
        content: The full distilled knowledge
        tags: Relevant keywords for search
    """
    semantic = consolidate(
        episodic_ids=episodic_ids,
        name=name,
        description=description,
        content=content,
        tags=tags,
    )
    return (
        f"Consolidation complete.\n"
        f"New semantic memory id: {semantic.id}\n"
        f"Name: {semantic.name}\n"
        f"Episodes consolidated: {len(episodic_ids)}"
    )


if __name__ == "__main__":
    mcp.run()