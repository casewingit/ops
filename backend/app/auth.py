"""Access control and CSRF protection helpers for Wingcraft Ops."""

from __future__ import annotations

import os
from fastapi import HTTPException, Request


def allowed_emails() -> set[str]:
    raw = os.getenv("OPS_ALLOW_EMAILS", "").strip()
    if not raw:
        return set()
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def auth_mode() -> dict[str, object]:
    emails = sorted(allowed_emails())
    return {
        "cloudflare_access_enforced": bool(emails),
        "allowed_email_count": len(emails),
    }


def require_access(request: Request) -> str:
    """Enforce Cloudflare Zero Trust Access header when OPS_ALLOW_EMAILS is configured."""
    emails = allowed_emails()
    header_email = (request.headers.get("Cf-Access-Authenticated-User-Email") or "").strip().lower()
    if not emails:
        return header_email or "local-dev"
    if not header_email or header_email not in emails:
        raise HTTPException(
            status_code=403,
            detail="Cloudflare Access 인증이 필요합니다.",
        )
    return header_email


def require_csrf_header(request: Request) -> None:
    """Block cross-site form/fetch mutations unless the custom header is present."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        marker = (request.headers.get("X-Requested-With") or "").strip()
        if marker != "WingcraftOps":
            raise HTTPException(
                status_code=403,
                detail="잘못된 요청 헤더입니다 (X-Requested-With 필요).",
            )
