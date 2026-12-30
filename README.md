# AETHER AI

AETHER AI is a personal intelligence and automation service built with the Model Context Protocol (MCP).

## Current capabilities
- MCP status, UTC time, greeting, and AI-provider status tools.
- `ask_ai` with Groq and Gemini provider selection/fallback.
- Safe agent task planning, task lookup, explicit approval recording, and local SQLite memory.
- Public `/health` endpoint for Render health checks.
- Bearer-token authentication for MCP requests.

## Agent core safety boundary
The agent core records plans and memory. It does **not** execute arbitrary shell commands, place trades, publish social posts, spend money, or send messages. Recording approval only changes task state; a separate permissioned integration is required to perform an action.

Memory is stored in SQLite. Set `AETHER_DB_PATH` to a persistent disk path in production if memory must survive redeploys. Do not store passwords, API keys, bearer tokens, or other secrets in memory.

## Run locally
```bash
python -m venv .venv
pip install -r requirements.txt
export MCP_API_TOKEN="replace-with-a-long-random-secret"
python server.py
```
The server listens on port `10000` by default, or the port provided by `PORT`.

## Render configuration
Configure provider keys in Render Dashboard → service → Environment:
- `GROQ_API_KEY` (optional)
- `GEMINI_API_KEY` (optional; `GOOGLE_API_KEY` is also accepted)
- `MCP_API_TOKEN` (required for MCP requests)
- `INDIANAPI_KEY` (optional; Free/Hobby plan uses `https://stock.indianapi.in`)
- `COINGECKO_API_KEY` (optional; Demo API key)
- `TAVILY_API_KEY` (optional)
- `INDIANAPI_BASE_URL` (optional; defaults to Free/Hobby host)
- `INDIANAPI_KEY_HEADER` (optional; defaults to `x-api-key` if provider account documentation specifies a different header, override it here)
- `AETHER_DB_PATH` (optional; use a mounted persistent-disk path)

Never commit keys/tokens. The `/health` endpoint is public; MCP requests require `Authorization: Bearer <MCP_API_TOKEN>`.

## Data integrations
- CoinGecko Demo API: crypto spot quotes using the documented `x-cg-demo-api-key` header.
- IndianAPI: company quotes through `/stock?name=...`; Free/Hobby base host is `stock.indianapi.in`. API key header is configurable as `INDIANAPI_KEY_HEADER` because the public endpoint guide does not clearly specify the header name.
- Tavily: live web/news search with bearer authentication. Used by web search, finance news, gaming news/updates, and on-demand briefing.
- Nifty index/session status remains unavailable until a documented index/session endpoint is configured.
- No brokerage orders, automated trades, social publishing, reminders, or scheduled notifications are enabled.

## MCP endpoint
`https://aether-ai-n89u.onrender.com/mcp`

## Existing agent-core tools
- `get_status`, `get_current_time`, `greet_user`, `get_ai_status`
- `ask_ai(prompt, provider)`
- `agent_plan(request)`, `agent_task_status(task_id)`, `agent_approve_task(task_id)`
- `remember_fact(content, category)`, `recall_memory(query, limit)`

## Social Media Manager
The feature branch adds 13 tools for **Instagram and YouTube only**. Account reads, analytics, comments, live trend research and publishing still require official OAuth/API adapters. Publishing remains blocked.

Facebook and TikTok are not supported in this version. Credentials belong in protected environment secrets, never source control or SQLite. A credential being present does not prove an API connection works.

## Planned tool groups
The feature branch registers all 62 tools (10 existing core tools plus 52 new tools across Social, Finance/Trading, Gaming, Core Intelligence and Safety/Control).

## Tests
```bash
python -m unittest -v
```

## Private Neon Object Storage (Staging integration in progress)

AETHER's storage adapter uses Neon Object Storage through its S3-compatible API and Python's `boto3` client. Configure these environment variables in the target AETHER service (never commit them):

- `AETHER_STORAGE_BUCKET` — private bucket name (Staging test bucket: `uploads`).
- `AWS_ENDPOINT_URL_S3` — branch-specific Neon S3 endpoint.
- `AWS_REGION` — branch region.
- `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` — branch-scoped Neon credentials.

The adapter stores file bytes in the private bucket and owner-scoped metadata (object key, filename, content type, byte count, SHA-256, creation time) in PostgreSQL/SQLite. MCP access is profile-scoped; download links are short-lived (60–3600 seconds). Uploads are capped at 10 MiB. No delete tool is exposed in this first iteration. The Staging bucket has been independently tested with a real upload, listing, and read-back; application credentials and live MCP upload calls still require Staging configuration and verification.
