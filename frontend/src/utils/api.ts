import type {
  BootstrapResponse,
  CostEntry,
  OverviewResponse,
  DeployMode,
  Project,
  RevenueEntry,
  StageTargets,
  SyncConnectorId,
  SyncRun,
  TimeEntry,
  UnitEconomicsResponse,
} from "../types";

const MUTATION_HEADERS = {
  "Content-Type": "application/json",
  "X-Requested-With": "WingcraftOps",
};

async function handleJson<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail = `요청 실패 (${resp.status})`;
    try {
      const err = await resp.json();
      if (typeof err?.detail === "string") detail = err.detail;
    } catch {
      // keep default message
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  bootstrap: () => fetch("/api/bootstrap").then((r) => handleJson<BootstrapResponse>(r)),

  overview: (project = "all", months = 6) =>
    fetch(`/api/overview?project=${encodeURIComponent(project)}&months=${months}`).then((r) =>
      handleJson<OverviewResponse>(r)
    ),

  unitEconomics: (project = "all", days = 30) =>
    fetch(`/api/unit-economics?project=${encodeURIComponent(project)}&days=${days}`).then((r) =>
      handleJson<UnitEconomicsResponse>(r)
    ),

  revenueList: (project = "all") =>
    fetch(`/api/revenue?project=${encodeURIComponent(project)}`).then((r) => handleJson<RevenueEntry[]>(r)),

  costList: (project = "all") =>
    fetch(`/api/costs?project=${encodeURIComponent(project)}`).then((r) => handleJson<CostEntry[]>(r)),

  addRevenue: (payload: {
    date: string;
    project_id: string;
    channel: string;
    sub_id: string;
    currency: string;
    amount_original: number;
    fx_rate_krw: number;
    clicks: number;
    conversions: number;
    status: "estimated" | "confirmed" | "paid";
    memo: string;
  }) =>
    fetch("/api/revenue", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<RevenueEntry>(r)),

  deleteRevenue: (id: number) =>
    fetch(`/api/revenue/${id}`, {
      method: "DELETE",
      headers: { "X-Requested-With": "WingcraftOps" },
    }).then((r) => handleJson<{ deleted: number }>(r)),

  importCsv: (formData: FormData) =>
    fetch("/api/revenue/import-csv", {
      method: "POST",
      headers: { "X-Requested-With": "WingcraftOps" },
      body: formData,
    }).then((r) =>
      handleJson<{
        inserted: number;
        updated: number;
        skipped_rows: number;
        detected_columns: Record<string, string | null>;
      }>(r)
    ),

  addCost: (payload: {
    date: string;
    project_id: string;
    category: string;
    vendor: string;
    amount_krw: number;
    is_recurring: boolean;
    memo: string;
  }) =>
    fetch("/api/costs", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<CostEntry>(r)),

  deleteCost: (id: number) =>
    fetch(`/api/costs/${id}`, {
      method: "DELETE",
      headers: { "X-Requested-With": "WingcraftOps" },
    }).then((r) => handleJson<{ deleted: number }>(r)),

  timeList: (project = "all") =>
    fetch(`/api/time?project=${encodeURIComponent(project)}`).then((r) => handleJson<TimeEntry[]>(r)),

  addTime: (payload: { date: string; project_id: string; hours: number; note: string }) =>
    fetch("/api/time", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<TimeEntry>(r)),

  deleteTime: (id: number) =>
    fetch(`/api/time/${id}`, {
      method: "DELETE",
      headers: { "X-Requested-With": "WingcraftOps" },
    }).then((r) => handleJson<{ deleted: number }>(r)),

  addTraffic: (payload: {
    date: string;
    project_id: string;
    source: "ga4" | "gsc" | "naver" | "manual";
    users: number;
    sessions: number;
    pageviews: number;
    affiliate_clicks: number;
    impressions: number;
    search_clicks: number;
  }) =>
    fetch("/api/traffic", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<{ saved: boolean }>(r)),

  createProject: (payload: {
    id: string;
    name: string;
    tagline: string;
    domain: string;
    health_url: string;
    status: "active" | "paused" | "archived";
    accent_color: string;
    ga4_property_id: string;
    gsc_site_url: string;
    travelpayouts_marker: string;
    stage_targets: StageTargets;
  }) =>
    fetch("/api/projects", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<Project>(r)),

  updateProject: (
    id: string,
    payload: Partial<{
      name: string;
      tagline: string;
      domain: string;
      health_url: string;
      status: "active" | "paused" | "archived";
      accent_color: string;
      ga4_property_id: string;
      gsc_site_url: string;
      travelpayouts_marker: string;
      repo: string;
      deploy_mode: DeployMode;
      stage_targets: StageTargets;
    }>
  ) =>
    fetch(`/api/projects/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(payload),
    }).then((r) => handleJson<Project>(r)),

  sync: (connectors?: SyncConnectorId[]) =>
    fetch("/api/sync", {
      method: "POST",
      headers: MUTATION_HEADERS,
      body: JSON.stringify(connectors ? { connectors, days: 30 } : { days: 30 }),
    }).then((r) => handleJson<{ runs: SyncRun[] }>(r)),
};
