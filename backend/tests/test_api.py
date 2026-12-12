"""API tests for portfolio overview, Stage-Gate targets, ledger, unit economics & P&L export."""

from __future__ import annotations

from app import db
from conftest import CSRF_HEADERS


def test_bootstrap_seeds_all_projects(client):
    resp = client.get("/api/bootstrap")
    assert resp.status_code == 200
    body = resp.json()
    ids = [p["id"] for p in body["projects"]]
    assert ids == ["trip", "mealwiki", "localseat"]
    assert body["auth"]["cloudflare_access_enforced"] is False


def test_portfolio_overview_and_stage_gate(client):
    today = db.today_kst().isoformat()

    # Add revenue and cost across trip + mealwiki + shared studio cost
    r1 = client.post(
        "/api/revenue",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "trip",
            "channel": "travelpayouts",
            "sub_id": "jp-tokyo",
            "currency": "USD",
            "amount_original": 400,
            "fx_rate_krw": 1400,
            "clicks": 280,
            "conversions": 9,
            "status": "confirmed",
            "memo": "Klook + Hotel",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["amount_krw"] == 560000

    r2 = client.post(
        "/api/revenue",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "mealwiki",
            "channel": "coupang",
            "currency": "KRW",
            "amount_original": 120000,
            "fx_rate_krw": 1,
            "clicks": 400,
            "conversions": 22,
            "status": "confirmed",
        },
    )
    assert r2.status_code == 201

    c1 = client.post(
        "/api/costs",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "trip",
            "category": "api",
            "vendor": "Open-Meteo",
            "amount_krw": 40000,
            "is_recurring": True,
        },
    )
    assert c1.status_code == 201

    c2 = client.post(
        "/api/costs",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "shared",
            "category": "domain",
            "vendor": "wingcraft.co",
            "amount_krw": 20000,
            "is_recurring": True,
        },
    )
    assert c2.status_code == 201

    t1 = client.post(
        "/api/traffic",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "trip",
            "source": "ga4",
            "users": 12000,
            "sessions": 15000,
            "pageviews": 28000,
            "affiliate_clicks": 900,
        },
    )
    assert t1.status_code == 201

    # Check all-projects overview
    all_ov = client.get("/api/overview?project=all&months=6").json()
    assert all_ov["summary"]["revenue_krw"] == 680000
    assert all_ov["summary"]["cost_krw"] == 60000
    assert all_ov["summary"]["net_profit_krw"] == 620000
    assert all_ov["shared_cost_month_krw"] == 20000
    assert len(all_ov["portfolio"]) == 3
    assert all_ov["chairman_brief"]
    trip_card = next(p for p in all_ov["portfolio"] if p["id"] == "trip")
    assert trip_card["quadrant"] == "star"
    assert trip_card["valuation_30x_krw"] == 520000 * 30

    # Check trip-only overview -> net profit 520,000 KRW & 12,000 MAU triggers domain_split Gate!
    trip_ov = client.get("/api/overview?project=trip&months=6").json()
    assert trip_ov["summary"]["net_profit_krw"] == 520000
    assert trip_ov["stage"]["domain_split_ready"] is True
    assert trip_ov["stage"]["current_stage"] == "domain_split"
    assert trip_ov["exit_valuation"]["base_30x_krw"] == 520000 * 30
    assert any(item["tag"] == "도메인 분리 적기" for item in trip_ov["insights"])
    assert trip_ov["top_channels"][0]["channel"] == "travelpayouts"

    # Unit economics check
    ue = client.get("/api/unit-economics?project=trip&days=30").json()
    assert ue["total_revenue_krw"] == 560000
    assert ue["channels"][0]["channel"] == "travelpayouts"
    assert ue["channels"][0]["epc_krw"] == 2000
    assert ue["sub_ids"][0]["sub_id"] == "jp-tokyo"

    # P&L CSV export check
    export = client.get("/api/export/pnl.csv?project=trip&months=6")
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    text = export.content.decode("utf-8-sig")
    assert "month,project,users,revenue_krw,cost_krw,net_profit_krw,margin_pct" in text
    assert "560000,40000,520000" in text


def test_create_and_update_project(client):
    created = client.post(
        "/api/projects",
        headers=CSRF_HEADERS,
        json={
            "id": "staywiki",
            "name": "스테이위키",
            "tagline": "숙소 가격 비교",
            "domain": "stay.wingcraft.co",
            "status": "active",
        },
    )
    assert created.status_code == 201
    assert created.json()["id"] == "staywiki"

    dup = client.post(
        "/api/projects",
        headers=CSRF_HEADERS,
        json={"id": "staywiki", "name": "중복"},
    )
    assert dup.status_code == 409

    patched = client.patch(
        "/api/projects/staywiki",
        headers=CSRF_HEADERS,
        json={
            "status": "paused",
            "stage_targets": {
                "short_mau": 3000,
                "short_profit_krw": 200000,
                "domain_split_mau": 8000,
                "domain_split_profit_krw": 400000,
                "long_mau": 40000,
                "long_profit_krw": 2500000,
            },
        },
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "paused"
    assert patched.json()["stage_targets"]["domain_split_profit_krw"] == 400000


def _month_day(months_back: int, day: int = 15) -> str:
    """ISO date inside the month `months_back` months before the current KST month."""
    months = db._recent_months(months_back + 1, db.today_kst())
    return f"{months[0]}-{day:02d}"


def test_time_entries_crud_and_krw_per_hour(client):
    today = db.today_kst().isoformat()

    created = client.post(
        "/api/time",
        headers=CSRF_HEADERS,
        json={"date": today, "project_id": "mealwiki", "hours": 10, "note": "레시피 페이지 8개"},
    )
    assert created.status_code == 201
    entry = created.json()
    assert entry["hours"] == 10
    assert entry["project_id"] == "mealwiki"

    # CSRF header is mandatory for mutations
    no_csrf = client.post("/api/time", json={"date": today, "project_id": "mealwiki", "hours": 1})
    assert no_csrf.status_code in (400, 403)

    # Validation: hours must be > 0
    bad = client.post("/api/time", headers=CSRF_HEADERS, json={"date": today, "project_id": "mealwiki", "hours": 0})
    assert bad.status_code == 422

    listed = client.get("/api/time?project=mealwiki").json()
    assert [e["id"] for e in listed] == [entry["id"]]
    assert client.get("/api/time?project=trip").json() == []

    client.post(
        "/api/revenue",
        headers=CSRF_HEADERS,
        json={
            "date": today,
            "project_id": "mealwiki",
            "channel": "coupang",
            "amount_original": 120000,
            "status": "confirmed",
        },
    )

    ov = client.get("/api/overview?project=all").json()
    meal = next(p for p in ov["portfolio"] if p["id"] == "mealwiki")
    assert meal["track"]["hours_30d"] == 10
    assert meal["track"]["net_30d_krw"] == 120000
    assert meal["track"]["krw_per_hour"] == 12000
    trip = next(p for p in ov["portfolio"] if p["id"] == "trip")
    assert trip["track"]["krw_per_hour"] is None  # no hours logged → honest null
    assert ov["summary"]["hours_30d"] == 10
    assert ov["summary"]["krw_per_hour"] == 12000
    assert ov["direction_brief"]
    assert len(ov["stations"]) == 5

    deleted = client.delete(f"/api/time/{entry['id']}", headers=CSRF_HEADERS)
    assert deleted.status_code == 200
    assert client.delete(f"/api/time/{entry['id']}", headers=CSRF_HEADERS).status_code == 404


def test_track_progress_cmgr_and_eta(client):
    # 3 completed months of growing MealWiki profit: 100k → 150k → 225k (CMGR 50%)
    for months_back, amount in ((3, 100000), (2, 150000), (1, 225000)):
        resp = client.post(
            "/api/revenue",
            headers=CSRF_HEADERS,
            json={
                "date": _month_day(months_back),
                "project_id": "mealwiki",
                "channel": "coupang",
                "amount_original": amount,
                "status": "confirmed",
            },
        )
        assert resp.status_code == 201

    ov = client.get("/api/overview?project=all").json()
    track = next(p for p in ov["portfolio"] if p["id"] == "mealwiki")["track"]
    assert track["cmgr_pct"] == 50.0
    # Basis = last completed month (225k) because the current month is still empty
    assert track["basis_net_krw"] == 225000
    assert track["track_progress"] == 0.75  # 225k / 300k toward the first station
    assert track["next_station_index"] == 1
    assert track["next_gap_krw"] == 75000
    # ln(300/225)/ln(1.5) = 0.7095 months ≈ 22 days
    assert track["eta_days"] == 22
    assert track["eta_label"] == "약 22일"
    assert track["exit_eta_days"] is not None and track["exit_eta_days"] > track["eta_days"]

    # Trip has no data → honest "need more data" instead of a fake ETA
    trip_track = next(p for p in ov["portfolio"] if p["id"] == "trip")["track"]
    assert trip_track["track_progress"] == 0.0
    assert trip_track["eta_days"] is None
    assert trip_track["direction_hint"].startswith("GA4")

    # Paused project is shown as an idle line
    db.update_project("localseat", {"status": "paused"})
    ov = client.get("/api/overview").json()
    paused_track = next(p for p in ov["portfolio"] if p["id"] == "localseat")["track"]
    assert paused_track["eta_label"] == "운휴"


def test_track_needs_two_months_of_data(client):
    client.post(
        "/api/revenue",
        headers=CSRF_HEADERS,
        json={
            "date": _month_day(1),
            "project_id": "trip",
            "channel": "travelpayouts",
            "amount_original": 400000,
            "status": "confirmed",
        },
    )
    ov = client.get("/api/overview?project=trip").json()
    track = next(p for p in ov["portfolio"] if p["id"] == "trip")["track"]
    assert track["cmgr_pct"] is None
    assert track["eta_label"] == "데이터 1개월 더 필요"
    # 400k sits between station 1 (300k) and station 2 (500k)
    assert track["track_progress"] == 1.5
    assert "트립위키" in ov["direction_brief"]


def test_track_helpers_and_exit_target_backward_compat(client):
    targets = dict(db.DEFAULT_STAGE_TARGETS)
    assert targets["target_exit_krw"] == 100_000_000
    stations = db.build_stations(targets)
    assert [s["label"] for s in stations] == ["계측 · 검증", "월 30만", "도메인 분리 50만", "월 300만", "엑싯 ×30"]
    assert stations[-1]["profit_krw"] == 3_333_334  # 1억 / 30 (rounded up)
    assert db.compute_track_progress(5_000_000, 0, targets) == 4.0
    assert db.compute_track_progress(0, 10_000, targets) == 2.0  # MAU alone can pass stations 1~3
    assert db.compute_cmgr([0, 0, 0]) == (None, 2)
    assert db.compute_eta_days(100, 100, None) == 0

    # Legacy stage_targets JSON without target_exit_krw still loads with the default
    patched = client.patch(
        "/api/projects/trip",
        headers=CSRF_HEADERS,
        json={"stage_targets": {"short_mau": 5000, "short_profit_krw": 300000, "domain_split_mau": 10000,
                                "domain_split_profit_krw": 500000, "long_mau": 50000, "long_profit_krw": 3000000}},
    )
    assert patched.json()["stage_targets"]["target_exit_krw"] == 100_000_000
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE projects SET stage_targets_json = ? WHERE id = 'trip'",
            ('{"short_mau": 5000, "short_profit_krw": 300000}',),
        )
    assert db.get_project("trip")["stage_targets"]["target_exit_krw"] == 100_000_000

    ov = client.get("/api/overview?project=trip").json()
    assert ov["exit_valuation"]["target_exit_krw"] == 100_000_000
    assert ov["exit_valuation"]["gap_to_target_krw"] == 100_000_000
