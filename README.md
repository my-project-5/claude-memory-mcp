# claude-memory-mcp

A lightweight MCP server that gives Claude Code persistent long-term memory across sessions.
Claude uses it to recall past decisions, store architectural findings, and avoid repeating solved problems.
The current prompts are primarily designed for the Software & System engineering jobs, but can be adjusted in your own CLAUDE.md. 

---

## How It Works

The server exposes five MCP tools that Claude calls automatically during conversations.
Memory is stored in a local SQLite database (`memory.db`) in the same directory as the server.

### Memory Types

| Type | Purpose |
|------|---------|
| **Episodic** | What happened in a session — decisions made, approaches tried, problems hit |
| **Semantic** | Distilled stable facts extracted from multiple episodes — architectural truths, constraints, preferences |

Episodic memories accumulate over time. When Claude notices the same fact repeated across several episodes, it calls `consolidate_tool` to distill them into one semantic memory. The source episodes are then hidden from future searches (but preserved in the DB).

### Search Behavior

Search matches the query string against `name`, `description`, and `tags` using **substring matching** — not vector similarity.
This means multi-word queries dilute the score. **Use single keywords** for reliable recall.

Semantic memories are returned before episodic ones. Consolidated episodes are excluded from search results by default.

---

## Files

```
claude-memory-mcp/
├── server.py        # MCP server — tool definitions
├── storage.py       # SQLite read/write logic
├── models.py        # Memory dataclass and MemoryType enum
├── memory.db        # SQLite database (auto-created on first run)
├── requirements.txt # Only dependency: mcp>=1.0.0
└── CLAUDE.md.example  # Paste this into your project's CLAUDE.md to activate memory
```

---

## Setup

**1. Install dependencies**

```bash
cd /path/to/claude-memory-mcp
python -m venv venv
venv/Scripts/activate      # Windows
# source venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

**2. Register the MCP server in Claude Code**

Add this to your `.mcp.json` (project-level) or Claude Code MCP settings.
Replace `/path/to/claude-memory-mcp` with the actual directory where you cloned the repo:

```json
{
  "mcpServers": {
    "memory": {
      "command": "/path/to/claude-memory-mcp/venv/Scripts/python.exe",
      "args": ["/path/to/claude-memory-mcp/server.py"]
    }
  }
}
```

**3. Add memory instructions to your project's CLAUDE.md**

Copy `CLAUDE.md.example` into your project's `CLAUDE.md`.
This tells Claude when and how to use the memory tools.

---

## MCP Tools Reference

### `find_memories_tool(query, memory_type?)`
Search memories by keyword. Returns id, type, name, description, and tags for each match.

- `query` — single keyword (multi-word queries miss results due to substring scoring)
- `memory_type` — optional: `"episodic"`, `"semantic"`, or omit for both

```
find_memories_tool("auth")
find_memories_tool("caching", memory_type="semantic")
```

### `get_memory_tool(memory_id)`
Fetch the full content of a memory by its id. Always call this after `find_memories_tool` to read the detail.

```
get_memory_tool("94370076-8894-4367-8002-b12df77deb48")
```

### `store_memory_tool(memory_type, name, description, content, tags)`
Save a new memory. If a memory with the same name already exists, it is updated in place.

- `memory_type` — `"episodic"` or `"semantic"`
- `name` — short unique identifier, e.g. `"Auth service JWT expiry constraint"`
- `description` — one sentence, shown in search results
- `content` — full detail, written to be useful months later with no other context
- `tags` — minimum 5 keywords covering all search angles

```
store_memory_tool(
  memory_type="semantic",
  name="Database connection pool sizing",
  description="Pool size must be set to 10+ under high load or requests start queuing",
  content="...",
  tags=["database", "pool", "performance", "connection", "scaling"]
)
```

### `delete_memory_tool(memory_id)`
Remove a memory permanently. Use when a decision was reversed or a task is complete and no longer relevant.

```
delete_memory_tool("94370076-8894-4367-8002-b12df77deb48")
```

### `consolidate_tool(episodic_ids, name, description, content, tags)`
Distill multiple episodic memories into one semantic memory.
The source episodes are marked `consolidated = true` and excluded from future searches.

```
consolidate_tool(
  episodic_ids=["id-1", "id-2", "id-3"],
  name="API rate limiting decisions",
  description="Stable facts about how rate limiting was designed across services",
  content="...",
  tags=["API", "rate", "limiting", "backend", "decisions"]
)
```

---

## Search Tips (Important)

The search uses simple substring matching — **not** semantic/vector similarity.

| Do | Don't |
|----|-------|
| `find_memories_tool("auth")` | `find_memories_tool("auth token expiry bug")` |
| Run 3+ parallel searches | Run one broad query |
| Search `"auth"`, `"token"`, `"JWT"` separately | Search `"JWT auth token expiry"` |

Always run at least 3 parallel single-keyword searches from different angles before concluding a memory doesn't exist.

---

## Database

`memory.db` is a plain SQLite file. You can inspect it directly:

```bash
sqlite3 memory.db "SELECT type, name, description FROM memories WHERE consolidated = 0;"
```

To reset all memory:

```bash
rm memory.db
# It will be recreated automatically on next server start
```
