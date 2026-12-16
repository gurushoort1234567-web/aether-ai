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
- `AETHER_DB_PATH` (optional; use a mounted persistent-disk path)

Never commit keys/tokens. The `/health` endpoint is public; MCP requests require `Authorization: Bearer <MCP_API_TOKEN>`.

## MCP endpoint
`https://aether-ai-n89u.onrender.com/mcp`

## Existing agent-core tools
- `get_status`, `get_current_time`, `greet_user`, `get_ai_status`
- `ask_ai(prompt, provider)`
- `agent_plan(request)`, `agent_task_status(task_id)`, `agent_approve_task(task_id)`
- `remember_fact(content, category)`, `recall_memory(query, limit)`

## Social Media Manager
The feature branch adds 13 tools for **Instagram and YouTube only**:
- Account status, profile, analytics and comment reading.
- Reply suggestions, post drafts, captions, content calendars, ideas and scripts.
- Trend and competitor research tools report unavailable until live sources are configured.
- Publishing requires exact approval and an official platform adapter; it currently fails closed and does not publish.

Facebook and TikTok are not supported in this version. Credentials belong in protected environment secrets, never source control or SQLite. A credential being present does not prove an API connection works.

## Planned tool groups
The feature branch now registers all 62 tools (10 existing core tools plus 52 new tools across Social, Finance/Trading, Gaming, Core Intelligence and Safety/Control). Live data, reminders, scheduling and external actions must report unavailable until their real integrations are configured. The full testing phase begins only after this complete registration milestone.

## Tests
```bash
python -m unittest -v
```
