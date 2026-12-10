from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.agents_router import router as agents_router
from app.api.auth_router import router as auth_router
from app.api.incidents_router import router as incidents_router
from app.api.operations_router import router as operations_router
from app.core.config import get_settings
from app.database.seed import seed_database
from app.database.session import Base, SessionLocal, engine
from app.security.guardrails import InMemoryRateLimitMiddleware
from app.services.audit_service import ws_manager

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="CRISYNQ API — Autonomous Emergency Response & Supply Chain Logistics Swarm",
    version="1.0.0",
    description="Enterprise multi-agent emergency response orchestration API powered by FastAPI, LangGraph, Google Gemini, and OR-Tools.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(InMemoryRateLimitMiddleware, requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)

app.include_router(auth_router)
app.include_router(incidents_router)
app.include_router(operations_router)
app.include_router(agents_router)


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "CRISYNQ Backend",
        "database_backend": "postgresql" if settings.is_postgres else "sqlite_local",
        "gemini_configured": bool(settings.GEMINI_API_KEY.strip()),
        "supabase_configured": bool(settings.SUPABASE_URL.strip()),
    }


@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
