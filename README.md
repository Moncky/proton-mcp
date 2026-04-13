# ProtonMail MCP Server

An [MCP](https://modelcontextprotocol.io/) server that connects to ProtonMail via [Proton Bridge](https://proton.me/mail/bridge) (IMAP), giving Claude (or any MCP client) tools to search, read, and organize your email.

**No email is ever deleted.** If the AI tries to move messages to Trash, they're redirected to a `SuggestedDelete` folder for human review.

## Prerequisites

- **Proton Bridge** running locally with IMAP enabled (default: `localhost:1143`)
- A Proton Bridge generated password (not your Proton account password)
- **Docker** (recommended) or **Python 3.11+**

## Setup

Create a `.env` file from the example:

```bash
cp .env.example .env
```

Fill in your Proton Bridge credentials:

```env
PROTON_BRIDGE_HOST=127.0.0.1
PROTON_BRIDGE_IMAP_PORT=1143
PROTON_BRIDGE_USERNAME=you@protonmail.com
PROTON_BRIDGE_PASSWORD=your-bridge-generated-password
```

### Docker (recommended)

```bash
docker build -t protonmail-mcp .
```

### Python (local)

```bash
git clone https://github.com/YOUR_USERNAME/emailthing.git
cd emailthing
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Usage

### Run standalone

**Docker:**

```bash
# Proton Bridge runs on the host, so use host.docker.internal instead of 127.0.0.1
docker run -i --rm --env-file .env \
  -e PROTON_BRIDGE_HOST=host.docker.internal \
  protonmail-mcp
```

**Python:**

```bash
protonmail-mcp
```

The server communicates over stdio using the MCP protocol.

### Configure in Claude Code

Add to `~/.claude/claude_code_config.json`:

**Docker:**

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "--env-file", "/path/to/emailthing/.env",
        "-e", "PROTON_BRIDGE_HOST=host.docker.internal",
        "protonmail-mcp"
      ]
    }
  }
}
```

**Python:**

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "/path/to/emailthing/.venv/bin/protonmail-mcp",
      "env": {
        "PROTON_BRIDGE_HOST": "127.0.0.1",
        "PROTON_BRIDGE_IMAP_PORT": "1143",
        "PROTON_BRIDGE_USERNAME": "you@protonmail.com",
        "PROTON_BRIDGE_PASSWORD": "your-bridge-password"
      }
    }
  }
}
```

Alternatively, omit the `env` block and use a `.env` file in the project root.

### Configure in Claude Desktop

Add to your Claude Desktop config (`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

**Docker:**

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "--env-file", "/path/to/emailthing/.env",
        "-e", "PROTON_BRIDGE_HOST=host.docker.internal",
        "protonmail-mcp"
      ]
    }
  }
}
```

**Python:**

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "/path/to/emailthing/.venv/bin/protonmail-mcp"
    }
  }
}
```

### Configure in LM Studio

LM Studio 0.3+ has built-in MCP support. In the LM Studio app:

1. Open **Settings → MCP Servers**
2. Click **Add Server** and set:
   - **Name**: `protonmail`
   - **Command**: `docker`
   - **Args**: `run -i --rm --env-file /path/to/emailthing/.env -e PROTON_BRIDGE_HOST=host.docker.internal protonmail-mcp`
   - **Transport**: `stdio`
3. Start a chat with a model that supports tool calling — the email tools will appear automatically

Alternatively, edit `~/.lmstudio/config.json` directly:

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "--env-file", "/path/to/emailthing/.env",
        "-e", "PROTON_BRIDGE_HOST=host.docker.internal",
        "protonmail-mcp"
      ]
    }
  }
}
```

### Configure with Ollama (via Open WebUI)

[Open WebUI](https://github.com/open-webui/open-webui) supports MCP servers alongside Ollama models. After installing Open WebUI:

1. Go to **Admin Settings → Tools → MCP Servers**
2. Add a new server with:
   - **Command**: `/path/to/emailthing/.venv/bin/protonmail-mcp`
   - **Transport**: `stdio`
3. The tools will be available to any Ollama model that supports tool calling (e.g. `llama3.1`, `qwen2.5`, `mistral`)

### Configure with Ollama (via mcp-bridge)

If you're using Ollama directly without Open WebUI, you can use [mcp-bridge](https://github.com/nicholaschenai/mcp-bridge) or a similar MCP-to-OpenAI adapter to expose the tools over an OpenAI-compatible API:

```bash
pip install mcp-bridge
```

Create a `bridge-config.json`:

```json
{
  "mcpServers": {
    "protonmail": {
      "command": "/path/to/emailthing/.venv/bin/protonmail-mcp"
    }
  }
}
```

Then run the bridge and point your Ollama client at it — see the mcp-bridge docs for details.

### Configure with Ollama (manual / custom script)

For a minimal setup without extra tooling, you can call the MCP server from a Python script that brokers between Ollama and the tools:

```python
import subprocess, json, requests

# Start the MCP server as a subprocess
proc = subprocess.Popen(
    ["/path/to/emailthing/.venv/bin/protonmail-mcp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE
)

# Send MCP JSON-RPC to list tools, call tools, etc.
# Then pass tool descriptions + results to Ollama via its /api/chat endpoint
# with the "tools" parameter.
```

See the [MCP specification](https://spec.modelcontextprotocol.io/) and [Ollama tool calling docs](https://ollama.com/blog/tool-support) for the full protocol details.

## Recommended Local Models

This server relies on tool/function calling, so you need a model that handles structured tool use well. The [Qwen3](https://huggingface.co/collections/Qwen/qwen3-67dd247413d9cfa1d2eb0c6c) family leads at every size tier in 2026; Llama 4's MoE variants are excellent alternatives with strong ecosystem support.

> **Note on Mistral Small**: Mistral Small 4 (March 2026) scores poorly (~42%) on tool-calling benchmarks despite its size. Skip it for this use case.

| Model | VRAM (Q4_K_M) | Tool Calling | Notes |
|-------|---------------|--------------|-------|
| [Qwen3-72B](https://huggingface.co/Qwen/Qwen3-72B) | ~40 GB | Excellent | Best dense local model; strong tool reliability |
| [Llama-4-Maverick](https://huggingface.co/meta-llama/Llama-4-Maverick-17B-128E-Instruct) | ~24 GB | Excellent | 400B MoE, only ~40B active per token — fast at 24 GB |
| [Qwen3-30B-A3B](https://huggingface.co/Qwen/Qwen3-30B-A3B) | ~18 GB | Excellent | MoE sweet spot — only 3B active, very fast inference |
| [Qwen3-32B](https://huggingface.co/Qwen/Qwen3-32B) | ~20 GB | Excellent | Dense; **best bang for buck** on 24 GB+ Macs |
| [Llama-4-Scout](https://huggingface.co/meta-llama/Llama-4-Scout-17B-16E-Instruct) | ~12 GB | Very good | 109B MoE, 17B active — remarkable value at 12 GB |
| [Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) | ~9 GB | Very good | Reliable tool calling at a comfortable VRAM budget |
| [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | ~5 GB | Very good | Surprisingly strong — Qwen3.5 4B hits 97%+ in tool evals |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | ~3 GB | Excellent | Outperforms much larger models on structured tool use |

**Recommendation by machine:**
- **64 GB+**: **Qwen3-32B** or **Qwen3-30B-A3B** (MoE, faster) at Q4_K_M — plenty of headroom
- **32 GB**: **Llama 4 Scout** (~12 GB) or **Qwen3-14B** (~9 GB) — Qwen3-32B's ~20 GB leaves too little room for the OS and KV cache
- **16 GB**: **Qwen3-8B** (~5 GB) or **Qwen3.5-4B** (~3 GB)
- **Tight on VRAM**: **Qwen3.5-4B** is a genuine surprise — it outscores models 4× its size on tool-calling benchmarks

## Tools

| Tool | Description |
|------|-------------|
| `list_folders` | List all IMAP folders with flags and delimiter |
| `create_folder` | Create a new folder (no-op if it exists) |
| `list_emails` | List emails in a folder with pagination (newest first) |
| `search_emails` | Search by sender, subject, date range, read/unread status |
| `read_email` | Read full email content by UID (prefers plain text, falls back to HTML) |
| `get_email_stats` | Get message count and unread count for every folder |
| `move_emails` | Move specific emails (by UID) to a target folder |
| `bulk_move_emails` | Move emails matching search criteria (batched, with safety limit) |

## Delete Protection

Both move tools enforce a safety rule: if the target folder matches a trash-like name (`Trash`, `Deleted`, `Deleted Items`, `Bin`, `Delete`), the emails are moved to `SuggestedDelete` instead. This folder is auto-created on first use.

This means the AI can suggest deletions, but a human always makes the final call.

## Logging

Logs are written to `mcp.log` in the project root by default. In Docker, logs go to stderr. Configure via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `PROTONMAIL_MCP_LOG` | `mcp.log` (project root) | Log file path |
| `PROTONMAIL_MCP_LOG_LEVEL` | `DEBUG` | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

## Architecture

```
src/protonmail_mcp/
  server.py          # FastMCP entrypoint, config loading
  imap_pool.py       # Async connection pool (3 connections, health checks)
  tools/
    folders.py       # list_folders, create_folder
    emails.py        # list_emails, search_emails, read_email, get_email_stats
    move.py          # move_emails, bulk_move_emails
```

IMAP operations use `imapclient` (synchronous) wrapped in `asyncio.to_thread`. The connection pool maintains up to 3 connections behind a semaphore, with NOOP health checks and automatic reconnection.

## ProtonBridge TLS Note

ProtonBridge uses STARTTLS with a self-signed certificate on localhost. The server connects with `check_hostname=False` and `verify_mode=CERT_NONE` — this is safe because the connection is to `127.0.0.1` only.

## License

MIT
