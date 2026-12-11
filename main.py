import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routes.aiRoutes import router as ai_router

load_dotenv()

app = FastAPI(title="ClickAFix Backend API")

default_origins = [
    "https://click-a-fix-three.vercel.app",
    "https://click-a-fixx-xm91.vercel.app",
    "https://click-a-fixx-xm9l.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

extra_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]

allowed_origins = list(dict.fromkeys(default_origins + extra_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}