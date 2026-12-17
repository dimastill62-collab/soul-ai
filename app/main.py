from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AGENTS = [
    {"id": "core", "name": "SOUL CORE", "role": "Coordinator", "description": "Routes requests and coordinates specialist agents.", "status": "online"},
    {"id": "developer", "name": "Developer", "role": "Software engineering", "description": "Plans and reviews code changes.", "status": "ready"},
    {"id": "researcher", "name": "Researcher", "role": "Research", "description": "Structures research tasks and source checks.", "status": "ready"},
    {"id": "analyst", "name": "Analyst", "role": "Analysis", "description": "Breaks down data and decisions.", "status": "ready"},
    {"id": "security", "name": "Security", "role": "Security review", "description": "Checks risks, secrets, and permissions.", "status": "ready"},
    {"id": "devops", "name": "DevOps", "role": "Infrastructure", "description": "Plans deployments and monitors services.", "status": "ready"},
    {"id": "manager", "name": "Manager", "role": "Task management", "description": "Tracks progress and priorities.", "status": "ready"},
]
TASKS = []
LOCK = Lock()

app = FastAPI(title="SOUL AI", version="0.1.0", description="Personal AI control center")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class TaskInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    details: str = Field(default="", max_length=5000)


def choose_agent(text: str) -> str:
    value = text.lower()
    rules = [
        (("code", "bug", "website", "app", "программ", "сайт", "код", "ошиб"), "developer"),
        (("research", "search", "find", "исслед", "найди", "поиск"), "researcher"),
        (("analyse", "analyze", "data", "анал", "данн"), "analyst"),
        (("security", "secure", "risk", "безопас", "уязвим"), "security"),
        (("deploy", "server", "hosting", "render", "сервер", "развер"), "devops"),
    ]
    for words, agent in rules:
        if any(word in value for word in words):
            return agent
    return "manager"


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/health")
def health():
    return {"ok": True, "service": "SOUL AI", "time": datetime.now(timezone.utc).isoformat()}


@app.get("/api/status")
def status():
    with LOCK:
        total = len(TASKS)
        active = sum(t["status"] == "queued" for t in TASKS)
    return {
        "name": "SOUL AI",
        "version": app.version,
        "core": "online",
        "execution_mode": "safe task routing",
        "model_connected": False,
        "persistent_storage": False,
        "agents": len(AGENTS),
        "tasks_total": total,
        "tasks_queued": active,
        "notice": "Model provider and persistent storage are not configured. Tasks are kept in memory and reset on restart.",
    }


@app.get("/api/agents")
def get_agents():
    return {"agents": AGENTS}


@app.get("/api/tasks")
def get_tasks():
    with LOCK:
        return {"tasks": list(reversed(TASKS))}


@app.post("/api/tasks", status_code=201)
def create_task(payload: TaskInput):
    assigned = choose_agent(payload.title + " " + payload.details)
    task = {
        "id": str(uuid4()),
        "title": payload.title.strip(),
        "details": payload.details.strip(),
        "agent": assigned,
        "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "note": "Routed and queued. No external action has been executed.",
    }
    with LOCK:
        TASKS.append(task)
    return {"task": task}


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: str):
    with LOCK:
        for index, task in enumerate(TASKS):
            if task["id"] == task_id:
                TASKS.pop(index)
                return {"ok": True}
    raise HTTPException(status_code=404, detail="Task not found")
