# AETHER AI

AETHER AI is a personal intelligence and automation service built with the Model Context Protocol (MCP).

## Current capabilities

- `get_status` — confirms that the AETHER AI MCP service is responding.
- `get_current_time` — returns the current UTC date and time in ISO 8601 format.
- `/health` — public HTTP health-check endpoint that returns the service status.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Set an API token in your environment. Do not commit the token to Git:

   **Linux/macOS**
   ```bash
   export MCP_API_TOKEN="replace-with-a-long-random-secret"
   python server.py
   ```

   **PowerShell**
   ```powershell
   $env:MCP_API_TOKEN = "replace-with-a-long-random-secret"
   python server.py
   ```

The server listens on port `10000` by default, or the port provided by the `PORT` environment variable.

## Deploy on Render

The repository includes `render.yaml` for a Python web service.

1. Create a new Blueprint deployment in Render and select this repository.
2. Render generates the `MCP_API_TOKEN` environment variable from the Blueprint configuration.
3. Keep the token private. Do not paste it into GitHub, screenshots, or public messages.
4. Deploy the service and check the `/health` endpoint.

Add both provider keys in Render Dashboard → your AETHER AI service → Environment:

- `OPENAI_API_KEY` — your OpenAI API key.
- `GEMINI_API_KEY` — your Google Gemini API key.

Both keys are optional individually, but configure both to enable automatic fallback. Never commit either key to the repository. The service provides `get_ai_status` to check whether each key is configured, and `ask_ai(prompt, provider)` where provider is `auto`, `openai`, or `gemini`. In auto mode it tries OpenAI first and falls back to Gemini if OpenAI is unavailable or errors.

The default model names can be overridden with `OPENAI_MODEL` and `GEMINI_MODEL` environment variables.

The MCP HTTP endpoint is served by the FastMCP Streamable HTTP application. The application requires an `Authorization: Bearer <MCP_API_TOKEN>` header for MCP requests. The `/health` endpoint is intentionally public for platform health checks.

## Security notes

- Configure `MCP_API_TOKEN` as a secret environment variable in the hosting platform.
- Requests without a valid bearer token are rejected.
- Use a long, randomly generated token and rotate it if it may have been exposed.
- Never commit secrets or include them in screenshots.

## Project files

- `server.py` — MCP tools, HTTP health check, and bearer-token authentication.
- `requirements.txt` — Python dependencies.
- `render.yaml` — Render deployment configuration.
