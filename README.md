# SOUL AI

SOUL AI is a modular personal AI control center: one core orchestrator, specialist agents, and a web dashboard.

## Current functionality
- FastAPI backend and responsive dashboard with Overview, AI Chat, Agents, Tasks, and Capabilities sections.
- OpenAI-compatible chat endpoint with selectable specialist role.
- Configurable model provider through server environment variables; API keys are never stored in the repository.
- Specialist roles: Developer, Researcher, Analyst, Security, DevOps, Manager.
- Safe task routing and in-memory task journal.
- Health, status, agents, capabilities, chat, and task API endpoints.
- External side effects are not executed automatically.

## Configure an AI model on Render

Open the SOUL AI service in Render → Environment and add:

| Variable | Required | Example |
|---|---|---|
| \`OPENAI_API_KEY\` | Yes | Your provider API key |
| \`OPENAI_MODEL\` | Yes | A model name supported by your provider |
| \`OPENAI_BASE_URL\` | No | \`https://api.openai.com/v1\` |

For another OpenAI-compatible provider, set \`OPENAI_BASE_URL\` to that provider's API root and use its model name. Keep the key private; do not put it in GitHub or task descriptions. Adding these variables may incur provider charges according to that provider's pricing. No model is included for free automatically.

After saving the variables, let Render redeploy. Open the AI Chat tab and send a test message.

## Run locally

\`\`\`bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
\`\`\`

Open http://127.0.0.1:8000

## Deploy on Render

- Runtime: Python
- Build command: \`pip install -r requirements.txt\`
- Start command: \`uvicorn app.main:app --host 0.0.0.0 --port $PORT\`
- Health check: \`/health\`

A free instance may sleep when idle.

## API

- \`GET /health\`
- \`GET /api/status\`
- \`GET /api/capabilities\`
- \`GET /api/agents\`
- \`POST /api/chat\`
- \`GET /api/tasks\`
- \`POST /api/tasks\`
- \`DELETE /api/tasks/{task_id}\`

## Current limitations

Web search, file uploads/analysis, persistent memory, voice, sandboxed code execution, and external app actions are not implemented yet. Task history and chat history are currently in memory/browser session and do not persist across restarts or page reloads. The app should remain private until authentication is added. Do not expose it publicly with sensitive operations enabled.

No SQLite or Supabase is used.


## Admin authentication

The dashboard API is protected by a signed, HTTP-only, secure session cookie. Before using the dashboard, set both secrets in Render → SOUL AI service → Environment:

- \`SOUL_ADMIN_PASSWORD\`: a strong, unique admin password.
- \`SOUL_SESSION_SECRET\`: a long random secret used to sign sessions (use at least 32 random bytes).

Do not reuse passwords or commit either secret to GitHub. If either variable is missing, protected API routes remain locked. Sessions expire after seven days. The health endpoint remains public for Render health checks.

The login protects dashboard API endpoints; it is not a substitute for a full multi-user identity system or a production security audit.
