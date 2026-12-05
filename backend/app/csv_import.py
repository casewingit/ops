"""CSV importer for Coupang Partners and generic affiliate settlement reports."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from typing import Any


DATE_HEADERS = ("날짜", "일자", "주문일", "정산일", "date", "day", "order_date")
AMOUNT_HEADERS = ("수익", "수수료", "정산금액", "예상수익", "commission", "revenue", "amount", "amount_krw", "earnings")
CLICKS_HEADERS = ("클릭", "클릭수", "clicks")
CONVERSION_HEADERS = ("구매건수", "주문수", "전환수", "건수", "orders", "conversions")
SUBID_HEADERS = ("서브아이디", "subid", "sub_id", "tracking", "채널", "태그")
MEMO_HEADERS = ("상품명", "카테고리", "비고", "memo", "product", "item")


def _norm_header(header: str) -> str:
    return re.sub(r"[\s_\-\(\)\[\]]+", "", header.strip().lower())


def _find_column(fieldnames: list[str], candidates: tuple[str, ...]) -> str | None:
    norm_candidates = {_norm_header(c) for c in candidates}
    for name in fieldnames:
        if _norm_header(name) in norm_candidates:
            return name
    for name in fieldnames:
        normed = _norm_header(name)
        if any(cand in normed for cand in norm_candidates):
            return name
    return None


def _parse_date(raw: str) -> str | None:
    text = raw.strip()
    if not text:
        return None
    # Handle YYYY-MM-DD, YYYY.MM.DD, YYYY/MM/DD, YYYYMMDD, or timestamps
    match = re.search(r"(\d{4})[.\-/]?(\d{2})[.\-/]?(\d{2})", text)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def _parse_number(raw: str | None) -> float:
    if not raw:
        return 0.0
    cleaned = re.sub(r"[^\d.\-]", "", raw.strip())
    if not cleaned or cleaned in {"-", "."}:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_revenue_csv(
    raw_bytes: bytes,
    *,
    project_id: str,
    channel: str = "coupang",
    currency: str = "KRW",
    fx_rate_krw: float = 1.0,
) -> dict[str, Any]:
    """Decode UTF-8/CP949 CSV and return normalized revenue entries + skipped row details."""
    text = ""
    for encoding in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            text = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        raise ValueError("CSV 파일이 비어 있거나 읽을 수 없는 인코딩입니다.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 헤더를 찾을 수 없습니다.")

    fieldnames = [f for f in reader.fieldnames if f is not None]
    date_col = _find_column(fieldnames, DATE_HEADERS)
    amount_col = _find_column(fieldnames, AMOUNT_HEADERS)
    if not date_col or not amount_col:
        raise ValueError(
            "필수 컬럼(날짜, 수익/수수료)을 인식하지 못했습니다. "
            f"감지된 헤더: {', '.join(fieldnames[:10])}"
        )

    clicks_col = _find_column(fieldnames, CLICKS_HEADERS)
    conv_col = _find_column(fieldnames, CONVERSION_HEADERS)
    sub_col = _find_column(fieldnames, SUBID_HEADERS)
    memo_col = _find_column(fieldnames, MEMO_HEADERS)

    entries: list[dict[str, Any]] = []
    skipped = 0
    for idx, row in enumerate(reader, start=2):
        parsed_date = _parse_date(row.get(date_col) or "")
        amount_val = _parse_number(row.get(amount_col))
        clicks_val = int(round(_parse_number(row.get(clicks_col)))) if clicks_col else 0
        conv_val = int(round(_parse_number(row.get(conv_col)))) if conv_col else 0
        sub_val = (row.get(sub_col) or "").strip() if sub_col else ""
        memo_val = (row.get(memo_col) or "").strip()[:180] if memo_col else ""

        if not parsed_date or (amount_val <= 0 and clicks_val <= 0):
            skipped += 1
            continue

        fingerprint = hashlib.sha1(
            f"{project_id}|{channel}|{parsed_date}|{sub_val}|{amount_val:.2f}|{clicks_val}|{conv_val}|{memo_val}".encode(
                "utf-8"
            )
        ).hexdigest()[:16]

        entries.append(
            {
                "date": parsed_date,
                "project_id": project_id,
                "channel": channel.strip().lower(),
                "sub_id": sub_val,
                "currency": currency.strip().upper(),
                "amount_original": amount_val,
                "fx_rate_krw": fx_rate_krw,
                "amount_krw": int(round(amount_val * fx_rate_krw)),
                "clicks": clicks_val,
                "conversions": conv_val,
                "status": "confirmed",
                "entry_mode": "csv_import",
                "external_ref": f"csv:{channel}:{fingerprint}",
                "memo": memo_val or f"CSV row #{idx}",
            }
        )

    return {
        "detected_columns": {
            "date": date_col,
            "amount": amount_col,
            "clicks": clicks_col,
            "conversions": conv_col,
            "sub_id": sub_col,
            "memo": memo_col,
        },
        "entries": entries,
        "skipped_rows": skipped,
    }
