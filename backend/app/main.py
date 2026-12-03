"""FastAPI application entry point for MakkalVoice (மக்கள் குரல்)."""
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.api import routes_auth, routes_complaints, routes_gis, routes_intelligence

app = FastAPI(
    title="MakkalVoice (மக்கள் குரல்) API",
    description="AI-Powered Civic Complaint & Infrastructure Intelligence Platform — Coimbatore City Municipal Corporation Pilot",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_ORIGIN,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

uploads_path = Path(settings.UPLOAD_DIR)
uploads_path.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_path)), name="uploads")

app.include_router(routes_auth.router)
app.include_router(routes_gis.router)
app.include_router(routes_complaints.router)
app.include_router(routes_intelligence.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "product": "MakkalVoice (மக்கள் குரல்)",
        "tagline": "Your Voice. Your Ward. Your City.",
        "pilot": "Coimbatore City Municipal Corporation (CCMC)",
    }
