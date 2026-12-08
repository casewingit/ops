"""FastAPI entrypoint for Wingcraft Ops (ops.wingcraft.co)."""

from __future__ import annotations

import csv
import io
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import auth, connectors, csv_import, db
from .models import (
    CostCreate,
    ProjectCreate,
    ProjectUpdate,
    RevenueCreate,
    SyncRequest,
    TimeEntryCreate,
    TrafficCreate,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("ops.app")

STATIC_DIR = Path(os.environ.get("OPS_STATIC_DIR", "/app/static"))
SYNC_HOUR_KST = int(os.environ.get("OPS_SYNC_HOUR_KST", "7"))
SYNC_MINUTE_KST = int(os.environ.get("OPS_SYNC_MINUTE_KST", "0"))
MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MiB

scheduler = AsyncIOScheduler(timezone="Asia/Seoul")


async def scheduled_daily_sync() -> None:
    logger.info("Starting scheduled daily ops sync")
    await connectors.run_sync(days=30)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    if os.environ.get("OPS_DISABLE_SCHEDULER", "").strip() != "1":
        scheduler.add_job(
            scheduled_daily_sync,
            CronTrigger(hour=SYNC_HOUR_KST, minute=SYNC_MINUTE_KST, timezone="Asia/Seoul"),
            id="ops_daily_sync",
            replace_existing=True,
        )
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="Wingcraft Ops",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "font-src 'self' https://cdn.jsdelivr.net data:; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )
    return response


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "wingcraft-ops"}


@app.get("/api/bootstrap")
def bootstrap(user: str = Depends(auth.require_access)) -> dict[str, Any]:
    return {
        "user": user,
        "app_version": os.environ.get("OPS_GIT_SHA", "").strip()[:7],
        "auth": auth.auth_mode(),
        "projects": db.list_projects(),
        "connectors": connectors.connector_statuses(),
        "recent_syncs": db.list_sync_runs(limit=12),
    }


@app.get("/api/overview")
def overview(
    project: str = Query(default="all"),
    months: int = Query(default=6, ge=3, le=24),
    _user: str = Depends(auth.require_access),
) -> dict[str, Any]:
    return db.build_overview(project_filter=project, months=months)


@app.get("/api/unit-economics")
def unit_economics(
    project: str = Query(default="all"),
    days: int = Query(default=30, ge=7, le=365),
    _user: str = Depends(auth.require_access),
) -> dict[str, Any]:
    return db.build_unit_economics(project_filter=project, days=days)


@app.get("/api/projects")
def get_projects(_user: str = Depends(auth.require_access)) -> list[dict[str, Any]]:
    return db.list_projects()


@app.post("/api/projects", status_code=201)
def create_project(
    payload: ProjectCreate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    try:
        return db.create_project(payload.model_dump())
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail=f"이미 존재하는 프로젝트 ID입니다: {payload.id}")


@app.patch("/api/projects/{project_id}")
def patch_project(
    project_id: str,
    payload: ProjectUpdate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    updated = db.update_project(project_id, payload.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
    return updated


@app.get("/api/revenue")
def get_revenue(
    project: str = Query(default="all"),
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    channel: str = Query(default="all"),
    limit: int = Query(default=200, ge=1, le=500),
    _user: str = Depends(auth.require_access),
) -> list[dict[str, Any]]:
    return db.list_revenue(project_id=project, month=month, channel=channel, limit=limit)


@app.post("/api/revenue", status_code=201)
def add_revenue(
    payload: RevenueCreate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    entry, _ = db.insert_revenue({**payload.model_dump(), "entry_mode": "manual"})
    return entry


@app.delete("/api/revenue/{entry_id}")
def remove_revenue(
    entry_id: int,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    if not db.delete_revenue(entry_id):
        raise HTTPException(status_code=404, detail="수익 항목을 찾을 수 없습니다.")
    return {"deleted": entry_id}


@app.post("/api/revenue/import-csv")
async def import_revenue_csv(
    file: UploadFile = File(...),
    project_id: str = Form("trip"),
    channel: str = Form("coupang"),
    currency: str = Form("KRW"),
    fx_rate_krw: float = Form(1.0),
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV 파일은 최대 2MB까지 업로드할 수 있습니다.")
    try:
        parsed = csv_import.parse_revenue_csv(
            raw,
            project_id=project_id,
            channel=channel,
            currency=currency,
            fx_rate_krw=fx_rate_krw,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    inserted = 0
    updated = 0
    for item in parsed["entries"]:
        _, created = db.insert_revenue(item)
        if created:
            inserted += 1
        else:
            updated += 1

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped_rows": parsed["skipped_rows"],
        "detected_columns": parsed["detected_columns"],
    }


@app.get("/api/costs")
def get_costs(
    project: str = Query(default="all"),
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    limit: int = Query(default=200, ge=1, le=500),
    _user: str = Depends(auth.require_access),
) -> list[dict[str, Any]]:
    return db.list_costs(project_id=project, month=month, limit=limit)


@app.post("/api/costs", status_code=201)
def add_cost(
    payload: CostCreate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    return db.insert_cost(payload.model_dump())


@app.delete("/api/costs/{entry_id}")
def remove_cost(
    entry_id: int,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    if not db.delete_cost(entry_id):
        raise HTTPException(status_code=404, detail="비용 항목을 찾을 수 없습니다.")
    return {"deleted": entry_id}


@app.get("/api/time")
def get_time_entries(
    project: str = Query(default="all"),
    limit: int = Query(default=200, ge=1, le=500),
    _user: str = Depends(auth.require_access),
) -> list[dict[str, Any]]:
    return db.list_time_entries(project_id=project, limit=limit)


@app.post("/api/time", status_code=201)
def add_time_entry(
    payload: TimeEntryCreate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    return db.insert_time_entry(payload.model_dump())


@app.delete("/api/time/{entry_id}")
def remove_time_entry(
    entry_id: int,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    if not db.delete_time_entry(entry_id):
        raise HTTPException(status_code=404, detail="투입 시간 기록을 찾을 수 없습니다.")
    return {"deleted": entry_id}


@app.post("/api/traffic", status_code=201)
def add_traffic(
    payload: TrafficCreate,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    db.upsert_daily_traffic(payload.model_dump())
    return {"saved": True, "date": payload.date, "project_id": payload.project_id}


@app.post("/api/sync")
async def trigger_sync(
    payload: SyncRequest | None = None,
    _user: str = Depends(auth.require_access),
    _csrf: None = Depends(auth.require_csrf_header),
) -> dict[str, Any]:
    req = payload or SyncRequest()
    runs = await connectors.run_sync(selected=req.connectors, days=req.days)
    return {"runs": runs, "connectors": connectors.connector_statuses()}


@app.get("/api/export/pnl.csv")
def export_pnl_csv(
    project: str = Query(default="all"),
    months: int = Query(default=12, ge=3, le=36),
    _user: str = Depends(auth.require_access),
) -> StreamingResponse:
    rows = db.build_monthly_pnl_rows(project_filter=project, months=months)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["month", "project", "users", "revenue_krw", "cost_krw", "net_profit_krw", "margin_pct"],
    )
    writer.writeheader()
    writer.writerows(rows)
    filename = f"wingcraft-pnl-{project}-{months}m.csv"
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if STATIC_DIR.is_dir() and (STATIC_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", response_model=None)
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    candidate = STATIC_DIR / full_path
    if full_path and candidate.is_file() and STATIC_DIR in candidate.resolve().parents:
        return FileResponse(candidate)
    index_file = STATIC_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>Wingcraft Ops</title>"
        "<body style='font-family:sans-serif;padding:2rem'><h1>Wingcraft Ops API Running</h1>"
        "<p>Frontend build not found in STATIC_DIR. Run <code>npm run build</code> in <code>frontend/</code>.</p></body>"
    )
