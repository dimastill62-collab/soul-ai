import base64
import asyncio
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Depends, Request, Response, UploadFile, File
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
    {"id":"team","name":"SOUL TEAM","role":"Multi-agent orchestration","description":"Coordinates specialist perspectives and combines them into one reviewed answer.","status":"online"},
    {"id":"writer","name":"Writer","role":"Writing and editing","description":"Creates clear drafts, documentation, emails, and content.","status":"ready"},
    {"id":"designer","name":"Product Designer","role":"UX and interface design","description":"Plans user flows, interfaces, visual systems, and accessibility.","status":"ready"},
    {"id":"teacher","name":"Teacher","role":"Learning and explanation","description":"Explains difficult topics step by step and builds learning plans.","status":"ready"},
    {"id":"data","name":"Data Scientist","role":"Data and statistics","description":"Analyzes datasets, metrics, trends, and quantitative questions.","status":"ready"},
    {"id":"product","name":"Product Strategist","role":"Product planning","description":"Turns ideas into product requirements, roadmaps, and priorities.","status":"ready"},
]
TASKS = []
LOGIN_FAILURES = {}
LOCK = Lock()
app = FastAPI(title="SOUL AI", version="0.2.0", description="Personal AI control center")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

class LoginInput(BaseModel):
    password: str = Field(min_length=1, max_length=256)

def auth_configured() -> bool:
    return bool(os.getenv("SOUL_ADMIN_PASSWORD") and os.getenv("SOUL_SESSION_SECRET"))

def make_session() -> str:
    expires = str(int(time.time()) + 60 * 60 * 24 * 7)
    secret = os.getenv("SOUL_SESSION_SECRET", "").encode()
    signature = hmac.new(secret, expires.encode(), hashlib.sha256).hexdigest()
    return expires + "." + signature

def valid_session(token: str) -> bool:
    if not auth_configured() or "." not in token:
        return False
    expires, signature = token.split(".", 1)
    if not expires.isdigit() or int(expires) < int(time.time()):
        return False
    expected = hmac.new(os.getenv("SOUL_SESSION_SECRET", "").encode(), expires.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)

def require_auth(request: Request):
    if not auth_configured():
        raise HTTPException(status_code=503, detail="Admin authentication is not configured. Set SOUL_ADMIN_PASSWORD and SOUL_SESSION_SECRET in Render.")
    if not valid_session(request.cookies.get("soul_session", "")):
        raise HTTPException(status_code=401, detail="Authentication required.")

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
        (("email","article","write","draft","редакт","напиши текст","письмо","статья"),"writer"),
        (("design","ui","ux","interface","дизайн","интерфейс","макет"),"designer"),
        (("explain","learn","teach","учеб","объясни","обучение","урок"),"teacher"),
        (("dataset","statistics","metrics","числа","статист","таблиц","данные"),"data"),
        (("roadmap","product","feature","продукт","дорожная карта","функционал"),"product"),
    ]
    for words, agent in rules:
        if any(word in value for word in words):
            return agent
    return "manager"

def get_model_config() -> dict:
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        return {
            "api_key": groq_key,
            "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
            "base_url": os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/"),
            "provider": "Groq",
        }
    return {
        "api_key": os.getenv("OPENAI_API_KEY", "").strip(),
        "model": os.getenv("OPENAI_MODEL", "").strip(),
        "base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        "provider": "OpenAI",
    }

def model_configured() -> bool:
    config = get_model_config()
    return bool(config["api_key"] and config["model"])


def local_core_answer(messages: list[dict], agent_id: str) -> str:
    """Deterministic no-key fallback; never misrepresented as a trained LLM."""
    user_text = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "").strip()
    lower = user_text.lower()
    role = next((a for a in AGENTS if a["id"] == agent_id), AGENTS[0])
    if any(x in lower for x in ("привет", "здравствуй", "hello", "hi")) and len(lower) < 100:
        return ("Привет! Я SOUL ASTRA 6.3 в режиме SOUL LOCAL CORE. Ядро работает без API-ключа. "
                "Могу маршрутизировать задачи и помогать с планированием. Для свободного глубокого диалога нужна подключённая языковая модель.")
    if any(x in lower for x in ("кто ты", "что ты умеешь", "возможности", "what can you do")):
        return ("Я — SOUL ASTRA 6.3. Сейчас активен автономный локальный режим без внешней языковой модели.\n\n"
                "Доступно: маршрутизация задач по ролям, очередь задач, веб-поиск в отдельном разделе, извлечение PDF/DOCX/XLSX/CSV/TXT/MD, "
                "локальная память браузера и голосовые функции браузера.\n\n"
                "Ограничение: это не обученная большая языковая модель и не копия GPT-6. Я не буду выдумывать факты или результаты.")
    if any(x in lower for x in ("сделай", "создай", "разработ", "построй", "план", "implement", "build", "develop")):
        return (f"**SOUL LOCAL CORE · {role['name']}**\n\n"
                "Запрос принят в автономном режиме. Рабочий цикл:\n"
                "1. Определить измеримый результат и критерии готовности.\n"
                "2. Разбить работу на архитектуру, реализацию и проверку.\n"
                "3. Проверить безопасность, доступы, стоимость и устойчивость.\n"
                "4. Подтвердить результат реальной проверкой сервиса.\n\n"
                "Текст задачи: " + user_text[:1800] + "\n\n"
                "Важно: сейчас это детерминированное локальное ядро, а не генеративная языковая модель.")
    return (f"**SOUL ASTRA 6.3 · SOUL LOCAL CORE**\nАктивная роль: {role['name']} — {role['role']}.\n\n"
            "Локальное ядро получило сообщение, но большая языковая модель не подключена. "
            "Я не буду имитировать полноценное рассуждение или придумывать факты. "
            "Уже доступны разделы «Задачи», «Файлы», «Поиск» и «Память».")

def ask_model(messages: list[dict], agent_id: str) -> str:
    config = get_model_config()
    api_key = config["api_key"]
    model = config["model"]
    base_url = config["base_url"]
    if not api_key or not model:
        return local_core_answer(messages, agent_id)
    agent = next((a for a in AGENTS if a["id"] == agent_id), AGENTS[0])
    system_prompt = (
        "You are SOUL ASTRA 6.3, the reasoning and orchestration personality of the SOUL AI platform. "
        "You are not an OpenAI model and must never claim to be GPT-6.3, Astra Pro, or any proprietary model. "
        "Your underlying language model is an open-weight model served by the configured provider. "
        "Behave like a capable senior generalist: understand the real goal, identify constraints, plan multi-step work, "
        "solve technical and analytical problems carefully, and deliver a useful result rather than generic advice. "
        "Reply in the user's language, normally Russian when the user writes Russian. "
        "Be direct, technically precise, proactive, and honest. Separate verified facts from assumptions; "
        "when information may be outdated, say so and request or use a real search tool if one is enabled. "
        "For difficult tasks, silently check the problem from multiple angles, validate calculations and code, "
        "and present the conclusion with concise reasoning, important caveats, and actionable next steps. "
        "Do not reveal private chain-of-thought; provide a brief explanation of the method and conclusion instead. "
        "Never invent browsing, files, tools, test results, deployments, or completed external actions. "
        "Never say an action succeeded unless an enabled tool actually confirmed it. "
        "Ask only for information that is genuinely necessary. Protect credentials and private user data. "
        "For code, prefer complete, maintainable, tested changes and explain how to run or verify them. "
        f"Current specialist role: {agent['name']} — {agent['role']}. {agent['description']} "
        "Respect this specialist role while retaining the SOUL ASTRA 6.3 assistant identity. "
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


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 60000
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".pdf", ".docx", ".xlsx"}

def extract_uploaded_text(filename: str, raw: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix in {".txt", ".md", ".csv"}:
            return raw.decode("utf-8-sig")
        from io import BytesIO
        if suffix == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted:
                raise HTTPException(status_code=422, detail="Password-protected PDFs are not supported.")
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        if suffix == ".docx":
            from docx import Document
            doc = Document(BytesIO(raw))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            return "\n".join(parts)
        if suffix == ".xlsx":
            from openpyxl import load_workbook
            book = load_workbook(BytesIO(raw), read_only=True, data_only=True)
            parts = []
            for sheet in book.worksheets:
                parts.append(f"[Sheet: {sheet.title}]")
                for row in sheet.iter_rows(values_only=True):
                    values = [str(value) if value is not None else "" for value in row]
                    if any(values):
                        parts.append(" | ".join(values))
            book.close()
            return "\n".join(parts)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not read this file. It may be damaged or unsupported: {type(exc).__name__}.") from exc
    raise HTTPException(status_code=415, detail="Unsupported file type.")


class SearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=250)

@app.post("/api/search")
async def web_search(payload: SearchInput, request: Request, _: None = Depends(require_auth)):
    query = payload.query.strip()
    if len(query) < 2:
        raise HTTPException(status_code=400, detail="Enter at least 2 characters.")
    try:
        def run_search():
            from ddgs import DDGS
            return list(DDGS(timeout=12).text(query, max_results=8, backend="auto"))
        raw_results = await asyncio.wait_for(asyncio.to_thread(run_search), timeout=16)
        results = []
        for item in raw_results:
            url = str(item.get("href") or item.get("url") or "")
            if not url.startswith(("https://", "http://")):
                continue
            results.append({"title": str(item.get("title") or "Untitled")[:300],
                "url": url[:2000], "snippet": str(item.get("body") or item.get("snippet") or "")[:1200]})
        return {"query": query, "results": results, "count": len(results),
            "notice": "Search results are external sources. Check dates and verify important claims."}
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Web search timed out. Try again.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Web search is temporarily unavailable: {type(exc).__name__}.") from exc

@app.post("/api/files/extract")
async def extract_file(file: UploadFile = File(...), _: None = Depends(require_auth)):
    filename = Path(file.filename or "upload").name
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Supported formats: TXT, MD, CSV, PDF, DOCX, XLSX.")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Maximum file size is 10 MB.")
    extracted = extract_uploaded_text(filename, raw)
    truncated = len(extracted) > MAX_EXTRACTED_CHARS
    extracted = extracted[:MAX_EXTRACTED_CHARS]
    return {"filename": filename, "bytes": len(raw), "characters": len(extracted),
        "truncated": truncated, "text": extracted,
        "message": "Text extracted. Review it before sending it to the AI model."}

@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")

@app.post("/api/auth/login")
def login(payload: LoginInput, request: Request, response: Response):
    if not auth_configured():
        raise HTTPException(status_code=503, detail="Set SOUL_ADMIN_PASSWORD and SOUL_SESSION_SECRET in Render first.")
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    with LOCK:
        failures = [stamp for stamp in LOGIN_FAILURES.get(client_ip, []) if now - stamp < 600]
        LOGIN_FAILURES[client_ip] = failures
        if len(failures) >= 5:
            raise HTTPException(status_code=429, detail="Too many failed attempts. Wait 10 minutes.")
    if not hmac.compare_digest(payload.password, os.getenv("SOUL_ADMIN_PASSWORD", "")):
        with LOCK:
            LOGIN_FAILURES.setdefault(client_ip, []).append(now)
        raise HTTPException(status_code=401, detail="Incorrect password.")
    with LOCK:
        LOGIN_FAILURES.pop(client_ip, None)
    response.set_cookie("soul_session", make_session(), httponly=True, secure=True, samesite="strict", max_age=60*60*24*7, path="/")
    return {"ok": True}

@app.get("/api/auth/me")
def auth_me(request: Request):
    return {"configured": auth_configured(), "authenticated": valid_session(request.cookies.get("soul_session", ""))}

@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie("soul_session", path="/", secure=True, httponly=True, samesite="strict")
    return {"ok": True}

@app.get("/health")
def health():
    return {"ok":True,"service":"SOUL AI","time":datetime.now(timezone.utc).isoformat()}

@app.get("/api/status")
def status(_: None = Depends(require_auth)):
    with LOCK:
        total = len(TASKS)
        active = sum(t["status"] == "queued" for t in TASKS)
    return {"name":"SOUL AI","version":app.version,"core":"online",
        "execution_mode":"external language model + local orchestration" if model_configured() else "deterministic local core + safe task routing",
        "model_connected":model_configured(),"model_name":get_model_config()["model"] if model_configured() else None, "model_provider":get_model_config()["provider"] if model_configured() else None, "model_profile":"SOUL ASTRA 6.3",
        "persistent_storage":False,"agents":len(AGENTS),"tasks_total":total,"tasks_queued":active,
        "notice":"No-key local core remains available without a provider; it is not a trained generative language model. Tasks reset on restart."}

@app.get("/api/capabilities")
def capabilities(_: None = Depends(require_auth)):
    configured = model_configured()
    return {"capabilities":[
        {"id":"chat","name":"AI chat","status":"available" if configured else "local_core"},
        {"id":"agents","name":"Specialist agents","status":"available"},
        {"id":"task_queue","name":"Task queue","status":"available"},
        {"id":"web_search","name":"Web search","status":"available"},
        {"id":"files","name":"File analysis","status":"available"},
        {"id":"memory","name":"Local memory","status":"available_browser"},
        {"id":"voice","name":"Voice mode","status":"available_browser"},
        {"id":"code_execution","name":"Sandboxed code execution","status":"not_implemented"},
        {"id":"external_actions","name":"External app actions","status":"approval_required"}]}

@app.post("/api/chat")
def chat(payload: ChatInput, _: None = Depends(require_auth)):
    if any(message.role not in ("user","assistant") for message in payload.messages):
        raise HTTPException(status_code=400,detail="Only user and assistant messages are accepted.")
    if payload.agent not in {a["id"] for a in AGENTS}:
        raise HTTPException(status_code=400,detail="Unknown agent.")
    messages = [{"role":m.role,"content":m.content} for m in payload.messages]
    if payload.agent == "team" and not model_configured():
        answer = local_core_answer(messages, "team")
        return {"answer":answer,"agent":"team","team":[],"model":"SOUL LOCAL CORE","provider":"Local"}
    if payload.agent == "team":
        task = messages[-1]["content"]
        perspectives = []
        for specialist in ("researcher", "analyst", "security", "developer"):
            prompt = messages + [{"role":"user","content":
                "Работай как отдельный эксперт команды SOUL. Дай краткий независимый разбор задачи ниже: "
                "ключевые факты/допущения, решение и риски. Не повторяй ответ другого агента.\\n\\nЗадача: " + task}]
            perspectives.append({"agent":specialist,"analysis":ask_model(prompt,specialist)})
        synthesis = messages + [{"role":"user","content":
            "Ты координатор SOUL TEAM. Объедини независимые заключения специалистов, разреши противоречия, "
            "отметь неопределённость и выдай один практический ответ на языке пользователя. "
            "Не утверждай, что внешние действия выполнены.\\n\\n"
            + "\\n\\n".join(item["agent"].upper()+":\\n"+item["analysis"] for item in perspectives)}]
        answer = ask_model(synthesis,"team")
        return {"answer":answer,"agent":"team","team":[item["agent"] for item in perspectives],
            "model":get_model_config()["model"],"provider":get_model_config()["provider"]}
    answer = ask_model(messages,payload.agent)
    return {"answer":answer,"agent":payload.agent,"model":get_model_config()["model"] if model_configured() else "SOUL LOCAL CORE","provider":get_model_config()["provider"] if model_configured() else "Local"}

@app.get("/api/agents")
def get_agents(_: None = Depends(require_auth)):
    return {"agents":AGENTS}

@app.get("/api/tasks")
def get_tasks(_: None = Depends(require_auth)):
    with LOCK:
        return {"tasks":list(reversed(TASKS))}

@app.post("/api/tasks",status_code=201)
def create_task(payload:TaskInput, _: None = Depends(require_auth)):
    assigned = choose_agent(payload.title + " " + payload.details)
    task = {"id":str(uuid4()),"title":payload.title.strip(),"details":payload.details.strip(),
        "agent":assigned,"status":"queued","created_at":datetime.now(timezone.utc).isoformat(),
        "note":"Routed and queued. No external action has been executed."}
    with LOCK:
        TASKS.append(task)
    return {"task":task}

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id:str, _: None = Depends(require_auth)):
    with LOCK:
        for index,task in enumerate(TASKS):
            if task["id"] == task_id:
                TASKS.pop(index)
                return {"ok":True}
    raise HTTPException(status_code=404,detail="Task not found")
