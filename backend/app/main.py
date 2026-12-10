from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.agents_router import router as agents_router
from app.api.auth_router import router as auth_router
from app.api.incidents_router import router as incidents_router
from app.api.operations_router import router as operations_router
from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.database.seed import seed_database
from app.database.session import Base, SessionLocal, engine
from app.security.guardrails import InMemoryRateLimitMiddleware
from app.services.audit_service import ws_manager

settings = get_settings()
configure_logging("DEBUG" if settings.DEBUG else "INFO")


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
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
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


# Serve built React frontend from single port when frontend/dist exists
FRONTEND_DIST_DIR = (Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()
if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "ws/", "docs", "redoc", "openapi.json", "health")):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST_DIR):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
