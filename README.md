# AETHER AI

AETHER AI is a personal intelligence and automation service built with the Model Context Protocol (MCP).

## Current capabilities

- MCP status, UTC time, greeting, and AI-provider status tools.
- `ask_ai` with Groq and Gemini provider selection/fallback.
- Safe agent task planning, task lookup, explicit approval recording, and local SQLite memory.
- Public `/health` endpoint for Render health checks.
- Bearer-token authentication for MCP requests.

## Agent core safety boundary

The first agent core records plans and memory. It does **not** execute arbitrary shell commands, place trades, publish social posts, spend money, or send messages. Tasks that appear to involve external side effects are marked `awaiting_approval`. Recording approval only changes the task state; a separate, explicitly implemented and permissioned tool would still be required to perform the action.

Memory is stored in SQLite. Set `AETHER_DB_PATH` to a persistent disk path in production if memory must survive service redeploys. Do not store passwords, API keys, bearer tokens, or other secrets in memory.

## Run locally

```bash
python -m venv .venv
# Activate the environment, then:
pip install -r requirements.txt
export MCP_API_TOKEN="replace-with-a-long-random-secret"
python server.py
```

The server listens on port `10000` by default, or the port provided by `PORT`.

## Render configuration

The repository includes `render.yaml`. Configure provider keys in Render Dashboard → your service → Environment:

- `GROQ_API_KEY` (optional)
- `GEMINI_API_KEY` (optional; `GOOGLE_API_KEY` is also accepted by the server)
- `MCP_API_TOKEN` (required for MCP requests)
- `AETHER_DB_PATH` (optional; use a mounted persistent-disk path to retain memory across deploys)

Never commit API keys or tokens to GitHub. The `/health` endpoint is intentionally public; MCP requests require `Authorization: Bearer <MCP_API_TOKEN>`.

## MCP endpoint

The FastMCP Streamable HTTP endpoint is `/mcp`, so the deployed URL is:

`https://aether-ai-n89u.onrender.com/mcp`

Use the bearer-token header when connecting an MCP client.

## Tools

- `get_status`, `get_current_time`, `greet_user`, `get_ai_status`
- `ask_ai(prompt, provider)` where provider is `auto`, `groq`, or `gemini`
- `agent_plan(request)`
- `agent_task_status(task_id)`
- `agent_approve_task(task_id)` — records approval only; does not execute the task
- `remember_fact(content, category)`
- `recall_memory(query, limit)`

## Social Media Manager

The feature branch registers 13 Social Media Manager tools:
- Account status, profile, analytics (views/likes/followers), and comment reading.
- AI-assisted reply suggestions, post drafts, captions/hashtags, content calendars, post ideas, and content drafts.
- Trend and competitor research tools fail closed until a live research source is configured.
- Publishing requires a recorded approval and an official platform adapter; it currently fails closed and does not publish.

Platform credentials must be stored as protected environment secrets, never in source control or SQLite memory. A credential being present is not treated as proof that an API connection works.

## Tests

```bash
python -m unittest -v
```
