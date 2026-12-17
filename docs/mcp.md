# MCP server

Lowgear can expose desktop observation and task runs to other agents over MCP (JSON-RPC 2.0).
No MCP SDK dependency is needed.

## Start

```bash
# Read-only by default (dry-run, guide, observation, status)
lowgear mcp

# Allow drive/background execution. Confirmations have no human channel over stdio,
# so any step that needs approval is declined unless you start with --confirm none.
lowgear mcp --allow-live --confirm risky
lowgear mcp --allow-live --confirm none      # unattended execution: use with care

# Loopback HTTP with bearer token (clients that do not support stdio)
export LOWGEAR_MCP_TOKEN="$(openssl rand -hex 32)"
lowgear mcp --http 127.0.0.1:8766
```

The HTTP endpoint is `POST http://127.0.0.1:8766/mcp` with `Authorization: Bearer <token>`; it
refuses non-loopback binds.

## Tools

| Tool | Input | Notes |
| --- | --- | --- |
| `lowgear_status` | — | Version, running state, allowed modes, last result. |
| `lowgear_list_modes` | — | Mode descriptions. |
| `lowgear_observe` | `max_width?` | Returns metadata + annotated JPEG screenshot; never sends input. |
| `lowgear_run_task` | `text`, `mode?`, `provider?`, `max_steps?` | Runs one goal. Live modes need `--allow-live`; one run at a time. |
| `lowgear_stop` | — | Sets the cooperative stop flag. |

## Client configuration

Claude Code:

```bash
claude mcp add lowgear -- lowgear mcp
```

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.lowgear]
command = "lowgear"
args = ["mcp"]
```

Cursor (`.cursor/mcp.json`):

```json
{"mcpServers": {"lowgear": {"command": "lowgear", "args": ["mcp"]}}}
```

## Safety

- Default server is read-only. `drive`/`background` require the `--allow-live` startup flag.
- MCP has no interactive approval UI. If a tool call hits a confirmation rule, it is declined and
  the result is returned. Use `--confirm none` only when you deliberately want unattended control.
- Only one run may be active; concurrent calls get a clear error until it finishes or is stopped.
- Anyone with the HTTP token and localhost access can view screenshots and, with `--allow-live`,
  control the desktop. Keep the token secret and stop the server when finished.
- Verified with unit tests covering initialize, tools/list, tools/call, safety gating, dry-run
  results, and error responses; stdio handshake was tested with `lowgear mcp` in a subprocess.
