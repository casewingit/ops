"""External data connectors for Wingcraft Ops (Health, Travelpayouts, GA4, GSC)."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import httpx
import jwt

from . import db

logger = logging.getLogger("ops.connectors")

GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
TRAVELPAYOUTS_STATS_URL = "https://api.travelpayouts.com/statistics/v1/execute_query"
GITHUB_API = "https://api.github.com"

# GA4 event names each service sends when a visitor clicks an affiliate link.
# trip: frontend/src/utils/analytics.ts → "affiliate_outbound_click"
# mealwiki: frontend/src/api.ts → "click_coupang_link"
AFFILIATE_CLICK_EVENTS = ("affiliate_outbound_click", "click_coupang_link")

# Scalar keys copied from each service's /api/health body (anything else is ignored).
HEALTH_DETAIL_KEYS = ("status", "ok", "service", "version", "db", "last_sync", "last_status")

DEPLOY_TITLE_RE = re.compile(r"^배포 성공:\s*([0-9a-f]{7,40})\s*(.*)$")


def _load_google_service_account() -> dict[str, Any] | None:
    raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Invalid GOOGLE_SERVICE_ACCOUNT_JSON")
            return None
    file_path = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()
    if file_path:
        path = Path(file_path)
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                logger.warning("Failed to read GOOGLE_SERVICE_ACCOUNT_FILE: %s", file_path)
                return None
    return None


def connector_statuses() -> list[dict[str, Any]]:
    projects = db.list_projects(include_archived=False)
    has_tp = bool(os.getenv("TRAVELPAYOUTS_API_TOKEN", "").strip())
    has_google_sa = _load_google_service_account() is not None
    ga4_configured = [p["id"] for p in projects if p["ga4_property_id"]]
    gsc_configured = [p["id"] for p in projects if p["gsc_site_url"]]
    health_configured = [p["id"] for p in projects if p["health_url"]]
    deploy_projects = [p["id"] for p in projects if p.get("repo") and p.get("deploy_mode") == "home-deployer"]

    return [
        {
            "id": "health",
            "name": "서비스 헬스체크",
            "configured": bool(health_configured),
            "mode": "auto_api",
            "description": "등록된 모든 프로젝트의 /api/health 응답 상태와 지연시간을 점검합니다.",
            "projects": health_configured,
        },
        {
            "id": "travelpayouts",
            "name": "Travelpayouts 제휴 수익",
            "configured": has_tp,
            "mode": "auto_api",
            "description": "TRAVELPAYOUTS_API_TOKEN으로 예약·클릭·예상/확정 커미션을 자동 수집합니다.",
            "projects": [p["id"] for p in projects if p["travelpayouts_marker"]] or ["trip"],
        },
        {
            "id": "ga4",
            "name": "Google Analytics 4 (GA4)",
            "configured": has_google_sa and bool(ga4_configured),
            "mode": "auto_api",
            "description": "서비스 계정 JSON + 프로젝트별 GA4 속성 ID로 30일 순방문자·PV·제휴 클릭(affiliate_outbound_click, click_coupang_link)·페이지별 성과를 수집합니다.",
            "projects": ga4_configured,
            "missing_hint": None
            if (has_google_sa and ga4_configured)
            else ("GOOGLE_SERVICE_ACCOUNT_FILE(또는 JSON) 미설정" if not has_google_sa else "프로젝트별 GA4 속성 ID 미입력"),
        },
        {
            "id": "gsc",
            "name": "Google Search Console (GSC)",
            "configured": has_google_sa and bool(gsc_configured),
            "mode": "auto_api",
            "description": "sc-domain:wingcraft.co 속성에서 도메인별로 검색 노출·클릭·CTR을 분리 수집합니다.",
            "projects": gsc_configured,
            "missing_hint": None
            if (has_google_sa and gsc_configured)
            else ("GOOGLE_SERVICE_ACCOUNT_FILE(또는 JSON) 미설정" if not has_google_sa else "프로젝트별 GSC 속성 URL 미입력"),
        },
        {
            "id": "deploys",
            "name": "배포 이력 (home-deployer)",
            "configured": bool(deploy_projects),
            "mode": "auto_api",
            "description": "home-deployer가 각 저장소에 남기는 deploy:success / deploy:failed 이슈로 최근 배포 커밋과 열린 실패 건수를 확인합니다.",
            "projects": deploy_projects,
        },
        {
            "id": "coupang_csv",
            "name": "쿠팡 파트너스 (CSV 업로드)",
            "configured": True,
            "mode": "csv_import",
            "description": "정산 CSV 업로드 또는 수동 입력으로 안전하게 반영합니다(계정 보호를 위해 스크래핑 미사용).",
            "projects": [p["id"] for p in projects],
        },
    ]


def _default_fx_to_krw(currency: str) -> float:
    cur = currency.strip().upper()
    if cur == "KRW":
        return 1.0
    defaults = {
        "USD": float(os.getenv("OPS_FX_USD_KRW", "1400")),
        "EUR": float(os.getenv("OPS_FX_EUR_KRW", "1500")),
        "JPY": float(os.getenv("OPS_FX_JPY_KRW", "9.3")),
        "GBP": float(os.getenv("OPS_FX_GBP_KRW", "1780")),
    }
    return defaults.get(cur, defaults["USD"])


def _health_detail(resp: httpx.Response) -> dict[str, Any]:
    """Keep a few known scalar fields from a service's health JSON (e.g. trip's last data sync)."""
    try:
        body = resp.json()
    except (ValueError, json.JSONDecodeError):
        return {}
    if not isinstance(body, dict):
        return {}
    detail: dict[str, Any] = {}
    for key in HEALTH_DETAIL_KEYS:
        val = body.get(key)
        if isinstance(val, (str, int, float, bool)) and not (isinstance(val, str) and len(val) > 80):
            detail[key] = val
    return detail


async def sync_health(client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    started = db.now_iso()
    projects = db.list_projects(include_archived=False)
    checked = 0
    healthy = 0
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=8.0, follow_redirects=True)
    try:
        assert client is not None
        for proj in projects:
            url = (proj.get("health_url") or "").strip()
            if not url:
                continue
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"}:
                continue
            checked += 1
            t0 = time.monotonic()
            try:
                resp = await client.get(url)
                ms = int(round((time.monotonic() - t0) * 1000))
                ok = 200 <= resp.status_code < 400
                if ok:
                    healthy += 1
                db.update_project_health(
                    proj["id"],
                    ok=ok,
                    status_code=resp.status_code,
                    latency_ms=ms,
                    detail=_health_detail(resp),
                )
            except Exception as exc:
                ms = int(round((time.monotonic() - t0) * 1000))
                logger.info("Health check failed for %s: %s", proj["id"], exc)
                db.update_project_health(proj["id"], ok=False, status_code=None, latency_ms=ms)
    finally:
        if own_client and client is not None:
            await client.aclose()

    msg = f"{checked}개 점검 중 {healthy}개 정상"
    return db.record_sync_run(
        connector="health",
        project_id="all",
        status="ok",
        records_synced=checked,
        message=msg,
        started_at=started,
    )


async def sync_travelpayouts(days: int = 30, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    started = db.now_iso()
    token = os.getenv("TRAVELPAYOUTS_API_TOKEN", "").strip()
    if not token:
        return db.record_sync_run(
            connector="travelpayouts",
            project_id="trip",
            status="skipped",
            records_synced=0,
            message="TRAVELPAYOUTS_API_TOKEN 미설정",
            started_at=started,
        )

    projects = db.list_projects(include_archived=False)
    marker_map = {
        p["travelpayouts_marker"]: p["id"]
        for p in projects
        if p.get("travelpayouts_marker")
    }
    default_project = "trip" if any(p["id"] == "trip" for p in projects) else (projects[0]["id"] if projects else "trip")

    end_date = db.today_kst()
    start_date = end_date - timedelta(days=days - 1)
    action_payload = {
        "fields": [
            "action_id",
            "campaign_id",
            "campaign_name_en",
            "state",
            "paid_profit_usd",
            "processing_profit_usd",
            "price_usd",
            "date",
            "sub_id",
            "type",
        ],
        "filters": [
            {"field": "type", "op": "eq", "value": "action"},
            {"field": "date", "op": "ge", "value": start_date.isoformat()},
            {"field": "date", "op": "le", "value": end_date.isoformat()},
        ],
        "sort": [{"field": "date", "order": "desc"}],
        "limit": 200,
    }
    redirect_payload = {
        "fields": ["date", "type"],
        "filters": [
            {"field": "type", "op": "eq", "value": "redirect"},
            {"field": "date", "op": "ge", "value": start_date.isoformat()},
            {"field": "date", "op": "le", "value": end_date.isoformat()},
        ],
        "sort": [{"field": "date", "order": "desc"}],
        "limit": 1000,
    }

    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=20.0)
    try:
        assert client is not None
        headers = {"X-Access-Token": token, "Content-Type": "application/json"}
        resp = await client.post(TRAVELPAYOUTS_STATS_URL, headers=headers, json=action_payload)
        resp.raise_for_status()
        body = resp.json()
        rows = body.get("results") or body.get("data") or []
        fx_usd = _default_fx_to_krw("USD")
        synced = 0
        for row in rows:
            action_id = str(row.get("action_id") or "").strip()
            created = str(row.get("date") or row.get("created_at") or "")[:10]
            if not action_id or len(created) != 10:
                continue
            raw_state = str(row.get("state") or "").lower()
            if raw_state in {"cancelled", "canceled", "rejected"}:
                continue
            paid_usd = float(row.get("paid_profit_usd") or 0.0)
            proc_usd = float(row.get("processing_profit_usd") or 0.0)
            profit_usd = paid_usd if paid_usd > 0 else (proc_usd if proc_usd > 0 else float(row.get("profit_usd") or 0.0))
            if profit_usd < 0:
                continue
            if raw_state == "paid" or paid_usd > 0:
                status = "paid"
            elif raw_state in {"approved", "confirmed"}:
                status = "confirmed"
            else:
                status = "estimated"
            marker = str(row.get("referral_marker") or row.get("marker") or "").strip()
            project_id = marker_map.get(marker, default_project)
            sub_id = str(row.get("sub_id") or "").strip()
            campaign = str(row.get("campaign_name_en") or row.get("campaign_id") or "").strip()
            db.insert_revenue(
                {
                    "date": created,
                    "project_id": project_id,
                    "channel": "travelpayouts",
                    "sub_id": sub_id,
                    "currency": "USD",
                    "amount_original": profit_usd,
                    "fx_rate_krw": fx_usd,
                    "clicks": 0,
                    "conversions": 1,
                    "status": status,
                    "entry_mode": "auto_api",
                    "external_ref": f"tp:{action_id}",
                    "memo": f"Travelpayouts {campaign or 'n/a'} ({raw_state or 'processing'})",
                }
            )
            synced += 1

        # Also count Travelpayouts affiliate redirect clicks per day (non-fatal if unavailable)
        redirect_total = 0
        try:
            r_resp = await client.post(TRAVELPAYOUTS_STATS_URL, headers=headers, json=redirect_payload)
            if r_resp.status_code == 200:
                r_rows = r_resp.json().get("results") or []
                by_day: dict[str, int] = {}
                for r_row in r_rows:
                    d_str = str(r_row.get("date") or "")[:10]
                    if len(d_str) == 10:
                        by_day[d_str] = by_day.get(d_str, 0) + 1
                for d_str, cnt in by_day.items():
                    db.upsert_daily_traffic(
                        {
                            "date": d_str,
                            "project_id": default_project,
                            "source": "travelpayouts",
                            "affiliate_clicks": cnt,
                        }
                    )
                    redirect_total += cnt
        except Exception as exc:
            logger.info("Travelpayouts redirect count skipped: %s", exc)

        return db.record_sync_run(
            connector="travelpayouts",
            project_id=default_project,
            status="ok",
            records_synced=synced + redirect_total,
            message=f"최근 {days}일: 예약 {synced}건 · 제휴 클릭 {redirect_total}회",
            started_at=started,
        )
    except Exception as exc:
        logger.warning("Travelpayouts sync failed: %s", exc)
        return db.record_sync_run(
            connector="travelpayouts",
            project_id="all",
            status="error",
            records_synced=0,
            message=f"Travelpayouts API 오류: {exc}",
            started_at=started,
        )
    finally:
        if own_client and client is not None:
            await client.aclose()


async def _google_access_token(scope: str, client: httpx.AsyncClient) -> str:
    sa = _load_google_service_account()
    if not sa:
        raise RuntimeError("Google 서비스 계정 JSON이 설정되지 않았습니다.")
    now = int(time.time())
    assertion = jwt.encode(
        {
            "iss": sa["client_email"],
            "scope": scope,
            "aud": sa.get("token_uri", GOOGLE_TOKEN_URI),
            "iat": now,
            "exp": now + 3600,
        },
        sa["private_key"],
        algorithm="RS256",
    )
    resp = await client.post(
        sa.get("token_uri", GOOGLE_TOKEN_URI),
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


async def sync_ga4(days: int = 30, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    started = db.now_iso()
    sa = _load_google_service_account()
    projects = [p for p in db.list_projects(include_archived=False) if p.get("ga4_property_id")]
    if not sa or not projects:
        reason = "Google 서비스 계정 미설정" if not sa else "GA4 속성 ID가 등록된 프로젝트 없음"
        return db.record_sync_run(
            connector="ga4",
            project_id="all",
            status="skipped",
            records_synced=0,
            message=reason,
            started_at=started,
        )

    end_date = db.today_kst()
    start_date = end_date - timedelta(days=days - 1)
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=20.0)
    try:
        assert client is not None
        token = await _google_access_token("https://www.googleapis.com/auth/analytics.readonly", client)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        total_rows = 0

        for proj in projects:
            prop_id = proj["ga4_property_id"].strip().removeprefix("properties/")
            url = f"https://analyticsdata.googleapis.com/v1beta/properties/{prop_id}:runReport"

            # 1) Daily traffic summary
            resp = await client.post(
                url,
                headers=headers,
                json={
                    "dateRanges": [{"startDate": start_date.isoformat(), "endDate": end_date.isoformat()}],
                    "dimensions": [{"name": "date"}],
                    "metrics": [
                        {"name": "activeUsers"},
                        {"name": "sessions"},
                        {"name": "screenPageViews"},
                    ],
                },
            )
            resp.raise_for_status()
            daily_clicks_map: dict[str, int] = {}

            # 2) Daily affiliate click event counts (trip and mealwiki use different event names)
            ev_resp = await client.post(
                url,
                headers=headers,
                json={
                    "dateRanges": [{"startDate": start_date.isoformat(), "endDate": end_date.isoformat()}],
                    "dimensions": [{"name": "date"}, {"name": "eventName"}],
                    "metrics": [{"name": "eventCount"}],
                    "limit": 10000,
                },
            )
            if ev_resp.status_code == 200:
                for row in ev_resp.json().get("rows") or []:
                    raw_d = row["dimensionValues"][0]["value"]
                    event_name = row["dimensionValues"][1]["value"]
                    if len(raw_d) == 8 and event_name in AFFILIATE_CLICK_EVENTS:
                        d_iso = f"{raw_d[:4]}-{raw_d[4:6]}-{raw_d[6:8]}"
                        daily_clicks_map[d_iso] = daily_clicks_map.get(d_iso, 0) + int(
                            float(row["metricValues"][0]["value"])
                        )

            for row in resp.json().get("rows") or []:
                raw_d = row["dimensionValues"][0]["value"]
                if len(raw_d) != 8:
                    continue
                d_iso = f"{raw_d[:4]}-{raw_d[4:6]}-{raw_d[6:8]}"
                vals = row["metricValues"]
                db.upsert_daily_traffic(
                    {
                        "date": d_iso,
                        "project_id": proj["id"],
                        "source": "ga4",
                        "users": int(float(vals[0]["value"])),
                        "sessions": int(float(vals[1]["value"])),
                        "pageviews": int(float(vals[2]["value"])),
                        "affiliate_clicks": daily_clicks_map.get(d_iso, 0),
                    }
                )
                total_rows += 1

            # 3) Distinct visitors: whole 30-day window, and each of the last 6 calendar months.
            #    (activeUsers is a distinct count; summing the daily rows above counts repeat visitors again.)
            await _sync_ga4_period_users(client, url, headers, proj["id"], start_date, end_date)

            # 4) Top pages (city/menu breakdown)
            page_resp = await client.post(
                url,
                headers=headers,
                json={
                    "dateRanges": [{"startDate": start_date.isoformat(), "endDate": end_date.isoformat()}],
                    "dimensions": [{"name": "pagePath"}],
                    "metrics": [{"name": "screenPageViews"}],
                    "limit": 40,
                },
            )
            if page_resp.status_code == 200:
                for row in page_resp.json().get("rows") or []:
                    path = row["dimensionValues"][0]["value"]
                    views = int(float(row["metricValues"][0]["value"]))
                    db.upsert_page_metric(
                        date_str=end_date.isoformat(),
                        project_id=proj["id"],
                        path=path,
                        views=views,
                        affiliate_clicks=0,
                    )

        return db.record_sync_run(
            connector="ga4",
            project_id="all",
            status="ok",
            records_synced=total_rows,
            message=f"{len(projects)}개 프로젝트 · 일별 {total_rows}건 수집",
            started_at=started,
        )
    except Exception as exc:
        logger.warning("GA4 sync failed: %s", exc)
        return db.record_sync_run(
            connector="ga4",
            project_id="all",
            status="error",
            records_synced=0,
            message=f"GA4 API 오류: {exc}",
            started_at=started,
        )
    finally:
        if own_client and client is not None:
            await client.aclose()


def _month_start(anchor: date, months_back: int) -> date:
    year, month = anchor.year, anchor.month - months_back
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, 1)


async def _sync_ga4_period_users(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    project_id: str,
    start_date: date,
    end_date: date,
) -> None:
    total_resp = await client.post(
        url,
        headers=headers,
        json={
            "dateRanges": [{"startDate": start_date.isoformat(), "endDate": end_date.isoformat()}],
            "metrics": [{"name": "activeUsers"}],
        },
    )
    if total_resp.status_code == 200:
        rows = total_resp.json().get("rows") or []
        value = int(float(rows[0]["metricValues"][0]["value"])) if rows else 0
        db.upsert_period_users(
            project_id=project_id,
            period="30d",
            active_users=value,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )

    month_start = _month_start(end_date, 5)
    month_resp = await client.post(
        url,
        headers=headers,
        json={
            "dateRanges": [{"startDate": month_start.isoformat(), "endDate": end_date.isoformat()}],
            "dimensions": [{"name": "yearMonth"}],
            "metrics": [{"name": "activeUsers"}],
        },
    )
    if month_resp.status_code == 200:
        for row in month_resp.json().get("rows") or []:
            ym = row["dimensionValues"][0]["value"]
            if len(ym) != 6:
                continue
            db.upsert_period_users(
                project_id=project_id,
                period=f"{ym[:4]}-{ym[4:]}",
                active_users=int(float(row["metricValues"][0]["value"])),
                start_date=month_start.isoformat(),
                end_date=end_date.isoformat(),
            )


async def sync_deploys(client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Latest home-deployer result per project, read from the deploy issues it files on GitHub."""
    started = db.now_iso()
    projects = [
        p for p in db.list_projects(include_archived=False) if p.get("repo") and p.get("deploy_mode") == "home-deployer"
    ]
    if not projects:
        return db.record_sync_run(
            connector="deploys",
            project_id="all",
            status="skipped",
            records_synced=0,
            message="home-deployer 저장소가 등록된 프로젝트 없음",
            started_at=started,
        )

    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.getenv("OPS_GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=15.0)
    ok_count = 0
    errors: list[str] = []
    try:
        assert client is not None
        for proj in projects:
            repo = proj["repo"].strip()
            base = f"{GITHUB_API}/repos/{repo}/issues"
            try:
                success = await client.get(
                    base,
                    headers=headers,
                    params={
                        "labels": "deploy:success",
                        "state": "all",
                        "sort": "created",
                        "direction": "desc",
                        "per_page": 1,
                    },
                )
                success.raise_for_status()
                failed = await client.get(
                    base,
                    headers=headers,
                    params={"labels": "deploy:failed", "state": "open", "per_page": 100},
                )
                failed.raise_for_status()
            except Exception as exc:
                errors.append(f"{proj['id']}: {exc.__class__.__name__}")
                db.update_project_deploy(proj["id"], error=f"GitHub 조회 실패 ({exc.__class__.__name__})")
                continue

            latest = (success.json() or [None])[0]
            sha = title = url = ""
            deployed_at = None
            if latest:
                raw_title = str(latest.get("title") or "")
                match = DEPLOY_TITLE_RE.match(raw_title)
                sha = match.group(1)[:7] if match else ""
                title = match.group(2).strip() if match else raw_title
                url = str(latest.get("html_url") or "")
                deployed_at = latest.get("created_at")
            db.update_project_deploy(
                proj["id"],
                sha=sha,
                title=title,
                deployed_at=deployed_at,
                url=url,
                failed_open=len(failed.json() or []),
            )
            ok_count += 1
    finally:
        if own_client and client is not None:
            await client.aclose()

    msg = f"{len(projects)}개 저장소 중 {ok_count}개 확인"
    if errors:
        msg += " · 실패: " + ", ".join(errors)
    return db.record_sync_run(
        connector="deploys",
        project_id="all",
        status="ok" if not errors else ("error" if ok_count == 0 else "ok"),
        records_synced=ok_count,
        message=msg,
        started_at=started,
    )


async def sync_gsc(days: int = 30, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    started = db.now_iso()
    sa = _load_google_service_account()
    projects = [p for p in db.list_projects(include_archived=False) if p.get("gsc_site_url")]
    if not sa or not projects:
        reason = "Google 서비스 계정 미설정" if not sa else "GSC 속성 URL이 등록된 프로젝트 없음"
        return db.record_sync_run(
            connector="gsc",
            project_id="all",
            status="skipped",
            records_synced=0,
            message=reason,
            started_at=started,
        )

    end_date = db.today_kst()
    start_date = end_date - timedelta(days=days - 1)
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=20.0)
    try:
        assert client is not None
        token = await _google_access_token("https://www.googleapis.com/auth/webmasters.readonly", client)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        total_rows = 0

        for proj in projects:
            site_url = quote(proj["gsc_site_url"].strip(), safe="")
            url = f"https://www.googleapis.com/webmasters/v3/sites/{site_url}/searchAnalytics/query"
            body: dict[str, Any] = {
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
                "dimensions": ["date"],
                "rowLimit": 90,
            }
            # Split subdomain cleanly when sharing sc-domain:wingcraft.co
            if proj["gsc_site_url"].startswith("sc-domain:") and proj.get("domain"):
                body["dimensionFilterGroups"] = [
                    {
                        "filters": [
                            {
                                "dimension": "page",
                                "operator": "contains",
                                "expression": f"https://{proj['domain']}",
                            }
                        ]
                    }
                ]
            resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            for row in resp.json().get("rows") or []:
                d_iso = row["keys"][0]
                db.upsert_daily_traffic(
                    {
                        "date": d_iso,
                        "project_id": proj["id"],
                        "source": "gsc",
                        "impressions": int(round(row.get("impressions", 0))),
                        "search_clicks": int(round(row.get("clicks", 0))),
                        "avg_position": round(float(row.get("position", 0.0)), 2),
                    }
                )
                total_rows += 1

        return db.record_sync_run(
            connector="gsc",
            project_id="all",
            status="ok",
            records_synced=total_rows,
            message=f"{len(projects)}개 프로젝트 · 일별 {total_rows}건 수집",
            started_at=started,
        )
    except Exception as exc:
        logger.warning("GSC sync failed: %s", exc)
        return db.record_sync_run(
            connector="gsc",
            project_id="all",
            status="error",
            records_synced=0,
            message=f"GSC API 오류: {exc}",
            started_at=started,
        )
    finally:
        if own_client and client is not None:
            await client.aclose()


async def run_sync(
    selected: list[str] | None = None,
    *,
    days: int = 30,
) -> list[dict[str, Any]]:
    targets = selected or ["health", "deploys", "travelpayouts", "ga4", "gsc"]
    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for name in targets:
            if name == "health":
                results.append(await sync_health(client=client))
            elif name == "travelpayouts":
                results.append(await sync_travelpayouts(days=days, client=client))
            elif name == "ga4":
                results.append(await sync_ga4(days=days, client=client))
            elif name == "gsc":
                results.append(await sync_gsc(days=days, client=client))
            elif name == "deploys":
                results.append(await sync_deploys(client=client))
    return results
