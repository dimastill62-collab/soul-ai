import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
AGENTS = [
    {"id":"core","name":"SOUL CORE","role":"Coordinator","description":"Routes requests and coordinates specialist agents.","status":"online"},
    {"id":"developer","name":"Developer","role":"Software engineering","description":"Plans and reviews code changes.","status":"ready"},
    {"id":"researcher","name":"Researcher","role":"Research","description":"Structures research tasks and source checks.","status":"ready"},
    {"id":"analyst","name":"Analyst","role":"Analysis","description":"Breaks down data and decisions.","status":"ready"},
    {"id":"security","name":"Security","role":"Security review","description":"Checks risks, secrets, and permissions.","status":"ready"},
    {"id":"devops","name":"DevOps","role":"Infrastructure","description":"Plans deployments and monitors services.","status":"ready"},
    {"id":"manager","name":"Manager","role":"Task management","description":"Tracks progress and priorities.","status":"ready"},
]
TASKS = []
LOCK = Lock()
app = FastAPI(title="SOUL AI", version="0.2.0", description="Personal AI control center")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

class TaskInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    details: str = Field(default="", max_length=5000)

class ChatMessage(BaseModel):
    role: str
    content: str = Field(min_length=1, max_length=12000)

class ChatInput(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=24)
    agent: str = Field(default="core", max_length=40)

def choose_agent(text: str) -> str:
    value = text.lower()
    rules = [
        (("code","bug","website","app","программ","сайт","код","ошиб"),"developer"),
        (("research","search","find","исслед","найди","поиск"),"researcher"),
        (("analyse","analyze","data","анал","данн"),"analyst"),
        (("security","secure","risk","безопас","уязвим"),"security"),
        (("deploy","server","hosting","render","сервер","развер"),"devops"),
    ]
    for words, agent in rules:
        if any(word in value for word in words):
            return agent
    return "manager"

def model_configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"))

def ask_model(messages: list[dict], agent_id: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    if not api_key or not model:
        raise HTTPException(status_code=503, detail="AI model is not configured. Set OPENAI_API_KEY and OPENAI_MODEL in Render environment variables.")
    agent = next((a for a in AGENTS if a["id"] == agent_id), AGENTS[0])
    system_prompt = (
        "You are SOUL AI, a helpful, honest, safety-conscious assistant. Reply in the user's language. "
        "Never claim to have used tools, browsed the web, changed files, deployed code, or completed external actions "
        "unless that action was actually performed by an enabled tool. Explain uncertainty clearly. "
        f"Current specialist role: {agent['name']} — {agent['role']}. {agent['description']} "
        "You may plan work, but external side effects require explicit user approval."
    )
    payload = {"model": model, "messages": [{"role":"system","content":system_prompt}] + messages, "temperature":0.6}
    request = Request(base_url + "/chat/completions", data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization":"Bearer " + api_key, "Content-Type":"application/json"}, method="POST")
    try:
        with urlopen(request, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = data["choices"][0]["message"]["content"]
        if isinstance(answer, list):
            answer = "\n".join(part.get("text","") for part in answer if isinstance(part,dict))
        if not isinstance(answer,str) or not answer.strip():
            raise ValueError("Empty model response")
        return answer.strip()
    except HTTPError as exc:
        detail = exc.read().decode("utf-8",errors="replace")[:1200]
        raise HTTPException(status_code=502,detail=f"Model provider returned HTTP {exc.code}: {detail}") from exc
    except (URLError,TimeoutError) as exc:
        raise HTTPException(status_code=502,detail=f"Could not reach model provider: {exc}") from exc
    except (KeyError,ValueError,json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502,detail="Invalid response from model provider.") from exc

@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")

@app.get("/health")
def health():
    return {"ok":True,"service":"SOUL AI","time":datetime.now(timezone.utc).isoformat()}

@app.get("/api/status")
def status():
    with LOCK:
        total = len(TASKS)
        active = sum(t["status"] == "queued" for t in TASKS)
    return {"name":"SOUL AI","version":app.version,"core":"online",
        "execution_mode":"model chat + safe task routing" if model_configured() else "safe task routing",
        "model_connected":model_configured(),"model_name":os.getenv("OPENAI_MODEL") if model_configured() else None,
        "persistent_storage":False,"agents":len(AGENTS),"tasks_total":total,"tasks_queued":active,
        "notice":"Tasks are stored in memory and reset on restart. Chat requires an OpenAI-compatible provider configured in environment variables."}

@app.get("/api/capabilities")
def capabilities():
    configured = model_configured()
    return {"capabilities":[
        {"id":"chat","name":"AI chat","status":"available" if configured else "needs_provider"},
        {"id":"agents","name":"Specialist agents","status":"available"},
        {"id":"task_queue","name":"Task queue","status":"available"},
        {"id":"web_search","name":"Web search","status":"not_implemented"},
        {"id":"files","name":"File analysis","status":"not_implemented"},
        {"id":"memory","name":"Persistent memory","status":"not_implemented"},
        {"id":"voice","name":"Voice mode","status":"not_implemented"},
        {"id":"code_execution","name":"Sandboxed code execution","status":"not_implemented"},
        {"id":"external_actions","name":"External app actions","status":"approval_required"}]}

@app.post("/api/chat")
def chat(payload: ChatInput):
    if any(message.role not in ("user","assistant") for message in payload.messages):
        raise HTTPException(status_code=400,detail="Only user and assistant messages are accepted.")
    if payload.agent not in {a["id"] for a in AGENTS}:
        raise HTTPException(status_code=400,detail="Unknown agent.")
    messages = [{"role":m.role,"content":m.content} for m in payload.messages]
    answer = ask_model(messages,payload.agent)
    return {"answer":answer,"agent":payload.agent,"model":os.getenv("OPENAI_MODEL")}

@app.get("/api/agents")
def get_agents():
    return {"agents":AGENTS}

@app.get("/api/tasks")
def get_tasks():
    with LOCK:
        return {"tasks":list(reversed(TASKS))}

@app.post("/api/tasks",status_code=201)
def create_task(payload:TaskInput):
    assigned = choose_agent(payload.title + " " + payload.details)
    task = {"id":str(uuid4()),"title":payload.title.strip(),"details":payload.details.strip(),
        "agent":assigned,"status":"queued","created_at":datetime.now(timezone.utc).isoformat(),
        "note":"Routed and queued. No external action has been executed."}
    with LOCK:
        TASKS.append(task)
    return {"task":task}

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id:str):
    with LOCK:
        for index,task in enumerate(TASKS):
            if task["id"] == task_id:
                TASKS.pop(index)
                return {"ok":True}
    raise HTTPException(status_code=404,detail="Task not found")
