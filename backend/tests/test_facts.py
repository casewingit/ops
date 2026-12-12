"""Tests for fact corrections: distinct visitors, affiliate events, deploy status, seed migrations."""

from __future__ import annotations

import asyncio
import json

import httpx

from app import connectors, db


def test_stale_seed_taglines_are_corrected_but_user_edits_kept(client):
    with db.get_conn() as conn:
        conn.execute("UPDATE projects SET tagline = ? WHERE id = 'mealwiki'", ("밀프랩 예산 계산 · 쿠팡 단가 환산 · 밀키트 비교",))
        conn.execute("UPDATE projects SET tagline = ? WHERE id = 'localseat'", ("직접 고친 설명",))
        conn.execute("UPDATE projects SET repo = '', deploy_mode = '' WHERE id = 'trip'")
    db.init_db()
    meal = db.get_project("mealwiki")
    assert "같은 제조사 대체품" in meal["tagline"]
    assert db.get_project("localseat")["tagline"] == "직접 고친 설명"
    trip = db.get_project("trip")
    assert trip["repo"] == "wingcraft-co/tripwiki"
    assert trip["deploy_mode"] == "home-deployer"


def test_distinct_ga4_users_preferred_over_daily_sum(client):
    today = db.today_kst()
    # Same visitor on 3 days → daily rows sum to 3, but GA4 distinct count for the window is 1.
    for i in range(3):
        db.upsert_daily_traffic(
            {"date": (today.fromordinal(today.toordinal() - i)).isoformat(), "project_id": "trip", "source": "ga4", "users": 1}
        )
    trip = next(p for p in client.get("/api/overview").json()["portfolio"] if p["id"] == "trip")
    assert trip["metrics"]["users_30d"] == 3
    assert trip["metrics"]["users_30d_distinct"] is False

    db.upsert_period_users(project_id="trip", period="30d", active_users=1, start_date="", end_date="")
    db.upsert_period_users(project_id="trip", period=today.strftime("%Y-%m"), active_users=1, start_date="", end_date="")
    body = client.get("/api/overview").json()
    trip = next(p for p in body["portfolio"] if p["id"] == "trip")
    assert trip["metrics"]["users_30d"] == 1
    assert trip["metrics"]["users_30d_distinct"] is True
    current = body["monthly_series"][-1]
    assert current["users"] == 1 and current["users_distinct"] is True


def test_domain_split_insight_uses_per_project_gate_not_summed_targets(client):
    body = client.get("/api/overview").json()
    gate = next(i for i in body["insights"] if i["tag"] == "도메인 분리까지")
    # Default gate is 50만 / 1만명 per project; two active projects must not show 100만 / 2만명.
    assert "₩500,000" in gate["headline"]
    assert "10,000명" in gate["headline"]


def test_clicks_without_revenue_are_not_called_validated_conversions(client):
    today = db.today_kst().isoformat()
    db.upsert_daily_traffic({"date": today, "project_id": "trip", "source": "ga4", "users": 10})
    db.upsert_daily_traffic({"date": today, "project_id": "trip", "source": "travelpayouts", "affiliate_clicks": 5})
    trip = next(p for p in client.get("/api/overview").json()["portfolio"] if p["id"] == "trip")
    assert trip["quadrant"] != "gem"
    assert "전환 검증됨" not in trip["strategy_action"]
    assert "제휴 클릭 5회" in trip["track"]["direction_hint"]


def _ga4_handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == "oauth2.googleapis.com":
        return httpx.Response(200, json={"access_token": "t"})
    body = json.loads(request.read().decode("utf-8"))
    dims = [d["name"] for d in body.get("dimensions", [])]
    if dims == ["date"]:
        return httpx.Response(
            200,
            json={"rows": [{"dimensionValues": [{"value": "20261207"}], "metricValues": [{"value": "4"}, {"value": "5"}, {"value": "9"}]}]},
        )
    if dims == ["date", "eventName"]:
        return httpx.Response(
            200,
            json={
                "rows": [
                    {"dimensionValues": [{"value": "20261207"}, {"value": "click_coupang_link"}], "metricValues": [{"value": "2"}]},
                    {"dimensionValues": [{"value": "20261207"}, {"value": "affiliate_outbound_click"}], "metricValues": [{"value": "1"}]},
                    {"dimensionValues": [{"value": "20261207"}, {"value": "page_view"}], "metricValues": [{"value": "9"}]},
                ]
            },
        )
    if dims == []:
        return httpx.Response(200, json={"rows": [{"metricValues": [{"value": "3"}]}]})
    if dims == ["yearMonth"]:
        return httpx.Response(200, json={"rows": [{"dimensionValues": [{"value": "202612"}], "metricValues": [{"value": "3"}]}]})
    return httpx.Response(200, json={"rows": []})


def test_ga4_counts_both_affiliate_event_names_and_stores_distinct_users(client, monkeypatch):
    monkeypatch.setattr(connectors, "_load_google_service_account", lambda: {"client_email": "x"})

    async def fake_token(scope, client):
        return "t"

    monkeypatch.setattr(connectors, "_google_access_token", fake_token)
    db.update_project("mealwiki", {"ga4_property_id": "123"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_ga4_handler)) as c:
            return await connectors.sync_ga4(days=30, client=c)

    run_result = asyncio.run(run())
    assert run_result["status"] == "ok"
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT affiliate_clicks FROM daily_traffic WHERE project_id='mealwiki' AND date='2026-12-07' AND source='ga4'"
        ).fetchone()
        assert row["affiliate_clicks"] == 3
        users = {
            r["period"]: r["active_users"]
            for r in conn.execute("SELECT period, active_users FROM ga4_period_users WHERE project_id='mealwiki'")
        }
    assert users == {"30d": 3, "2026-12": 3}


def test_sync_deploys_reads_home_deployer_issues(client):
    calls: list[str] = []
    db.update_project("localseat", {"deploy_mode": "manual"})

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        assert request.url.host == "api.github.com"
        labels = request.url.params.get("labels")
        if "localseat" in request.url.path:
            return httpx.Response(404, json={"message": "Not Found"})
        if labels == "deploy:success":
            return httpx.Response(
                200,
                json=[
                    {
                        "title": "배포 성공: 85469ef chore: update GitHub org",
                        "html_url": "https://github.com/wingcraft-co/tripwiki/issues/38",
                        "created_at": "2026-12-07T14:46:27Z",
                    }
                ],
            )
        if labels == "deploy:failed":
            return httpx.Response(200, json=[{"title": "배포 실패: abc"}] if "mealwiki" in request.url.path else [])
        return httpx.Response(400)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await connectors.sync_deploys(client=c)

    result = asyncio.run(run())
    assert result["status"] == "ok"
    assert result["records_synced"] == 2  # localseat set to manual here → not queried
    assert not any("localseat" in u for u in calls)
    trip = db.get_project("trip")
    assert trip["deploy"]["sha"] == "85469ef"
    assert trip["deploy"]["title"] == "chore: update GitHub org"
    assert trip["deploy"]["failed_open"] == 0
    assert db.get_project("mealwiki")["deploy"]["failed_open"] == 1
    assert db.get_project("localseat")["deploy"]["sha"] == ""


def test_health_detail_keeps_only_known_scalars(client):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "tripwiki.wingcraft.co":
            return httpx.Response(
                200,
                json={"ok": True, "last_sync": "2026-12-07T21:30:28+00:00", "last_status": "success", "secret": "x", "nested": {"a": 1}},
            )
        if request.url.host == "localseat.wingcraft.co":
            return httpx.Response(200, json={"ok": True, "service": "localseat", "version": "8bfb9d9" * 5 + "abcde"})
        return httpx.Response(200, text="not json")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await connectors.sync_health(client=c)

    asyncio.run(run())
    assert db.get_project("trip")["health"]["detail"] == {
        "ok": True,
        "last_sync": "2026-12-07T21:30:28+00:00",
        "last_status": "success",
    }
    assert db.get_project("localseat")["health"]["detail"]["service"] == "localseat"
    assert db.get_project("mealwiki")["health"]["detail"] == {}


def _old_db_with_urban_prep() -> None:
    """Simulate a DB created before data version 1 (urban-prep seeded, no localseat)."""
    with db.get_conn() as conn:
        conn.execute("DELETE FROM projects WHERE id = 'localseat'")
        conn.execute(
            "INSERT INTO projects (id, name, status, stage_targets_json, created_at, updated_at) "
            "VALUES ('urban-prep', '어반프렙 (Urban Prep OS)', 'paused', '{}', '2026-12-01', '2026-12-01')"
        )
        conn.execute("PRAGMA user_version = 0")


def test_urban_prep_excluded_and_localseat_added_once(client):
    _old_db_with_urban_prep()
    db.init_db()
    assert db.get_project("urban-prep")["status"] == "archived"
    seat = db.get_project("localseat")
    assert seat["domain"] == "localseat.wingcraft.co"
    assert seat["repo"] == "wingcraft-co/localseat"
    assert seat["deploy_mode"] == "home-deployer"

    ids = [p["id"] for p in client.get("/api/overview").json()["portfolio"]]
    assert ids == ["trip", "mealwiki", "localseat"]
    # Still listed for settings so it can be restored, but no connector touches it.
    assert "urban-prep" in [p["id"] for p in client.get("/api/bootstrap").json()["projects"]]
    assert all("urban-prep" not in c["projects"] for c in client.get("/api/bootstrap").json()["connectors"])

    # Runs once: restoring it by hand survives a restart.
    db.update_project("urban-prep", {"status": "paused"})
    db.init_db()
    assert db.get_project("urban-prep")["status"] == "paused"
