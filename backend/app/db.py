"""SQLite database layer and analytics aggregations for Wingcraft Ops."""

from __future__ import annotations

import json
import math
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

KST = timezone(timedelta(hours=9))

DEFAULT_STAGE_TARGETS = {
    "short_mau": 5000,
    "short_profit_krw": 300000,
    "domain_split_mau": 10000,
    "domain_split_profit_krw": 500000,
    "long_mau": 50000,
    "long_profit_krw": 3000000,
    "target_exit_krw": 100_000_000,
}

# Milestone track (노선도) — 5 stations, continuous position 0.0 ~ 4.0
TRACK_LAST_STATION = 4
EXIT_MULTIPLE = 30

DEFAULT_PROJECTS = [
    {
        "id": "trip",
        "name": "트립위키 (TripWiki)",
        "tagline": "40개 여행지 시차·날씨·환율·입국·항공권 브리핑",
        "domain": "tripwiki.wingcraft.co",
        "health_url": "https://tripwiki.wingcraft.co/api/health",
        "status": "active",
        "accent_color": "#2563eb",
        "ga4_property_id": "",
        "gsc_site_url": "sc-domain:wingcraft.co",
        "travelpayouts_marker": "815074",
        "repo": "wingcraft-co/tripwiki",
        "deploy_mode": "home-deployer",
        "stage_targets": DEFAULT_STAGE_TARGETS,
    },
    {
        "id": "mealwiki",
        "name": "밀위키 (MealWiki)",
        "tagline": "유명 브랜드와 같은 제조사 대체품 큐레이션 (식약처 공공데이터) · 밀프랩 계산기",
        "domain": "mealwiki.wingcraft.co",
        "health_url": "https://mealwiki.wingcraft.co/api/health",
        "status": "active",
        "accent_color": "#059669",
        "ga4_property_id": "",
        "gsc_site_url": "sc-domain:wingcraft.co",
        "travelpayouts_marker": "",
        "repo": "wingcraft-co/mealwiki",
        "deploy_mode": "home-deployer",
        "stage_targets": DEFAULT_STAGE_TARGETS,
    },
    {
        "id": "localseat",
        "name": "LocalsEat (로컬 식당)",
        "tagline": "치앙마이 로컬 식당 · 내 숙소·현재 위치 기준, 현지인이 가는 식당",
        "domain": "localseat.wingcraft.co",
        "health_url": "https://localseat.wingcraft.co/api/health",
        "status": "active",
        "accent_color": "#e11d48",
        "ga4_property_id": "",
        "gsc_site_url": "sc-domain:wingcraft.co",
        "travelpayouts_marker": "",
        "repo": "wingcraft-co/localseat",
        "deploy_mode": "home-deployer",
        "stage_targets": DEFAULT_STAGE_TARGETS,
    },
]


# Taglines that earlier versions seeded but that no longer match the live services.
# Only rows still holding these exact strings are rewritten, so user edits are kept.
STALE_SEED_TAGLINES = {
    "mealwiki": ("밀프랩 예산 계산 · 쿠팡 단가 환산 · 밀키트 비교",),
}

# One-time data changes, applied in order and recorded in PRAGMA user_version.
# 1 (2026-12-12, 사용자 요청): urban-prep을 대시보드에서 제외(archived, 기록은 보존), localseat 추가.
SCHEMA_DATA_VERSION = 1

# Columns added after the first release (name, SQL type + default).
PROJECT_EXTRA_COLUMNS = (
    ("repo", "TEXT NOT NULL DEFAULT ''"),
    ("deploy_mode", "TEXT NOT NULL DEFAULT ''"),
    ("last_health_detail_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("last_deploy_sha", "TEXT NOT NULL DEFAULT ''"),
    ("last_deploy_title", "TEXT NOT NULL DEFAULT ''"),
    ("last_deploy_at", "TEXT"),
    ("last_deploy_url", "TEXT NOT NULL DEFAULT ''"),
    ("deploy_failed_open", "INTEGER"),
    ("deploy_checked_at", "TEXT"),
    ("deploy_error", "TEXT NOT NULL DEFAULT ''"),
)


def db_path() -> Path:
    data_dir = Path(os.environ.get("OPS_DATA_DIR", "/app/data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "ops.db"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_kst() -> date:
    return datetime.now(KST).date()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    path = db_path()
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                tagline TEXT NOT NULL DEFAULT '',
                domain TEXT NOT NULL DEFAULT '',
                health_url TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                accent_color TEXT NOT NULL DEFAULT '#2563eb',
                ga4_property_id TEXT NOT NULL DEFAULT '',
                gsc_site_url TEXT NOT NULL DEFAULT '',
                travelpayouts_marker TEXT NOT NULL DEFAULT '',
                stage_targets_json TEXT NOT NULL,
                last_health_ok INTEGER,
                last_health_code INTEGER,
                last_health_ms INTEGER,
                last_health_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_traffic (
                date TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source TEXT NOT NULL,
                users INTEGER NOT NULL DEFAULT 0,
                sessions INTEGER NOT NULL DEFAULT 0,
                pageviews INTEGER NOT NULL DEFAULT 0,
                affiliate_clicks INTEGER NOT NULL DEFAULT 0,
                impressions INTEGER NOT NULL DEFAULT 0,
                search_clicks INTEGER NOT NULL DEFAULT 0,
                avg_position REAL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (date, project_id, source)
            );

            CREATE TABLE IF NOT EXISTS daily_page_metrics (
                date TEXT NOT NULL,
                project_id TEXT NOT NULL,
                path TEXT NOT NULL,
                views INTEGER NOT NULL DEFAULT 0,
                affiliate_clicks INTEGER NOT NULL DEFAULT 0,
                top_offer_id TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (date, project_id, path)
            );

            CREATE TABLE IF NOT EXISTS revenue_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                project_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                sub_id TEXT NOT NULL DEFAULT '',
                currency TEXT NOT NULL DEFAULT 'KRW',
                amount_original REAL NOT NULL,
                fx_rate_krw REAL NOT NULL DEFAULT 1.0,
                amount_krw INTEGER NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0,
                conversions INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'confirmed',
                entry_mode TEXT NOT NULL DEFAULT 'manual',
                external_ref TEXT UNIQUE,
                memo TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_revenue_date_project
                ON revenue_entries (date, project_id);

            CREATE TABLE IF NOT EXISTS cost_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                project_id TEXT NOT NULL DEFAULT 'shared',
                category TEXT NOT NULL,
                vendor TEXT NOT NULL,
                amount_krw INTEGER NOT NULL,
                is_recurring INTEGER NOT NULL DEFAULT 0,
                memo TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_cost_date_project
                ON cost_entries (date, project_id);

            CREATE TABLE IF NOT EXISTS time_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                project_id TEXT NOT NULL,
                hours REAL NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_time_date_project
                ON time_entries (date, project_id);

            -- Distinct GA4 activeUsers for a whole period ('30d' window or 'YYYY-MM').
            -- Summing daily activeUsers counts a returning visitor once per day, so it overstates visitors.
            CREATE TABLE IF NOT EXISTS ga4_period_users (
                project_id TEXT NOT NULL,
                period TEXT NOT NULL,
                active_users INTEGER NOT NULL DEFAULT 0,
                start_date TEXT NOT NULL DEFAULT '',
                end_date TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (project_id, period)
            );

            CREATE TABLE IF NOT EXISTS sync_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                connector TEXT NOT NULL,
                project_id TEXT NOT NULL DEFAULT 'all',
                status TEXT NOT NULL,
                records_synced INTEGER NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '',
                started_at TEXT NOT NULL,
                finished_at TEXT NOT NULL
            );
            """
        )

        # Seed default projects only if table is empty.
        count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        _migrate_projects(conn)
        if count == 0:
            for proj in DEFAULT_PROJECTS:
                _insert_seed_project(conn, proj)
            conn.execute(f"PRAGMA user_version = {SCHEMA_DATA_VERSION}")
        _apply_data_versions(conn)


def _insert_seed_project(conn: sqlite3.Connection, proj: dict[str, Any]) -> None:
    ts = now_iso()
    pid_env = proj["id"].upper().replace("-", "_")
    conn.execute(
        """
        INSERT OR IGNORE INTO projects (
            id, name, tagline, domain, health_url, status, accent_color,
            ga4_property_id, gsc_site_url, travelpayouts_marker, repo, deploy_mode,
            stage_targets_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            proj["id"],
            proj["name"],
            proj["tagline"],
            proj["domain"],
            proj["health_url"],
            proj["status"],
            proj["accent_color"],
            os.getenv(f"GA4_PROPERTY_{pid_env}", proj["ga4_property_id"]),
            os.getenv(f"GSC_SITE_{pid_env}", proj["gsc_site_url"]),
            proj["travelpayouts_marker"],
            proj["repo"],
            proj["deploy_mode"],
            json.dumps(proj["stage_targets"], ensure_ascii=False),
            ts,
            ts,
        ),
    )


def _apply_data_versions(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version < 1:
        conn.execute(
            "UPDATE projects SET status = 'archived', updated_at = ? WHERE id = 'urban-prep'",
            (now_iso(),),
        )
        seed = next(p for p in DEFAULT_PROJECTS if p["id"] == "localseat")
        _insert_seed_project(conn, seed)
        version = 1
    conn.execute(f"PRAGMA user_version = {version}")


def _migrate_projects(conn: sqlite3.Connection) -> None:
    """Add new columns and correct stale seed values without touching user-edited fields."""
    existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    for name, ddl in PROJECT_EXTRA_COLUMNS:
        if name not in existing_cols:
            conn.execute(f"ALTER TABLE projects ADD COLUMN {name} {ddl}")

    defaults = {p["id"]: p for p in DEFAULT_PROJECTS}
    for project_id, stale in STALE_SEED_TAGLINES.items():
        seed = defaults[project_id]
        for old in stale:
            conn.execute(
                "UPDATE projects SET tagline = ? WHERE id = ? AND tagline = ?",
                (seed["tagline"], project_id, old),
            )
    for project_id, seed in defaults.items():
        conn.execute(
            "UPDATE projects SET repo = ? WHERE id = ? AND repo = ''",
            (seed["repo"], project_id),
        )
        conn.execute(
            "UPDATE projects SET deploy_mode = ? WHERE id = ? AND deploy_mode = ''",
            (seed["deploy_mode"], project_id),
        )


def _load_json_dict(raw: str | None) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _deserialize_project(row: sqlite3.Row) -> dict[str, Any]:
    targets = dict(DEFAULT_STAGE_TARGETS)
    try:
        targets.update(json.loads(row["stage_targets_json"]))
    except (TypeError, json.JSONDecodeError):
        pass
    return {
        "id": row["id"],
        "name": row["name"],
        "tagline": row["tagline"],
        "domain": row["domain"],
        "health_url": row["health_url"],
        "status": row["status"],
        "accent_color": row["accent_color"],
        "ga4_property_id": row["ga4_property_id"],
        "gsc_site_url": row["gsc_site_url"],
        "travelpayouts_marker": row["travelpayouts_marker"],
        "stage_targets": targets,
        "repo": row["repo"],
        "deploy_mode": row["deploy_mode"],
        "health": {
            "ok": None if row["last_health_ok"] is None else bool(row["last_health_ok"]),
            "status_code": row["last_health_code"],
            "latency_ms": row["last_health_ms"],
            "checked_at": row["last_health_at"],
            "detail": _load_json_dict(row["last_health_detail_json"]),
        },
        "deploy": {
            "sha": row["last_deploy_sha"],
            "title": row["last_deploy_title"],
            "deployed_at": row["last_deploy_at"],
            "url": row["last_deploy_url"],
            "failed_open": row["deploy_failed_open"],
            "checked_at": row["deploy_checked_at"],
            "error": row["deploy_error"],
        },
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_projects(*, include_archived: bool = True) -> list[dict[str, Any]]:
    """All projects. Archived ones are only for the settings screen (to restore them):
    the overview and every connector call this with include_archived=False."""
    where = "" if include_archived else "WHERE status != 'archived'"
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM projects {where}
            ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END, created_at ASC
            """
        ).fetchall()
    return [_deserialize_project(r) for r in rows]


def get_project(project_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _deserialize_project(row) if row else None


def create_project(payload: dict[str, Any]) -> dict[str, Any]:
    ts = now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, name, tagline, domain, health_url, status, accent_color,
                ga4_property_id, gsc_site_url, travelpayouts_marker,
                repo, deploy_mode,
                stage_targets_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["id"],
                payload["name"],
                payload.get("tagline", ""),
                payload.get("domain", ""),
                payload.get("health_url", ""),
                payload.get("status", "active"),
                payload.get("accent_color", "#2563eb"),
                payload.get("ga4_property_id", ""),
                payload.get("gsc_site_url", ""),
                payload.get("travelpayouts_marker", ""),
                payload.get("repo", ""),
                payload.get("deploy_mode", ""),
                json.dumps(payload.get("stage_targets") or DEFAULT_STAGE_TARGETS, ensure_ascii=False),
                ts,
                ts,
            ),
        )
    project = get_project(payload["id"])
    assert project is not None
    return project


def update_project(project_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    existing = get_project(project_id)
    if not existing:
        return None
    fields: list[str] = []
    values: list[Any] = []
    scalar_keys = (
        "name",
        "tagline",
        "domain",
        "health_url",
        "status",
        "accent_color",
        "ga4_property_id",
        "gsc_site_url",
        "travelpayouts_marker",
        "repo",
        "deploy_mode",
    )
    for key in scalar_keys:
        if key in updates and updates[key] is not None:
            fields.append(f"{key} = ?")
            values.append(updates[key])
    if "stage_targets" in updates and updates["stage_targets"] is not None:
        fields.append("stage_targets_json = ?")
        values.append(json.dumps(updates["stage_targets"], ensure_ascii=False))
    if not fields:
        return existing
    fields.append("updated_at = ?")
    values.append(now_iso())
    values.append(project_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE projects SET {', '.join(fields)} WHERE id = ?", values)
    return get_project(project_id)


def update_project_health(
    project_id: str,
    *,
    ok: bool,
    status_code: int | None,
    latency_ms: int | None,
    detail: dict[str, Any] | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE projects
               SET last_health_ok = ?,
                   last_health_code = ?,
                   last_health_ms = ?,
                   last_health_at = ?,
                   last_health_detail_json = ?
             WHERE id = ?
            """,
            (
                1 if ok else 0,
                status_code,
                latency_ms,
                now_iso(),
                json.dumps(detail or {}, ensure_ascii=False),
                project_id,
            ),
        )


def update_project_deploy(
    project_id: str,
    *,
    sha: str = "",
    title: str = "",
    deployed_at: str | None = None,
    url: str = "",
    failed_open: int | None = None,
    error: str = "",
) -> None:
    with get_conn() as conn:
        if error:
            # Keep the last known deploy; only record that this check failed.
            conn.execute(
                "UPDATE projects SET deploy_error = ?, deploy_checked_at = ? WHERE id = ?",
                (error[:200], now_iso(), project_id),
            )
            return
        conn.execute(
            """
            UPDATE projects
               SET last_deploy_sha = ?, last_deploy_title = ?, last_deploy_at = ?,
                   last_deploy_url = ?, deploy_failed_open = ?, deploy_checked_at = ?, deploy_error = ''
             WHERE id = ?
            """,
            (sha, title[:200], deployed_at, url, failed_open, now_iso(), project_id),
        )


def upsert_period_users(
    *, project_id: str, period: str, active_users: int, start_date: str, end_date: str
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO ga4_period_users (project_id, period, active_users, start_date, end_date, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id, period) DO UPDATE SET
                active_users = excluded.active_users,
                start_date = excluded.start_date,
                end_date = excluded.end_date,
                updated_at = excluded.updated_at
            """,
            (project_id, period, int(active_users), start_date, end_date, now_iso()),
        )


def _period_users(conn: sqlite3.Connection, project_id: str | None, period: str) -> int | None:
    """Distinct GA4 users for a period (summed across projects when project_id is None)."""
    if project_id is None:
        row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(active_users), 0) AS total FROM ga4_period_users WHERE period = ?",
            (period,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(active_users), 0) AS total FROM ga4_period_users "
            "WHERE period = ? AND project_id = ?",
            (period, project_id),
        ).fetchone()
    return int(row["total"]) if row["n"] else None


def insert_revenue(entry: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Insert a revenue entry. Returns (row_dict, created). Deduplicates on external_ref."""
    amount_krw = entry.get("amount_krw")
    if amount_krw is None:
        amount_krw = int(round(float(entry["amount_original"]) * float(entry.get("fx_rate_krw", 1.0))))
    ts = now_iso()
    ext_ref = entry.get("external_ref") or None
    with get_conn() as conn:
        if ext_ref:
            existing = conn.execute(
                "SELECT * FROM revenue_entries WHERE external_ref = ?",
                (ext_ref,),
            ).fetchone()
            if existing:
                # Update status/amount when API updates an estimated booking to confirmed/paid.
                conn.execute(
                    """
                    UPDATE revenue_entries
                       SET amount_original = ?, fx_rate_krw = ?, amount_krw = ?,
                           clicks = ?, conversions = ?, status = ?, memo = ?
                     WHERE id = ?
                    """,
                    (
                        float(entry["amount_original"]),
                        float(entry.get("fx_rate_krw", 1.0)),
                        amount_krw,
                        int(entry.get("clicks", 0)),
                        int(entry.get("conversions", 0)),
                        entry.get("status", "confirmed"),
                        entry.get("memo", ""),
                        existing["id"],
                    ),
                )
                row = conn.execute("SELECT * FROM revenue_entries WHERE id = ?", (existing["id"],)).fetchone()
                return dict(row), False

        cur = conn.execute(
            """
            INSERT INTO revenue_entries (
                date, project_id, channel, sub_id, currency,
                amount_original, fx_rate_krw, amount_krw,
                clicks, conversions, status, entry_mode, external_ref, memo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry["date"],
                entry["project_id"],
                entry["channel"],
                entry.get("sub_id", ""),
                entry.get("currency", "KRW"),
                float(entry["amount_original"]),
                float(entry.get("fx_rate_krw", 1.0)),
                amount_krw,
                int(entry.get("clicks", 0)),
                int(entry.get("conversions", 0)),
                entry.get("status", "confirmed"),
                entry.get("entry_mode", "manual"),
                ext_ref,
                entry.get("memo", ""),
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM revenue_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row), True


def delete_revenue(entry_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM revenue_entries WHERE id = ?", (entry_id,))
    return cur.rowcount > 0


def list_revenue(
    *,
    project_id: str | None = None,
    month: str | None = None,
    channel: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if project_id and project_id != "all":
        clauses.append("project_id = ?")
        params.append(project_id)
    if month:
        clauses.append("substr(date, 1, 7) = ?")
        params.append(month)
    if channel and channel != "all":
        clauses.append("channel = ?")
        params.append(channel)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM revenue_entries {where} ORDER BY date DESC, id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def insert_cost(entry: dict[str, Any]) -> dict[str, Any]:
    ts = now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO cost_entries (
                date, project_id, category, vendor, amount_krw, is_recurring, memo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry["date"],
                entry.get("project_id", "shared"),
                entry["category"],
                entry["vendor"],
                int(entry["amount_krw"]),
                1 if entry.get("is_recurring") else 0,
                entry.get("memo", ""),
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM cost_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    result = dict(row)
    result["is_recurring"] = bool(result["is_recurring"])
    return result


def delete_cost(entry_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM cost_entries WHERE id = ?", (entry_id,))
    return cur.rowcount > 0


def list_costs(
    *,
    project_id: str | None = None,
    month: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if project_id and project_id != "all":
        clauses.append("project_id = ?")
        params.append(project_id)
    if month:
        clauses.append("substr(date, 1, 7) = ?")
        params.append(month)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM cost_entries {where} ORDER BY date DESC, id DESC LIMIT ?",
            params,
        ).fetchall()
    results = []
    for r in rows:
        item = dict(r)
        item["is_recurring"] = bool(item["is_recurring"])
        results.append(item)
    return results


def insert_time_entry(entry: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO time_entries (date, project_id, hours, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                entry["date"],
                entry["project_id"],
                round(float(entry["hours"]), 2),
                entry.get("note", ""),
                now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM time_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def delete_time_entry(entry_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM time_entries WHERE id = ?", (entry_id,))
    return cur.rowcount > 0


def list_time_entries(*, project_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if project_id and project_id != "all":
        clauses.append("project_id = ?")
        params.append(project_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM time_entries {where} ORDER BY date DESC, id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_daily_traffic(entry: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO daily_traffic (
                date, project_id, source, users, sessions, pageviews,
                affiliate_clicks, impressions, search_clicks, avg_position, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date, project_id, source) DO UPDATE SET
                users = excluded.users,
                sessions = excluded.sessions,
                pageviews = excluded.pageviews,
                affiliate_clicks = excluded.affiliate_clicks,
                impressions = excluded.impressions,
                search_clicks = excluded.search_clicks,
                avg_position = excluded.avg_position,
                updated_at = excluded.updated_at
            """,
            (
                entry["date"],
                entry["project_id"],
                entry["source"],
                int(entry.get("users", 0)),
                int(entry.get("sessions", 0)),
                int(entry.get("pageviews", 0)),
                int(entry.get("affiliate_clicks", 0)),
                int(entry.get("impressions", 0)),
                int(entry.get("search_clicks", 0)),
                entry.get("avg_position"),
                now_iso(),
            ),
        )


def upsert_page_metric(
    *,
    date_str: str,
    project_id: str,
    path: str,
    views: int,
    affiliate_clicks: int,
    top_offer_id: str = "",
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO daily_page_metrics (
                date, project_id, path, views, affiliate_clicks, top_offer_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date, project_id, path) DO UPDATE SET
                views = excluded.views,
                affiliate_clicks = excluded.affiliate_clicks,
                top_offer_id = excluded.top_offer_id,
                updated_at = excluded.updated_at
            """,
            (date_str, project_id, path, views, affiliate_clicks, top_offer_id, now_iso()),
        )


def record_sync_run(
    *,
    connector: str,
    project_id: str,
    status: str,
    records_synced: int,
    message: str,
    started_at: str,
    finished_at: str | None = None,
) -> dict[str, Any]:
    fin = finished_at or now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO sync_runs (
                connector, project_id, status, records_synced, message, started_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (connector, project_id, status, records_synced, message[:300], started_at, fin),
        )
        row = conn.execute("SELECT * FROM sync_runs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def list_sync_runs(limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def _recent_months(count: int, anchor: date) -> list[str]:
    months: list[str] = []
    year = anchor.year
    month = anchor.month
    for _ in range(count):
        months.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    months.reverse()
    return months


def _stage_status(mau: int, net_profit_krw: int, targets: dict[str, int]) -> dict[str, Any]:
    def pct(val: int, goal: int) -> float:
        if goal <= 0:
            return 100.0
        return round(min(100.0, max(0.0, (val / goal) * 100.0)), 1)

    short_ready = mau >= targets["short_mau"] or net_profit_krw >= targets["short_profit_krw"]
    split_ready = mau >= targets["domain_split_mau"] or net_profit_krw >= targets["domain_split_profit_krw"]
    long_ready = mau >= targets["long_mau"] or net_profit_krw >= targets["long_profit_krw"]

    if long_ready:
        current_stage = "exit_ready"
        stage_label = "장기 목표 달성 · 엑싯 준비"
    elif split_ready:
        current_stage = "domain_split"
        stage_label = "도메인 분리 기준 돌파"
    elif short_ready:
        current_stage = "monetizing"
        stage_label = "단기 검증 통과 · 성장 중"
    else:
        current_stage = "validation"
        stage_label = "단기 시장 검증 중"

    return {
        "current_stage": current_stage,
        "stage_label": stage_label,
        "domain_split_ready": split_ready,
        "short_mau_pct": pct(mau, targets["short_mau"]),
        "short_profit_pct": pct(net_profit_krw, targets["short_profit_krw"]),
        "domain_split_mau_pct": pct(mau, targets["domain_split_mau"]),
        "domain_split_profit_pct": pct(net_profit_krw, targets["domain_split_profit_krw"]),
        "long_mau_pct": pct(mau, targets["long_mau"]),
        "long_profit_pct": pct(net_profit_krw, targets["long_profit_krw"]),
    }


def _project_month_stats(
    conn: sqlite3.Connection,
    project_id: str,
    month_str: str,
    last_30d_start: str,
) -> dict[str, Any]:
    rev = conn.execute(
        """
        SELECT COALESCE(SUM(amount_krw), 0) AS total_krw,
               COALESCE(SUM(CASE WHEN status = 'confirmed' OR status = 'paid' THEN amount_krw ELSE 0 END), 0) AS confirmed_krw,
               COALESCE(SUM(CASE WHEN status = 'estimated' THEN amount_krw ELSE 0 END), 0) AS estimated_krw,
               COALESCE(SUM(clicks), 0) AS rev_clicks,
               COALESCE(SUM(conversions), 0) AS conversions
          FROM revenue_entries
         WHERE project_id = ? AND substr(date, 1, 7) = ?
        """,
        (project_id, month_str),
    ).fetchone()

    cost = conn.execute(
        """
        SELECT COALESCE(SUM(amount_krw), 0) AS total_krw
          FROM cost_entries
         WHERE project_id = ? AND substr(date, 1, 7) = ?
        """,
        (project_id, month_str),
    ).fetchone()

    traffic = conn.execute(
        """
        SELECT COALESCE(SUM(users), 0) AS users,
               COALESCE(SUM(pageviews), 0) AS pageviews,
               COALESCE(SUM(CASE WHEN source != 'travelpayouts' THEN affiliate_clicks ELSE 0 END), 0) AS web_clicks,
               COALESCE(SUM(CASE WHEN source = 'travelpayouts' THEN affiliate_clicks ELSE 0 END), 0) AS tp_clicks,
               COALESCE(SUM(impressions), 0) AS impressions,
               COALESCE(SUM(search_clicks), 0) AS search_clicks
          FROM daily_traffic
         WHERE project_id = ? AND date >= ?
        """,
        (project_id, last_30d_start),
    ).fetchone()

    revenue_krw = int(rev["total_krw"])
    cost_krw = int(cost["total_krw"])
    net_profit_krw = revenue_krw - cost_krw
    distinct_users = _period_users(conn, project_id, "30d")
    users_30d = distinct_users if distinct_users is not None else int(traffic["users"])
    pageviews_30d = int(traffic["pageviews"])
    affiliate_clicks_30d = max(int(traffic["web_clicks"]), int(traffic["tp_clicks"]), int(rev["rev_clicks"]))
    ctr_pct = round((affiliate_clicks_30d / users_30d) * 100.0, 2) if users_30d > 0 else 0.0
    rpm_krw = int(round((revenue_krw / pageviews_30d) * 1000)) if pageviews_30d > 0 else 0
    epc_krw = int(round(revenue_krw / affiliate_clicks_30d)) if affiliate_clicks_30d > 0 else 0

    return {
        "revenue_krw": revenue_krw,
        "confirmed_revenue_krw": int(rev["confirmed_krw"]),
        "estimated_revenue_krw": int(rev["estimated_krw"]),
        "cost_krw": cost_krw,
        "net_profit_krw": net_profit_krw,
        "margin_pct": round((net_profit_krw / revenue_krw) * 100.0, 1) if revenue_krw > 0 else 0.0,
        "users_30d": users_30d,
        # True: GA4 distinct activeUsers for the 30-day window. False: sum of daily users (overcounts repeat visitors).
        "users_30d_distinct": distinct_users is not None,
        "pageviews_30d": pageviews_30d,
        "affiliate_clicks_30d": affiliate_clicks_30d,
        "search_clicks_30d": int(traffic["search_clicks"]),
        "search_impressions_30d": int(traffic["impressions"]),
        "conversions_month": int(rev["conversions"]),
        "ctr_pct": ctr_pct,
        "rpm_krw": rpm_krw,
        "epc_krw": epc_krw,
    }


def _classify_subsidiary(proj: dict[str, Any], stats: dict[str, Any], stage: dict[str, Any]) -> tuple[str, str]:
    """Place a project into the 2x2 holding-company strategic matrix and give 1 executive action."""
    if proj["status"] != "active":
        return "park", "보류 유지 (고정비 ₩0)"
    users = stats["users_30d"]
    net = stats["net_profit_krw"]
    ctr = stats["ctr_pct"]
    t = proj["stage_targets"]
    high_traffic = users >= max(1, t["short_mau"])
    # Clicks alone are not conversions: efficiency needs actual revenue, not just a high click rate.
    has_revenue = stats["revenue_krw"] > 0
    high_efficiency = (
        stage["domain_split_ready"]
        or net >= max(1, t["short_profit_krw"])
        or (has_revenue and users > 0 and ctr >= 6.0)
    )

    if stage["domain_split_ready"]:
        return "star", "독립 도메인 이전 · pSEO 스케일업"
    if high_traffic and high_efficiency:
        return "star", "고단가 제휴 확대 · 도메인 분리 임박"
    if not high_traffic and (high_efficiency or net > 0):
        return "gem", "전환 검증됨 · SEO 검색 유입 집중 투자"
    if high_traffic and not high_efficiency:
        return "leak", "유입 대비 수익 저조 · 제휴/CTA 전면 개편"
    if users > 0:
        return "park", "초기 검증 중 · 90일 트래픽/CTR 추적"
    return "park", "GA4·제휴 계측 연결 필요"


def _short_name(project: dict[str, Any]) -> str:
    return project["name"].split(" ")[0]


def _manwon(value: int) -> str:
    """Compact KRW label for station names (e.g. 300000 -> '30만', 100000000 -> '1억')."""
    if value >= 100_000_000:
        eok = value / 100_000_000
        return f"{eok:.1f}".rstrip("0").rstrip(".") + "억"
    if value >= 10_000:
        return f"{round(value / 10_000):,}만"
    return f"{value:,}원"


def _exit_profit_threshold(targets: dict[str, int]) -> int:
    """Monthly net profit needed so that ×30 reaches the target exit price."""
    return max(int(targets["long_profit_krw"]) + 1, -(-int(targets["target_exit_krw"]) // EXIT_MULTIPLE))


def build_stations(targets: dict[str, int]) -> list[dict[str, Any]]:
    """5 milestone stations on the project track: 검증 → 월 30만 → 도메인 분리 → 월 300만 → 엑싯."""
    return [
        {"index": 0, "key": "validation", "label": "계측 · 검증", "profit_krw": 0, "mau": 0},
        {
            "index": 1,
            "key": "short",
            "label": f"월 {_manwon(targets['short_profit_krw'])}",
            "profit_krw": int(targets["short_profit_krw"]),
            "mau": int(targets["short_mau"]),
        },
        {
            "index": 2,
            "key": "domain_split",
            "label": f"도메인 분리 {_manwon(targets['domain_split_profit_krw'])}",
            "profit_krw": int(targets["domain_split_profit_krw"]),
            "mau": int(targets["domain_split_mau"]),
        },
        {
            "index": 3,
            "key": "long",
            "label": f"월 {_manwon(targets['long_profit_krw'])}",
            "profit_krw": int(targets["long_profit_krw"]),
            "mau": int(targets["long_mau"]),
        },
        {
            "index": 4,
            "key": "exit",
            "label": f"엑싯 ×{EXIT_MULTIPLE}",
            "profit_krw": _exit_profit_threshold(targets),
            "mau": 0,
        },
    ]


def _segment_progress(value: float, thresholds: list[int]) -> float:
    """Continuous position along ascending thresholds (index 0 = 0)."""
    if value <= 0:
        return 0.0
    for idx in range(1, len(thresholds)):
        lo, hi = thresholds[idx - 1], thresholds[idx]
        if hi <= 0:
            continue
        if value < hi:
            span = max(1, hi - lo)
            return round((idx - 1) + max(0.0, (value - lo) / span), 3)
    return float(len(thresholds) - 1)


def compute_track_progress(net_profit_krw: int, mau: int, targets: dict[str, int]) -> float:
    """0.0 ~ 4.0 position. Stations 1~3 accept profit OR MAU (same rule as _stage_status); 엑싯 is profit only."""
    stations = build_stations(targets)
    profit_thresholds = [s["profit_krw"] for s in stations]
    profit_pos = _segment_progress(net_profit_krw, profit_thresholds)
    mau_thresholds = [s["mau"] for s in stations[:4]]
    mau_pos = min(3.0, _segment_progress(mau, mau_thresholds))
    return round(min(float(TRACK_LAST_STATION), max(profit_pos, mau_pos)), 3)


def compute_cmgr(completed_net_series: list[int]) -> tuple[float | None, int]:
    """Compound monthly growth over the last 3 completed months.

    Returns (cmgr_pct, months_still_needed). Needs at least 2 positive months in the window.
    """
    window = completed_net_series[-3:]
    positives = [(i, v) for i, v in enumerate(window) if v > 0]
    if len(positives) < 2:
        return None, 2 - len(positives)
    (i0, v0), (i1, v1) = positives[0], positives[-1]
    periods = max(1, i1 - i0)
    cmgr = (v1 / v0) ** (1.0 / periods) - 1.0
    return round(cmgr * 100.0, 1), 0


def compute_eta_days(basis_net_krw: int, target_net_krw: int, cmgr_pct: float | None) -> int | None:
    """Days until monthly net reaches target, assuming the current CMGR continues."""
    if basis_net_krw >= target_net_krw:
        return 0
    if basis_net_krw <= 0 or cmgr_pct is None or cmgr_pct <= 0:
        return None
    months_needed = math.log(target_net_krw / basis_net_krw) / math.log(1.0 + cmgr_pct / 100.0)
    return int(round(months_needed * 30.4))


def format_eta(days: int | None, anchor: date) -> str:
    if days is None:
        return ""
    if days <= 0:
        return "도착"
    if days > 365 * 5:
        return "5년 이상"
    if days < 45:
        return f"약 {days}일"
    eta_date = anchor + timedelta(days=days)
    return f"약 {round(days / 30.4)}개월 ({eta_date.strftime('%Y-%m')})"


def _direction_hint(
    proj: dict[str, Any],
    stats: dict[str, Any],
    progress: float,
    net_30d: int,
) -> str:
    t = proj["stage_targets"]
    users = stats["users_30d"]
    ctr = stats["ctr_pct"]
    if proj["status"] != "active":
        return "보류 중 · 고정비 0 유지, 다른 프로젝트가 분리역을 지나면 재개 검토"
    if proj["health"]["ok"] is False:
        return "서버 응답 없음 · 컨테이너·터널부터 복구"
    if users == 0 and stats["revenue_krw"] == 0 and net_30d <= 0:
        return "GA4·제휴 계측 연결 → 첫 방문·첫 클릭 확인"
    if progress >= TRACK_LAST_STATION:
        return "엑싯 기준 도달 · 12개월 P&L 정리하고 매각 준비"
    if progress >= 2:
        return "도메인 분리 실행 · 단독 매각 가능한 구조로 독립"
    if users > 0 and stats["revenue_krw"] == 0:
        clicks = stats["affiliate_clicks_30d"]
        if clicks > 0:
            return f"제휴 클릭 {clicks:,}회 · 아직 확정 수익 없음, 클릭이 몰리는 오퍼의 예약·구매 전환 확인"
        return "방문은 있음 · 상위 페이지에 첫 제휴 CTA 배치"
    if users >= max(1, t["short_mau"]) and ctr < 3.0:
        return "유입은 충분 · CTA 위치와 고단가 제휴로 전환율 올리기"
    if users < max(1, t["short_mau"]) and stats["revenue_krw"] > 0:
        return "전환은 검증됨 · SEO 페이지를 늘려 유입 키우기"
    return "유입과 전환을 함께 · 상위 페이지 제휴 배치 점검"


def build_project_track(
    proj: dict[str, Any],
    stats: dict[str, Any],
    *,
    net_series: list[int],
    rev_series: list[int],
    cost_series: list[int],
    hours_30d: float,
    net_30d: int,
    anchor: date,
) -> dict[str, Any]:
    """Milestone track (노선도) data for one project."""
    targets = proj["stage_targets"]
    stations = build_stations(targets)

    # Current month is partial → position uses the better of (this month, last completed month).
    current_net = net_series[-1] if net_series else stats["net_profit_krw"]
    last_net = net_series[-2] if len(net_series) >= 2 else current_net
    if len(net_series) >= 2 and last_net > current_net:
        basis_net, basis_rev, basis_cost = last_net, rev_series[-2], cost_series[-2]
    else:
        basis_net, basis_rev, basis_cost = current_net, (rev_series[-1] if rev_series else 0), (
            cost_series[-1] if cost_series else 0
        )

    progress = compute_track_progress(basis_net, stats["users_30d"], targets)
    cmgr_pct, months_needed = compute_cmgr(net_series[:-1])

    at_end = progress >= TRACK_LAST_STATION
    next_index = TRACK_LAST_STATION if at_end else min(TRACK_LAST_STATION, int(math.floor(progress)) + 1)
    next_station = stations[next_index]
    next_gap = max(0, next_station["profit_krw"] - max(0, basis_net))

    eta_days: int | None
    if at_end:
        eta_days, eta_label = 0, "엑싯 기준 도달"
    elif proj["status"] != "active":
        eta_days, eta_label = None, "운휴"
    elif basis_net <= 0:
        eta_days, eta_label = None, "첫 수익이 생기면 계산"
    elif cmgr_pct is None:
        eta_days, eta_label = None, f"데이터 {months_needed}개월 더 필요"
    elif cmgr_pct <= 0:
        eta_days, eta_label = None, "성장 정체 · 현재 추세로는 도달 어려움"
    else:
        eta_days = compute_eta_days(basis_net, next_station["profit_krw"], cmgr_pct)
        eta_label = format_eta(eta_days, anchor)

    exit_eta_days = (
        0 if at_end else compute_eta_days(basis_net, stations[-1]["profit_krw"], cmgr_pct)
        if proj["status"] == "active"
        else None
    )

    if at_end:
        gap_label = "목표 엑싯 기준 도달"
    elif next_index in (1, 2, 3) and next_station["mau"] > 0:
        mau_gap = max(0, next_station["mau"] - stats["users_30d"])
        gap_label = f"월 순이익 ₩{next_gap:,} 더 · 또는 방문자 {mau_gap:,}명 더"
    else:
        gap_label = f"월 순이익 ₩{next_gap:,} 더 (목표 엑싯 ₩{int(targets['target_exit_krw']):,})"

    return {
        "track_progress": progress,
        "next_station_index": next_index,
        "next_station_label": next_station["label"],
        "next_gap_krw": next_gap,
        "next_gap_label": gap_label,
        "cmgr_pct": cmgr_pct,
        "eta_days": eta_days,
        "eta_label": eta_label,
        "exit_eta_days": exit_eta_days,
        "exit_eta_label": format_eta(exit_eta_days, anchor) if exit_eta_days is not None else "",
        "direction_hint": _direction_hint(proj, stats, progress, net_30d),
        "hours_30d": round(hours_30d, 1),
        "net_30d_krw": net_30d,
        "krw_per_hour": int(round(net_30d / hours_30d)) if hours_30d > 0 else None,
        "basis_net_krw": basis_net,
        "basis_revenue_krw": basis_rev,
        "basis_cost_krw": basis_cost,
        "net_series": net_series,
        "stations": stations,
    }


def _build_direction_brief(
    scope: str,
    portfolio: list[dict[str, Any]],
    scope_net: int,
    scope_users: int,
) -> str:
    """One plain sentence: where am I, where next, where is the bottleneck."""
    active = [p for p in portfolio if p["status"] == "active"]
    down = [_short_name(p) for p in active if p["health"]["ok"] is False]
    if down:
        return f"{', '.join(down)} 서버가 응답하지 않습니다. 오늘은 복구가 먼저입니다."

    if scope != "all":
        target = next((p for p in portfolio if p["id"] == scope), None)
        if not target:
            return "선택한 프로젝트 데이터를 찾을 수 없습니다."
        tr = target["track"]
        eta = f", {tr['eta_label']}" if tr["eta_label"] else ""
        return (
            f"{_short_name(target)}의 다음 역은 '{tr['next_station_label']}'입니다"
            f"({tr['next_gap_label']}{eta}). 지금 방향: {tr['direction_hint']}."
        )

    if not active:
        return "운영 중인 프로젝트가 없습니다. 하나를 골라 첫 역으로 출발하세요."

    if scope_net <= 0 and scope_users == 0 and all(p["track"]["net_30d_krw"] <= 0 for p in active):
        return "아직 모든 프로젝트가 출발역에 있습니다. GA4·제휴 계측을 연결하고 첫 수익을 기록하면 노선도가 움직이기 시작합니다."

    leader = max(active, key=lambda p: (p["track"]["track_progress"], p["metrics"]["net_profit_krw"]))
    lt = leader["track"]
    parts = [f"{_short_name(leader)}가 가장 앞서 있고 다음 역은 '{lt['next_station_label']}'입니다"]
    if lt["eta_days"]:
        parts[0] += f"({lt['eta_label']})"
    parts[0] += "."

    with_hours = [p for p in active if p["track"]["krw_per_hour"] is not None]
    if len(with_hours) >= 1:
        best = max(with_hours, key=lambda p: p["track"]["krw_per_hour"])
        parts.append(f"시간당 순이익은 {_short_name(best)}가 가장 높습니다(₩{best['track']['krw_per_hour']:,}/h).")
    laggards = [p for p in active if p["id"] != leader["id"]]
    if laggards:
        lag = min(laggards, key=lambda p: p["track"]["track_progress"])
        parts.append(f"{_short_name(lag)}: {lag['track']['direction_hint']}.")
    else:
        parts.append(f"지금 방향: {lt['direction_hint']}.")
    return " ".join(parts)


def _project_track_inputs(
    conn: sqlite3.Connection,
    project_id: str,
    first_month: str,
    last_30d_start: str,
) -> tuple[dict[str, int], dict[str, int], float, int]:
    """Monthly revenue/cost (for growth), plus 30-day hours and 30-day net (for ₩/h)."""
    rev_rows = conn.execute(
        """
        SELECT substr(date, 1, 7) AS ym, COALESCE(SUM(amount_krw), 0) AS total
          FROM revenue_entries
         WHERE project_id = ? AND substr(date, 1, 7) >= ?
         GROUP BY ym
        """,
        (project_id, first_month),
    ).fetchall()
    cost_rows = conn.execute(
        """
        SELECT substr(date, 1, 7) AS ym, COALESCE(SUM(amount_krw), 0) AS total
          FROM cost_entries
         WHERE project_id = ? AND substr(date, 1, 7) >= ?
         GROUP BY ym
        """,
        (project_id, first_month),
    ).fetchall()
    hours = conn.execute(
        "SELECT COALESCE(SUM(hours), 0) FROM time_entries WHERE project_id = ? AND date >= ?",
        (project_id, last_30d_start),
    ).fetchone()[0]
    rev_30d = conn.execute(
        "SELECT COALESCE(SUM(amount_krw), 0) FROM revenue_entries WHERE project_id = ? AND date >= ?",
        (project_id, last_30d_start),
    ).fetchone()[0]
    cost_30d = conn.execute(
        "SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries WHERE project_id = ? AND date >= ?",
        (project_id, last_30d_start),
    ).fetchone()[0]
    return (
        {r["ym"]: int(r["total"]) for r in rev_rows},
        {r["ym"]: int(r["total"]) for r in cost_rows},
        float(hours or 0.0),
        int(rev_30d) - int(cost_30d),
    )


def build_overview(project_filter: str = "all", months: int = 6) -> dict[str, Any]:
    anchor = today_kst()
    current_month = anchor.strftime("%Y-%m")
    last_30d_start = (anchor - timedelta(days=29)).isoformat()
    month_list = _recent_months(months, anchor)
    track_months = _recent_months(6, anchor)
    projects = list_projects(include_archived=False)

    with get_conn() as conn:
        # 1. All projects (always returned so every track is visible on the map)
        portfolio: list[dict[str, Any]] = []
        for proj in projects:
            stats = _project_month_stats(conn, proj["id"], current_month, last_30d_start)
            stage = _stage_status(stats["users_30d"], stats["net_profit_krw"], proj["stage_targets"])
            quadrant, action = _classify_subsidiary(proj, stats, stage)
            rev_by_month, cost_by_month, hours_30d, net_30d = _project_track_inputs(
                conn, proj["id"], track_months[0], last_30d_start
            )
            rev_series = [rev_by_month.get(m, 0) for m in track_months]
            cost_series = [cost_by_month.get(m, 0) for m in track_months]
            net_series = [r - c for r, c in zip(rev_series, cost_series)]
            track = build_project_track(
                proj,
                stats,
                net_series=net_series,
                rev_series=rev_series,
                cost_series=cost_series,
                hours_30d=hours_30d,
                net_30d=net_30d,
                anchor=anchor,
            )
            portfolio.append(
                {
                    **proj,
                    "metrics": stats,
                    "stage": stage,
                    "quadrant": quadrant,
                    "strategy_action": action,
                    "valuation_30x_krw": max(0, stats["net_profit_krw"]) * 30,
                    "profit_share_pct": 0.0,
                    "track": track,
                }
            )

        total_pos_profit = sum(max(0, p["metrics"]["net_profit_krw"]) for p in portfolio)
        for p in portfolio:
            pos = max(0, p["metrics"]["net_profit_krw"])
            p["profit_share_pct"] = round((pos / total_pos_profit) * 100.0, 1) if total_pos_profit > 0 else 0.0

        # Shared studio cost for current month
        shared_cost_month = int(
            conn.execute(
                "SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries WHERE project_id = 'shared' AND substr(date, 1, 7) = ?",
                (current_month,),
            ).fetchone()[0]
        )

        # 2. Scope summary (either all projects + shared cost, or a single selected project)
        if project_filter == "all":
            scope_rev = sum(p["metrics"]["revenue_krw"] for p in portfolio)
            scope_confirmed = sum(p["metrics"]["confirmed_revenue_krw"] for p in portfolio)
            scope_estimated = sum(p["metrics"]["estimated_revenue_krw"] for p in portfolio)
            scope_cost = sum(p["metrics"]["cost_krw"] for p in portfolio) + shared_cost_month
            scope_users = sum(p["metrics"]["users_30d"] for p in portfolio)
            scope_pvs = sum(p["metrics"]["pageviews_30d"] for p in portfolio)
            scope_clicks = sum(p["metrics"]["affiliate_clicks_30d"] for p in portfolio)
            scope_search_clicks = sum(p["metrics"]["search_clicks_30d"] for p in portfolio)
            scope_targets = {
                key: sum(p["stage_targets"][key] for p in portfolio if p["status"] == "active")
                or DEFAULT_STAGE_TARGETS[key]
                for key in DEFAULT_STAGE_TARGETS
            }
        else:
            matched = next((p for p in portfolio if p["id"] == project_filter), None)
            if matched:
                m = matched["metrics"]
                scope_rev = m["revenue_krw"]
                scope_confirmed = m["confirmed_revenue_krw"]
                scope_estimated = m["estimated_revenue_krw"]
                scope_cost = m["cost_krw"]
                scope_users = m["users_30d"]
                scope_pvs = m["pageviews_30d"]
                scope_clicks = m["affiliate_clicks_30d"]
                scope_search_clicks = m["search_clicks_30d"]
                scope_targets = matched["stage_targets"]
            else:
                scope_rev = scope_confirmed = scope_estimated = scope_cost = 0
                scope_users = scope_pvs = scope_clicks = scope_search_clicks = 0
                scope_targets = dict(DEFAULT_STAGE_TARGETS)

        scope_net = scope_rev - scope_cost
        scope_margin = round((scope_net / scope_rev) * 100.0, 1) if scope_rev > 0 else 0.0
        scope_ctr = round((scope_clicks / scope_users) * 100.0, 2) if scope_users > 0 else 0.0
        scope_rpm = int(round((scope_rev / scope_pvs) * 1000)) if scope_pvs > 0 else 0
        scope_epc = int(round(scope_rev / scope_clicks)) if scope_clicks > 0 else 0

        # 3. Monthly P&L series (for chart and trailing average exit valuation)
        monthly_series: list[dict[str, Any]] = []
        for ym in month_list:
            if project_filter == "all":
                m_rev = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(amount_krw), 0) FROM revenue_entries WHERE substr(date, 1, 7) = ?",
                        (ym,),
                    ).fetchone()[0]
                )
                m_cost = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries WHERE substr(date, 1, 7) = ?",
                        (ym,),
                    ).fetchone()[0]
                )
                m_users = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(users), 0) FROM daily_traffic WHERE substr(date, 1, 7) = ?",
                        (ym,),
                    ).fetchone()[0]
                )
            else:
                m_rev = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(amount_krw), 0) FROM revenue_entries WHERE project_id = ? AND substr(date, 1, 7) = ?",
                        (project_filter, ym),
                    ).fetchone()[0]
                )
                m_cost = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries WHERE project_id = ? AND substr(date, 1, 7) = ?",
                        (project_filter, ym),
                    ).fetchone()[0]
                )
                m_users = int(
                    conn.execute(
                        "SELECT COALESCE(SUM(users), 0) FROM daily_traffic WHERE project_id = ? AND substr(date, 1, 7) = ?",
                        (project_filter, ym),
                    ).fetchone()[0]
                )
            month_distinct = _period_users(conn, None if project_filter == "all" else project_filter, ym)
            if month_distinct is not None:
                m_users = month_distinct
            monthly_series.append(
                {
                    "month": ym,
                    "revenue_krw": m_rev,
                    "cost_krw": m_cost,
                    "net_profit_krw": m_rev - m_cost,
                    "users": m_users,
                    "users_distinct": month_distinct is not None,
                }
            )

        # Trailing 3-month average net profit for exit valuation estimate (fallback to current month)
        recent_3 = [m["net_profit_krw"] for m in monthly_series[-3:] if m["revenue_krw"] > 0 or m["cost_krw"] > 0]
        avg_monthly_net = int(round(sum(recent_3) / len(recent_3))) if recent_3 else scope_net
        val_base = max(0, avg_monthly_net)

        prev_month_net = monthly_series[-2]["net_profit_krw"] if len(monthly_series) >= 2 else 0
        mom_net_delta = scope_net - prev_month_net

        # All-time cumulative totals
        if project_filter == "all":
            cum_rev = int(conn.execute("SELECT COALESCE(SUM(amount_krw), 0) FROM revenue_entries").fetchone()[0])
            cum_cost = int(conn.execute("SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries").fetchone()[0])
        else:
            cum_rev = int(
                conn.execute(
                    "SELECT COALESCE(SUM(amount_krw), 0) FROM revenue_entries WHERE project_id = ?",
                    (project_filter,),
                ).fetchone()[0]
            )
            cum_cost = int(
                conn.execute(
                    "SELECT COALESCE(SUM(amount_krw), 0) FROM cost_entries WHERE project_id = ?",
                    (project_filter,),
                ).fetchone()[0]
            )

        # Top revenue channels in the last 30 days for instant insight
        ch_where = "" if project_filter == "all" else "AND project_id = ?"
        ch_params: list[Any] = [last_30d_start] if project_filter == "all" else [last_30d_start, project_filter]
        ch_rows = conn.execute(
            f"""
            SELECT channel,
                   COALESCE(SUM(amount_krw), 0) AS revenue_krw,
                   COALESCE(SUM(clicks), 0) AS clicks,
                   COALESCE(SUM(conversions), 0) AS conversions
              FROM revenue_entries
             WHERE date >= ? {ch_where}
             GROUP BY channel
             ORDER BY revenue_krw DESC
             LIMIT 5
            """,
            ch_params,
        ).fetchall()
        ch_total = sum(int(r["revenue_krw"]) for r in ch_rows)
        top_channels = [
            {
                "channel": r["channel"],
                "revenue_krw": int(r["revenue_krw"]),
                "share_pct": round((int(r["revenue_krw"]) / ch_total) * 100.0, 1) if ch_total > 0 else 0.0,
                "clicks": int(r["clicks"]),
                "conversions": int(r["conversions"]),
                "epc_krw": int(round(int(r["revenue_krw"]) / int(r["clicks"]))) if int(r["clicks"]) > 0 else 0,
            }
            for r in ch_rows
        ]

    stage_info = _stage_status(scope_users, scope_net, scope_targets)
    direction_brief = _build_direction_brief(
        scope=project_filter,
        portfolio=portfolio,
        scope_net=scope_net,
        scope_users=scope_users,
    )
    scoped_projects = (
        portfolio if project_filter == "all" else [p for p in portfolio if p["id"] == project_filter]
    )
    scope_hours = round(sum(p["track"]["hours_30d"] for p in scoped_projects), 1)
    scope_net_30d = sum(p["track"]["net_30d_krw"] for p in scoped_projects)
    scope_krw_per_hour = int(round(scope_net_30d / scope_hours)) if scope_hours > 0 else None
    rail_source = next(
        (p for p in scoped_projects if p["status"] == "active"),
        scoped_projects[0] if scoped_projects else None,
    )
    stations = build_stations(rail_source["stage_targets"] if rail_source else dict(DEFAULT_STAGE_TARGETS))
    target_exit = int(scope_targets.get("target_exit_krw", DEFAULT_STAGE_TARGETS["target_exit_krw"]))
    insights = _build_insights(
        scope=project_filter,
        portfolio=portfolio,
        scope_rev=scope_rev,
        scope_net=scope_net,
        scope_users=scope_users,
        scope_ctr=scope_ctr,
        mom_net_delta=mom_net_delta,
        stage_targets=scope_targets,
        stage_info=stage_info,
        top_channels=top_channels,
    )

    return {
        "as_of_month": current_month,
        "scope": project_filter,
        "shared_cost_month_krw": shared_cost_month,
        "chairman_brief": direction_brief,  # legacy key (kept for older clients)
        "direction_brief": direction_brief,
        "stations": stations,
        "summary": {
            "revenue_krw": scope_rev,
            "confirmed_revenue_krw": scope_confirmed,
            "estimated_revenue_krw": scope_estimated,
            "cost_krw": scope_cost,
            "net_profit_krw": scope_net,
            "mom_net_delta_krw": mom_net_delta,
            "margin_pct": scope_margin,
            "users_30d": scope_users,
            "pageviews_30d": scope_pvs,
            "affiliate_clicks_30d": scope_clicks,
            "search_clicks_30d": scope_search_clicks,
            "ctr_pct": scope_ctr,
            "rpm_krw": scope_rpm,
            "epc_krw": scope_epc,
            "cumulative_revenue_krw": cum_rev,
            "cumulative_cost_krw": cum_cost,
            "cumulative_net_profit_krw": cum_rev - cum_cost,
            "hours_30d": scope_hours,
            "net_30d_krw": scope_net_30d,
            "krw_per_hour": scope_krw_per_hour,
        },
        "exit_valuation": {
            "trailing_avg_net_krw": avg_monthly_net,
            "conservative_24x_krw": val_base * 24,
            "base_30x_krw": val_base * 30,
            "premium_36x_krw": val_base * 36,
            "target_exit_krw": target_exit,
            "gap_to_target_krw": max(0, target_exit - val_base * 30),
        },
        "stage_targets": scope_targets,
        "stage": stage_info,
        "insights": insights,
        "top_channels": top_channels,
        "portfolio": portfolio,
        "monthly_series": monthly_series,
    }


def _build_insights(
    *,
    scope: str,
    portfolio: list[dict[str, Any]],
    scope_rev: int,
    scope_net: int,
    scope_users: int,
    scope_ctr: float,
    mom_net_delta: int,
    stage_targets: dict[str, int],
    stage_info: dict[str, Any],
    top_channels: list[dict[str, Any]],
) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []

    # 1. Health alerts always take priority
    down_projects = [p["name"].split(" ")[0] for p in portfolio if p["status"] == "active" and p["health"]["ok"] is False]
    if down_projects:
        items.append(
            {
                "tone": "warn",
                "tag": "장애 감지",
                "headline": f"{', '.join(down_projects)} 헬스체크 응답 실패",
                "action": "홈서버 컨테이너 상태와 Cloudflare Tunnel 연결을 즉시 확인하세요.",
            }
        )

    # 2. Domain-split / Milestone decision insight
    split_ready_projects = [p["name"].split(" ")[0] for p in portfolio if p["status"] == "active" and p["stage"]["domain_split_ready"]]
    if scope == "all" and split_ready_projects:
        items.append(
            {
                "tone": "win",
                "tag": "도메인 분리 적기",
                "headline": f"{', '.join(split_ready_projects)}가 독립 도메인 분리 기준을 돌파했습니다",
                "action": "색인이 더 커지기 전에 독립 도메인 이전(301 + GSC 주소 변경)을 실행하세요.",
            }
        )
    elif stage_info["domain_split_ready"]:
        items.append(
            {
                "tone": "win",
                "tag": "도메인 분리 적기",
                "headline": "독립 도메인 분리 기준을 돌파했습니다",
                "action": "단독 매각이 가능하도록 독립 도메인으로 분리하고 pSEO 확장을 시작하세요.",
            }
        )
    else:
        active = [p for p in portfolio if p["status"] == "active"]
        if scope == "all" and active:
            # The gate is per project (도메인 분리는 프로젝트 단위), so summing targets across projects is misleading.
            def _gap(p: dict[str, Any]) -> tuple[int, int]:
                t = p["stage_targets"]
                return (
                    max(0, t["domain_split_profit_krw"] - max(0, p["metrics"]["net_profit_krw"])),
                    max(0, t["domain_split_mau"] - p["metrics"]["users_30d"]),
                )

            closest = min(active, key=lambda p: min(_gap(p)[0] / max(1, p["stage_targets"]["domain_split_profit_krw"]),
                                                    _gap(p)[1] / max(1, p["stage_targets"]["domain_split_mau"])))
            rem_profit, rem_mau = _gap(closest)
            who = f"{_short_name(closest)}: "
        else:
            rem_profit = max(0, stage_targets["domain_split_profit_krw"] - max(0, scope_net))
            rem_mau = max(0, stage_targets["domain_split_mau"] - scope_users)
            who = ""
        items.append(
            {
                "tone": "info",
                "tag": "도메인 분리까지",
                "headline": f"{who}월 순이익 ₩{rem_profit:,} 또는 30일 방문자 {rem_mau:,}명 남았습니다",
                "action": "지금은 도메인 분리보다 검색 유입(SEO)과 고단가 제휴 전환에 집중할 구간입니다.",
            }
        )

    # 3. Money-maker concentration / MoM momentum
    if scope == "all" and scope_rev > 0:
        ranked = sorted(portfolio, key=lambda p: p["metrics"]["net_profit_krw"], reverse=True)
        leader = ranked[0]
        leader_rev = leader["metrics"]["revenue_krw"]
        share = round((leader_rev / scope_rev) * 100) if scope_rev > 0 else 0
        top_ch = top_channels[0] if top_channels else None
        ch_note = f" · 주력 채널 {top_ch['channel']} (클릭당 ₩{top_ch['epc_krw']:,})" if top_ch else ""
        items.append(
            {
                "tone": "win" if mom_net_delta >= 0 else "info",
                "tag": "핵심 수익원",
                "headline": f"이번 달 매출의 {share}%가 {leader['name'].split(' ')[0]}에서 발생{ch_note}",
                "action": "효율이 검증된 프로젝트의 상위 유입 페이지에 고단가 제휴(숙소·보험·eSIM)를 우선 배치하세요.",
            }
        )
    elif scope_rev > 0 and top_channels:
        top_ch = top_channels[0]
        items.append(
            {
                "tone": "win",
                "tag": "주력 채널",
                "headline": f"{top_ch['channel']}가 전체 수익의 {top_ch['share_pct']:.0f}% 차지 (EPC ₩{top_ch['epc_krw']:,})",
                "action": "클릭당 수익(EPC)이 가장 높은 오퍼를 페이지 상단 의사결정 맥락에 더 가깝게 올리세요.",
            }
        )

    # 4. Traffic vs CTR optimization or onboarding hint
    if scope_users == 0 and scope_rev == 0:
        items.append(
            {
                "tone": "action",
                "tag": "초기 연결",
                "headline": "아직 수집된 트래픽 · 수익 데이터가 없습니다",
                "action": "[연동 · 설정]에서 GA4/Travelpayouts 키를 연결하거나 [수익 · 비용 입력]에 첫 데이터를 넣어보세요.",
            }
        )
    elif scope_users >= 500 and scope_ctr < 3.0:
        items.append(
            {
                "tone": "action",
                "tag": "전환 개선 기회",
                "headline": f"방문자는 {scope_users:,}명인데 제휴 클릭률(CTR)이 {scope_ctr:.1f}%로 낮습니다",
                "action": "하단 배너보다 환율·전압·항공권 모듈 바로 아래 맥락형 CTA로 배치하면 CTR 5%+를 노릴 수 있습니다.",
            }
        )

    return items[:3]


def build_unit_economics(project_filter: str = "all", days: int = 30) -> dict[str, Any]:
    anchor = today_kst()
    start_date = (anchor - timedelta(days=days - 1)).isoformat()

    where_proj = "" if project_filter == "all" else "AND project_id = ?"
    params: list[Any] = [start_date] if project_filter == "all" else [start_date, project_filter]

    with get_conn() as conn:
        channel_rows = conn.execute(
            f"""
            SELECT channel,
                   COALESCE(SUM(amount_krw), 0) AS revenue_krw,
                   COALESCE(SUM(clicks), 0) AS clicks,
                   COALESCE(SUM(conversions), 0) AS conversions,
                   COUNT(*) AS entries
              FROM revenue_entries
             WHERE date >= ? {where_proj}
             GROUP BY channel
             ORDER BY revenue_krw DESC
            """,
            params,
        ).fetchall()

        total_rev = sum(int(r["revenue_krw"]) for r in channel_rows)
        channels = []
        for r in channel_rows:
            rev = int(r["revenue_krw"])
            clicks = int(r["clicks"])
            conv = int(r["conversions"])
            channels.append(
                {
                    "channel": r["channel"],
                    "revenue_krw": rev,
                    "share_pct": round((rev / total_rev) * 100.0, 1) if total_rev > 0 else 0.0,
                    "clicks": clicks,
                    "conversions": conv,
                    "epc_krw": int(round(rev / clicks)) if clicks > 0 else 0,
                    "cvr_pct": round((conv / clicks) * 100.0, 2) if clicks > 0 else 0.0,
                    "entries": int(r["entries"]),
                }
            )

        # Sub-ID revenue breakdown (e.g. city or slot tags)
        sub_rows = conn.execute(
            f"""
            SELECT project_id, sub_id, channel,
                   COALESCE(SUM(amount_krw), 0) AS revenue_krw,
                   COALESCE(SUM(clicks), 0) AS clicks,
                   COALESCE(SUM(conversions), 0) AS conversions
              FROM revenue_entries
             WHERE date >= ? AND sub_id != '' {where_proj}
             GROUP BY project_id, sub_id, channel
             ORDER BY revenue_krw DESC
             LIMIT 30
            """,
            params,
        ).fetchall()
        sub_breakdown = [
            {
                "project_id": r["project_id"],
                "sub_id": r["sub_id"],
                "channel": r["channel"],
                "revenue_krw": int(r["revenue_krw"]),
                "clicks": int(r["clicks"]),
                "conversions": int(r["conversions"]),
                "epc_krw": int(round(int(r["revenue_krw"]) / int(r["clicks"]))) if int(r["clicks"]) > 0 else 0,
            }
            for r in sub_rows
        ]

        # Page/city performance from GA4 / manual traffic
        page_rows = conn.execute(
            f"""
            SELECT project_id, path,
                   COALESCE(SUM(views), 0) AS views,
                   COALESCE(SUM(affiliate_clicks), 0) AS affiliate_clicks,
                   MAX(top_offer_id) AS top_offer_id
              FROM daily_page_metrics
             WHERE date >= ? {where_proj}
             GROUP BY project_id, path
             ORDER BY views DESC, affiliate_clicks DESC
             LIMIT 40
            """,
            params,
        ).fetchall()

        pages = []
        for r in page_rows:
            views = int(r["views"])
            clicks = int(r["affiliate_clicks"])
            pages.append(
                {
                    "project_id": r["project_id"],
                    "path": r["path"],
                    "views": views,
                    "affiliate_clicks": clicks,
                    "ctr_pct": round((clicks / views) * 100.0, 2) if views > 0 else 0.0,
                    "top_offer_id": r["top_offer_id"],
                }
            )

    return {
        "scope": project_filter,
        "days": days,
        "start_date": start_date,
        "total_revenue_krw": total_rev,
        "channels": channels,
        "sub_ids": sub_breakdown,
        "pages": pages,
    }


def build_monthly_pnl_rows(project_filter: str = "all", months: int = 12) -> list[dict[str, Any]]:
    """Monthly P&L ledger suitable for exit due-diligence CSV export."""
    overview = build_overview(project_filter=project_filter, months=months)
    rows: list[dict[str, Any]] = []
    for item in overview["monthly_series"]:
        rev = item["revenue_krw"]
        cost = item["cost_krw"]
        net = item["net_profit_krw"]
        margin = round((net / rev) * 100.0, 1) if rev > 0 else 0.0
        rows.append(
            {
                "month": item["month"],
                "project": project_filter,
                "users": item["users"],
                "revenue_krw": rev,
                "cost_krw": cost,
                "net_profit_krw": net,
                "margin_pct": margin,
            }
        )
    return rows
