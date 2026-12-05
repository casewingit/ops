"""Tests for external connectors (Health, Travelpayouts) and Cloudflare Access / CSRF security."""

from __future__ import annotations

import asyncio
import httpx
from app import connectors, db
from conftest import CSRF_HEADERS


def test_csrf_header_required_on_mutations(client):
    resp = client.post(
        "/api/costs",
        json={
            "date": "2026-12-05",
            "project_id": "shared",
            "category": "domain",
            "vendor": "Cloudflare",
            "amount_krw": 15000,
        },
    )
    assert resp.status_code == 403


def test_cloudflare_access_allowlist_enforced(client, monkeypatch):
    monkeypatch.setenv("OPS_ALLOW_EMAILS", "hyojin@example.com,dahun@example.com")

    # Health endpoint stays open for Docker HEALTHCHECK
    assert client.get("/api/health").status_code == 200

    # Unauthenticated request blocked
    assert client.get("/api/bootstrap").status_code == 403

    # Unknown email blocked
    assert (
        client.get(
            "/api/bootstrap",
            headers={"Cf-Access-Authenticated-User-Email": "intruder@evil.com"},
        ).status_code
        == 403
    )

    # Allowed email passes
    ok = client.get(
        "/api/bootstrap",
        headers={"Cf-Access-Authenticated-User-Email": "hyojin@example.com"},
    )
    assert ok.status_code == 200
    assert ok.json()["auth"]["cloudflare_access_enforced"] is True


def test_security_headers_present(client):
    resp = client.get("/api/health")
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in resp.headers


def test_sync_health_and_travelpayouts_with_mock_transport(client, monkeypatch):
    monkeypatch.setenv("TRAVELPAYOUTS_API_TOKEN", "test-token")
    monkeypatch.setenv("OPS_FX_USD_KRW", "1400")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.travelpayouts.com":
            body = request.read().decode("utf-8")
            if '"redirect"' in body:
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {"date": "2026-12-04", "type": "redirect"},
                            {"date": "2026-12-04", "type": "redirect"},
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "action_id": "act-101",
                            "campaign_id": 100,
                            "campaign_name_en": "Klook",
                            "state": "paid",
                            "paid_profit_usd": 12.5,
                            "processing_profit_usd": 0.0,
                            "date": "2026-12-04",
                            "sub_id": "jp-osaka",
                            "type": "action",
                        },
                        {
                            "action_id": "act-102",
                            "campaign_id": 100,
                            "campaign_name_en": "Aviasales",
                            "state": "cancelled",
                            "paid_profit_usd": 0.0,
                            "processing_profit_usd": 5.0,
                            "date": "2026-12-04",
                            "type": "action",
                        },
                    ]
                },
            )
        if request.url.host == "tripwiki.wingcraft.co":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(503, text="down")

    async def run_mocked():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as mock_client:
            h = await connectors.sync_health(client=mock_client)
            tp = await connectors.sync_travelpayouts(days=30, client=mock_client)
            return h, tp

    h_run, tp_run = asyncio.run(run_mocked())
    assert h_run["status"] == "ok"
    assert tp_run["status"] == "ok"
    assert tp_run["records_synced"] == 3

    trip_proj = db.get_project("trip")
    assert trip_proj["health"]["ok"] is True
    assert trip_proj["health"]["status_code"] == 200

    revs = client.get("/api/revenue?project=trip").json()
    assert len(revs) == 1
    assert revs[0]["amount_krw"] == 17500
    assert revs[0]["status"] == "paid"
    assert revs[0]["sub_id"] == "jp-osaka"
