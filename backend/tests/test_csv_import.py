"""Tests for Coupang Partners CSV import & deduplication."""

from __future__ import annotations

from conftest import CSRF_HEADERS


def test_coupang_csv_import_and_dedup(client):
    csv_body = (
        "날짜,서브아이디,클릭수,구매건수,수익,상품명\n"
        "2026-12-01,trip-jp-tokyo,120,4,\"18,500\",멀티어댑터\n"
        "2026.12.02,trip-vn-danang,85,2,\"9,200\",샤워기 필터\n"
        "2026-12-03,,0,0,0,빈행\n"
    ).encode("utf-8-sig")

    resp1 = client.post(
        "/api/revenue/import-csv",
        headers=CSRF_HEADERS,
        data={"project_id": "trip", "channel": "coupang", "currency": "KRW", "fx_rate_krw": "1"},
        files={"file": ("coupang-dec.csv", csv_body, "text/csv")},
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["inserted"] == 2
    assert body1["updated"] == 0
    assert body1["skipped_rows"] == 1

    # Re-uploading identical CSV should update (deduplicate), not double count
    resp2 = client.post(
        "/api/revenue/import-csv",
        headers=CSRF_HEADERS,
        data={"project_id": "trip", "channel": "coupang", "currency": "KRW", "fx_rate_krw": "1"},
        files={"file": ("coupang-dec.csv", csv_body, "text/csv")},
    )
    assert resp2.status_code == 200
    assert resp2.json()["inserted"] == 0
    assert resp2.json()["updated"] == 2

    rows = client.get("/api/revenue?project=trip").json()
    assert len(rows) == 2
    assert sum(r["amount_krw"] for r in rows) == 27700


def test_csv_missing_required_columns_returns_400(client):
    bad_csv = b"foo,bar\n1,2\n"
    resp = client.post(
        "/api/revenue/import-csv",
        headers=CSRF_HEADERS,
        data={"project_id": "trip", "channel": "coupang"},
        files={"file": ("bad.csv", bad_csv, "text/csv")},
    )
    assert resp.status_code == 400
