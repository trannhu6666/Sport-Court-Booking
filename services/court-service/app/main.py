import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database import Base, engine
from app.routers import admin, internal, owner, public, reviews

Base.metadata.create_all(bind=engine)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

app = FastAPI(
    title="Court Service",
    version="1.0.0",
    description="Sports Court, Schedule, Availability, and Review Microservice",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(public.router)
app.include_router(reviews.router)
app.include_router(owner.router)
app.include_router(admin.router)
app.include_router(internal.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "court-service"}