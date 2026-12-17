# SOUL AI

SOUL AI is a modular personal AI control center: one core orchestrator, specialist agents, and a web dashboard.

## Current stage

This repository contains the first runnable foundation:
- FastAPI backend and responsive SOUL CONTROL dashboard
- Core task router with Developer, Researcher, Analyst, Security, DevOps, and Manager roles
- In-memory task journal (no SQLite or Supabase)
- Health and status endpoints
- Safe-by-default operation: agents do not deploy, modify external systems, or execute shell commands autonomously

The agent roles currently provide routing and task tracking. Real model execution and external integrations must be configured explicitly; the dashboard does not pretend that placeholder agents are already autonomous.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

## Deploy on Render

Create a Web Service from this repository:
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

A free instance may sleep when idle. In-memory tasks reset when the service restarts or redeploys. Do not store API keys in source code; add them as environment variables in the hosting dashboard.

## API

- `GET /health`
- `GET /api/status`
- `GET /api/agents`
- `GET /api/tasks`
- `POST /api/tasks` with JSON: `{"title":"Research a topic","details":"..."}`

## Security

Keep the service private until authentication is configured. Never paste broker passwords, session cookies, or private API keys into task descriptions.
