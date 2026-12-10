# backend/app/main.py
import os
from pathlib import Path
from dotenv import load_dotenv

# Explicitly load backend/.env regardless of where start.bat is run from
ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_PATH)
load_dotenv()

from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from .database import database, models
from .routers import auth, ingestion, metadata, search, logs, reports, similarity, masters, admin
from .security import get_current_user

models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="Jewelry OS API")


@app.on_event("startup")
def warmup_models():
    from .services.embedding_service import get_siglip2
    get_siglip2()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_STORAGE = os.getenv("STORAGE_DIR", "storage")
os.makedirs(BASE_STORAGE, exist_ok=True)
app.mount("/storage", StaticFiles(directory=BASE_STORAGE), name="storage")

auth_dependency = [Depends(get_current_user)]

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(ingestion.router, dependencies=auth_dependency)
app.include_router(metadata.router, dependencies=auth_dependency)
app.include_router(search.router, dependencies=auth_dependency)
app.include_router(logs.router, dependencies=auth_dependency)
app.include_router(reports.router, dependencies=auth_dependency)
app.include_router(similarity.router, dependencies=auth_dependency)
app.include_router(masters.router, dependencies=auth_dependency)

FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../frontend/dist"))
if os.path.exists(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")

@app.get("/storage/{file_path:path}")
def serve_storage_file(file_path: str):
    full_path = os.path.normpath(os.path.join(BASE_STORAGE, file_path))
    base_norm = os.path.normpath(BASE_STORAGE)
    if not full_path.startswith(base_norm) or not os.path.isfile(full_path):
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(full_path)


@app.get("/api/health")
def read_root():
    return {"status": "online", "message": "Jewelry OS API is running"}