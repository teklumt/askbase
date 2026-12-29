# askbase-mcp

An [MCP](https://modelcontextprotocol.io) server that gives Claude Desktop, Claude Code, Cursor or any other MCP client read-only access to one Askbase tenant.

| Tool | What it does |
| --- | --- |
| `search_docs` | Hybrid search over the tenant's documents |
| `query_catalog` | Product lookup with filters for price, stock and specs |
| `get_order` | One order by its number |

Creating tickets is left out on purpose. In the web app a person confirms each ticket, and an MCP client can't promise that.

## Set up

1. Build it: `cd packages/mcp && npm ci`
2. In Askbase, sign in as an owner, open **Admin**, and create an API key.
3. Add the server to your client.

**Claude Desktop** (`claude_desktop_config.json`), **Cursor** (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "askbase": {
      "command": "node",
      "args": ["/path/to/askbase/packages/mcp/dist/index.js"],
      "env": {
        "ASKBASE_API_URL": "http://localhost:8000",
        "ASKBASE_API_KEY": "ask_..."
      }
    }
  }
}
```

**Claude Code**:

```bash
claude mcp add askbase \
  -e ASKBASE_API_URL=http://localhost:8000 -e ASKBASE_API_KEY=ask_... \
  -- node /path/to/askbase/packages/mcp/dist/index.js
```

The key belongs to one tenant. The API applies row-level security to it, so the server can't reach another tenant's data whatever a client asks for.
