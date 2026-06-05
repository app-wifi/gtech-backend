"""
╔══════════════════════════════════════════════════════╗
║   G-TECH Network Control — FastAPI Backend v2.1      ║
║   قاعدة البيانات: Neon PostgreSQL (مجاني)             ║
║   النشر: Render.com Web Service (مجاني)               ║
║   بدون Firebase — مستقل 100%                          ║
╚══════════════════════════════════════════════════════╝

رفع على Render:
  Build Command : pip install -r requirements.txt
  Start Command : uvicorn main:app --host 0.0.0.0 --port $PORT

متغيرات البيئة على Render (Environment Variables):
  DATABASE_URL  = postgresql+asyncpg://neondb_owner:npg_o2fHdGPZ5EQs@ep-round-darkness-aqyuf7wm.c-8.us-east-1.aws.neon.tech/neondb?sslmode=require
  SECRET_KEY    = (64 حرف عشوائي — غيّر هذا)
  ADMIN_USERNAME= alaa_gtech
  ADMIN_PASSWORD= (كلمة مرور قوية)
  DEBUG         = false
  KILL_SWITCH_ACTIVE = false
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config   import settings
from app.database import create_tables

# ── Routers ───────────────────────────────────────────────────
from app.routers.license_router import router  as license_router
from app.routers.devices_router import router  as devices_router
from app.routers.all_routers    import (
    schedules_router, stats_router, admin_router)


# ── Startup ───────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """إنشاء الجداول عند أول تشغيل (Neon يحتفظ بها)"""
    await create_tables()
    print("✅ G-TECH Backend جاهز — Neon PostgreSQL متصل")
    yield


# ── App ───────────────────────────────────────────────────────
app = FastAPI(
    title       = "G-TECH Network Control API",
    description = "Backend مستقل بدون Firebase — by علاء غبن — Neon + Render",
    version     = "2.1.0",
    docs_url    = "/docs" if settings.DEBUG else None,
    redoc_url   = None,
    lifespan    = lifespan,
)

# ── CORS (يسمح لتطبيق Flutter بالوصول) ─────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

# ── Kill-switch middleware ────────────────────────────────────
BYPASS = [
    "/api/v1/licenses/verify",
    "/api/v1/admin/login",
    "/health",
    "/docs",
    "/openapi.json",
]

@app.middleware("http")
async def kill_switch_middleware(request: Request, call_next):
    if settings.KILL_SWITCH_ACTIVE:
        if not any(request.url.path.startswith(p) for p in BYPASS):
            return JSONResponse(
                status_code=403,
                content={"detail":
                    "النظام موقوف مؤقتاً — تواصل مع G-TECH Solutions"},
            )
    return await call_next(request)

# ── API Routes ────────────────────────────────────────────────
PREFIX = "/api/v1"

app.include_router(license_router,   prefix=PREFIX)
app.include_router(devices_router,   prefix=PREFIX)
app.include_router(schedules_router, prefix=PREFIX)
app.include_router(stats_router,     prefix=PREFIX)
app.include_router(admin_router,     prefix=PREFIX)


# ── Health check (Uptime Robot يستخدمه) ──────────────────────
@app.get("/health", tags=["System"])
async def health():
    return {
        "status":  "ok",
        "system":  "G-TECH",
        "version": "2.1.0",
        "db":      "Neon PostgreSQL",
    }


# ── 404 ───────────────────────────────────────────────────────
@app.exception_handler(404)
async def not_found(req, exc):
    return JSONResponse(404, {"detail": "المسار غير موجود"})


# ── Local run ─────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
