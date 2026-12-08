export type ProjectStatus = "active" | "paused" | "archived";
export type RevenueStatus = "estimated" | "confirmed" | "paid";
export type TabId = "overview" | "ledger" | "settings";

export interface StageTargets {
  short_mau: number;
  short_profit_krw: number;
  domain_split_mau: number;
  domain_split_profit_krw: number;
  long_mau: number;
  long_profit_krw: number;
  target_exit_krw: number;
}

export type DeployMode = "home-deployer" | "manual" | "";
export type SyncConnectorId = "health" | "deploys" | "travelpayouts" | "ga4" | "gsc";

/** Scalar fields copied from the service's own /api/health response. */
export interface HealthDetail {
  status?: string;
  ok?: boolean;
  service?: string;
  version?: string;
  db?: string;
  last_sync?: string;
  last_status?: string;
}

export interface ProjectHealth {
  ok: boolean | null;
  status_code: number | null;
  latency_ms: number | null;
  checked_at: string | null;
  detail: HealthDetail;
}

/** Latest home-deployer result, read from the repo's deploy issues. */
export interface ProjectDeploy {
  sha: string;
  title: string;
  deployed_at: string | null;
  url: string;
  failed_open: number | null;
  checked_at: string | null;
  error: string;
}

export interface Project {
  id: string;
  name: string;
  tagline: string;
  domain: string;
  health_url: string;
  status: ProjectStatus;
  accent_color: string;
  ga4_property_id: string;
  gsc_site_url: string;
  travelpayouts_marker: string;
  repo: string;
  deploy_mode: DeployMode;
  stage_targets: StageTargets;
  health: ProjectHealth;
  deploy: ProjectDeploy;
  created_at: string;
  updated_at: string;
}

export interface ProjectMetrics {
  revenue_krw: number;
  confirmed_revenue_krw: number;
  estimated_revenue_krw: number;
  cost_krw: number;
  net_profit_krw: number;
  margin_pct: number;
  users_30d: number;
  /** true: GA4 distinct visitors for the window; false: sum of daily users (counts repeat visitors again). */
  users_30d_distinct: boolean;
  pageviews_30d: number;
  affiliate_clicks_30d: number;
  search_clicks_30d: number;
  search_impressions_30d: number;
  conversions_month: number;
  ctr_pct: number;
  rpm_krw: number;
  epc_krw: number;
}

export interface StageProgress {
  current_stage: "validation" | "monetizing" | "domain_split" | "exit_ready";
  stage_label: string;
  domain_split_ready: boolean;
  short_mau_pct: number;
  short_profit_pct: number;
  domain_split_mau_pct: number;
  domain_split_profit_pct: number;
  long_mau_pct: number;
  long_profit_pct: number;
}

export interface InsightItem {
  tone: "win" | "warn" | "action" | "info";
  tag: string;
  headline: string;
  action: string;
}

export interface TopChannelItem {
  channel: string;
  revenue_krw: number;
  share_pct: number;
  clicks: number;
  conversions: number;
  epc_krw: number;
}

export type StrategicQuadrant = "star" | "gem" | "leak" | "park";

export interface TrackStation {
  index: number;
  key: "validation" | "short" | "domain_split" | "long" | "exit";
  label: string;
  profit_krw: number;
  mau: number;
}

/** Milestone track (노선도) data for one project. */
export interface ProjectTrack {
  track_progress: number; // 0.0 ~ 4.0
  next_station_index: number;
  next_station_label: string;
  next_gap_krw: number;
  next_gap_label: string;
  cmgr_pct: number | null;
  eta_days: number | null;
  eta_label: string;
  exit_eta_days: number | null;
  exit_eta_label: string;
  direction_hint: string;
  hours_30d: number;
  net_30d_krw: number;
  krw_per_hour: number | null;
  basis_net_krw: number;
  basis_revenue_krw: number;
  basis_cost_krw: number;
  net_series: number[];
  stations: TrackStation[];
}

export interface PortfolioProject extends Project {
  metrics: ProjectMetrics;
  stage: StageProgress;
  quadrant: StrategicQuadrant;
  strategy_action: string;
  valuation_30x_krw: number;
  profit_share_pct: number;
  track: ProjectTrack;
}

export interface MonthlySeriesPoint {
  month: string;
  revenue_krw: number;
  cost_krw: number;
  net_profit_krw: number;
  users: number;
  users_distinct: boolean;
}

export interface OverviewResponse {
  as_of_month: string;
  scope: string;
  shared_cost_month_krw: number;
  chairman_brief: string;
  direction_brief: string;
  stations: TrackStation[];
  summary: {
    revenue_krw: number;
    confirmed_revenue_krw: number;
    estimated_revenue_krw: number;
    cost_krw: number;
    net_profit_krw: number;
    mom_net_delta_krw: number;
    margin_pct: number;
    users_30d: number;
    pageviews_30d: number;
    affiliate_clicks_30d: number;
    search_clicks_30d: number;
    ctr_pct: number;
    rpm_krw: number;
    epc_krw: number;
    cumulative_revenue_krw: number;
    cumulative_cost_krw: number;
    cumulative_net_profit_krw: number;
    hours_30d: number;
    net_30d_krw: number;
    krw_per_hour: number | null;
  };
  exit_valuation: {
    trailing_avg_net_krw: number;
    conservative_24x_krw: number;
    base_30x_krw: number;
    premium_36x_krw: number;
    target_exit_krw: number;
    gap_to_target_krw: number;
  };
  stage_targets: StageTargets;
  stage: StageProgress;
  insights: InsightItem[];
  top_channels: TopChannelItem[];
  portfolio: PortfolioProject[];
  monthly_series: MonthlySeriesPoint[];
}

export interface ConnectorStatus {
  id: string;
  name: string;
  configured: boolean;
  mode: "auto_api" | "csv_import";
  description: string;
  projects: string[];
  missing_hint?: string | null;
}

export interface SyncRun {
  id: number;
  connector: string;
  project_id: string;
  status: string;
  records_synced: number;
  message: string;
  started_at: string;
  finished_at: string;
}

export interface BootstrapResponse {
  user: string;
  app_version: string;
  auth: {
    cloudflare_access_enforced: boolean;
    allowed_email_count: number;
  };
  projects: Project[];
  connectors: ConnectorStatus[];
  recent_syncs: SyncRun[];
}

export interface RevenueEntry {
  id: number;
  date: string;
  project_id: string;
  channel: string;
  sub_id: string;
  currency: string;
  amount_original: number;
  fx_rate_krw: number;
  amount_krw: number;
  clicks: number;
  conversions: number;
  status: RevenueStatus;
  entry_mode: string;
  memo: string;
  created_at: string;
}

export interface CostEntry {
  id: number;
  date: string;
  project_id: string;
  category: string;
  vendor: string;
  amount_krw: number;
  is_recurring: boolean;
  memo: string;
  created_at: string;
}

export interface TimeEntry {
  id: number;
  date: string;
  project_id: string;
  hours: number;
  note: string;
  created_at: string;
}

export interface UnitEconomicsResponse {
  scope: string;
  days: number;
  start_date: string;
  total_revenue_krw: number;
  channels: Array<{
    channel: string;
    revenue_krw: number;
    share_pct: number;
    clicks: number;
    conversions: number;
    epc_krw: number;
    cvr_pct: number;
    entries: number;
  }>;
  sub_ids: Array<{
    project_id: string;
    sub_id: string;
    channel: string;
    revenue_krw: number;
    clicks: number;
    conversions: number;
    epc_krw: number;
  }>;
  pages: Array<{
    project_id: string;
    path: string;
    views: number;
    affiliate_clicks: number;
    ctr_pct: number;
    top_offer_id: string;
  }>;
}
