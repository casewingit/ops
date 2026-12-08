"""Pydantic models for Wingcraft Ops API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


ProjectStatus = Literal["active", "paused", "archived"]
RevenueStatus = Literal["estimated", "confirmed", "paid"]
EntryMode = Literal["auto_api", "csv_import", "manual"]
DeployMode = Literal["home-deployer", "manual", ""]
REPO_PATTERN = r"^$|^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"


class StageTargets(BaseModel):
    short_mau: int = Field(default=5000, ge=0)
    short_profit_krw: int = Field(default=300000, ge=0)
    domain_split_mau: int = Field(default=10000, ge=0)
    domain_split_profit_krw: int = Field(default=500000, ge=0)
    long_mau: int = Field(default=50000, ge=0)
    long_profit_krw: int = Field(default=3000000, ge=0)
    # Target sale price for this project (default: ~월 300만 × 30~36배 → 1억).
    target_exit_krw: int = Field(default=100_000_000, ge=0)


class ProjectCreate(BaseModel):
    id: str = Field(..., min_length=2, max_length=32, pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(..., min_length=1, max_length=80)
    tagline: str = Field(default="", max_length=160)
    domain: str = Field(default="", max_length=120)
    health_url: str = Field(default="", max_length=240)
    status: ProjectStatus = "active"
    accent_color: str = Field(default="#2563eb", max_length=20)
    ga4_property_id: str = Field(default="", max_length=40)
    gsc_site_url: str = Field(default="", max_length=200)
    travelpayouts_marker: str = Field(default="", max_length=40)
    repo: str = Field(default="", max_length=100, pattern=REPO_PATTERN)
    deploy_mode: DeployMode = ""
    stage_targets: StageTargets = Field(default_factory=StageTargets)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    tagline: str | None = Field(default=None, max_length=160)
    domain: str | None = Field(default=None, max_length=120)
    health_url: str | None = Field(default=None, max_length=240)
    status: ProjectStatus | None = None
    accent_color: str | None = Field(default=None, max_length=20)
    ga4_property_id: str | None = Field(default=None, max_length=40)
    gsc_site_url: str | None = Field(default=None, max_length=200)
    travelpayouts_marker: str | None = Field(default=None, max_length=40)
    repo: str | None = Field(default=None, max_length=100, pattern=REPO_PATTERN)
    deploy_mode: DeployMode | None = None
    stage_targets: StageTargets | None = None


class RevenueCreate(BaseModel):
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    project_id: str = Field(..., min_length=2, max_length=32)
    channel: str = Field(..., min_length=1, max_length=40)
    sub_id: str = Field(default="", max_length=80)
    currency: str = Field(default="KRW", min_length=3, max_length=6)
    amount_original: float = Field(..., ge=0)
    fx_rate_krw: float = Field(default=1.0, gt=0)
    amount_krw: int | None = Field(default=None, ge=0)
    clicks: int = Field(default=0, ge=0)
    conversions: int = Field(default=0, ge=0)
    status: RevenueStatus = "confirmed"
    memo: str = Field(default="", max_length=240)

    @field_validator("currency")
    @classmethod
    def upper_currency(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("channel")
    @classmethod
    def clean_channel(cls, value: str) -> str:
        return value.strip().lower()


class CostCreate(BaseModel):
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    project_id: str = Field(default="shared", min_length=2, max_length=32)
    category: str = Field(..., min_length=1, max_length=40)
    vendor: str = Field(..., min_length=1, max_length=80)
    amount_krw: int = Field(..., ge=0)
    is_recurring: bool = False
    memo: str = Field(default="", max_length=240)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str) -> str:
        return value.strip().lower()


class TrafficCreate(BaseModel):
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    project_id: str = Field(..., min_length=2, max_length=32)
    source: Literal["ga4", "gsc", "naver", "manual"] = "manual"
    users: int = Field(default=0, ge=0)
    sessions: int = Field(default=0, ge=0)
    pageviews: int = Field(default=0, ge=0)
    affiliate_clicks: int = Field(default=0, ge=0)
    impressions: int = Field(default=0, ge=0)
    search_clicks: int = Field(default=0, ge=0)
    avg_position: float | None = Field(default=None, ge=0)


class TimeEntryCreate(BaseModel):
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    project_id: str = Field(..., min_length=2, max_length=32)
    hours: float = Field(..., gt=0, le=168)
    note: str = Field(default="", max_length=240)


class SyncRequest(BaseModel):
    connectors: list[Literal["health", "deploys", "travelpayouts", "ga4", "gsc"]] | None = None
    days: int = Field(default=30, ge=1, le=90)
