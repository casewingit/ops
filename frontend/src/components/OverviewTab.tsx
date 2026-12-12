import { ArrowUpRight, Check, Download, Minus, Plus } from "lucide-react";
import type { ConnectorStatus, OverviewResponse, PortfolioProject } from "../types";
import { formatKrw, formatKrwCompact, formatNumber, formatTimestampKst } from "../utils/format";

interface Props {
  data: OverviewResponse;
  connectors: ConnectorStatus[];
  selectedProject: string;
  onSelectProject: (id: string) => void;
  onGoLedger: (projectId: string) => void;
  onGoSettings: () => void;
}

function HealthPill({ project }: { project: PortfolioProject }) {
  if (project.status === "paused") {
    // 보류는 사업 우선순위 표시일 뿐이라, 서비스가 실제로 떠 있는지는 따로 보여 준다.
    const live = project.health.ok;
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500"
        title={`최근 점검: ${formatTimestampKst(project.health.checked_at)}`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${live === false ? "bg-rose-500" : "bg-slate-400"}`} />
        보류{live === true ? " · 서비스 응답 정상" : live === false ? " · 응답 없음" : ""}
      </span>
    );
  }
  if (project.health.ok === true) {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700"
        title={`최근 점검: ${formatTimestampKst(project.health.checked_at)}`}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
        정상 {project.health.latency_ms ? `${project.health.latency_ms}ms` : ""}
      </span>
    );
  }
  if (project.health.ok === false) {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700"
        title={`최근 점검: ${formatTimestampKst(project.health.checked_at)}`}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
        장애 {project.health.status_code ?? ""}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
      <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
      미점검
    </span>
  );
}

function deployText(project: PortfolioProject): { text: string; tone: "ok" | "warn" | "muted"; href?: string; title?: string } {
  const d = project.deploy;
  if (project.deploy_mode === "manual") {
    return { text: "수동 배포 (home-deployer 미적용)", tone: "muted" };
  }
  if (project.deploy_mode !== "home-deployer" || !project.repo) {
    return { text: "배포 방식 확인 필요", tone: "muted" };
  }
  if (!d.checked_at) {
    return { text: "동기화 후 표시", tone: "muted" };
  }
  if (d.error && !d.sha) {
    return { text: "확인 실패 · 다음 동기화에서 재시도", tone: "warn", title: d.error };
  }
  if (!d.sha) {
    return { text: "배포 이력 없음", tone: "muted" };
  }
  const failed = d.failed_open ?? 0;
  return {
    text: `${d.sha} · ${formatTimestampKst(d.deployed_at)}${failed > 0 ? ` · 실패 이슈 ${failed}건` : ""}`,
    tone: failed > 0 ? "warn" : "ok",
    href: d.url || undefined,
    title: d.title,
  };
}

function serviceText(project: PortfolioProject): string | null {
  const h = project.health.detail || {};
  const parts: string[] = [];
  if (h.version) {
    // localseat reports its full commit SHA as version; show it like a git short hash.
    parts.push(/^[0-9a-f]{40}$/.test(h.version) ? h.version.slice(0, 7) : `v${h.version}`);
  }
  if (h.db) parts.push(h.db === "connected" ? "DB 연결됨" : `DB ${h.db}`);
  if (h.last_sync) {
    const status = h.last_status === "success" ? "성공" : h.last_status || "";
    parts.push(`데이터 수집 ${status} ${formatTimestampKst(h.last_sync)}`.replace(/\s+/g, " ").trim());
  }
  return parts.length ? parts.join(" · ") : null;
}

function nextGoal(project: PortfolioProject): { label: string; target: number; pct: number; splitReady: boolean } {
  const net = Math.max(0, project.metrics.net_profit_krw);
  const t = project.stage_targets;
  if (net >= t.domain_split_profit_krw || project.stage.domain_split_ready) {
    return {
      label: `장기 목표 (${formatKrwCompact(t.long_profit_krw)})`,
      target: t.long_profit_krw,
      pct: t.long_profit_krw > 0 ? Math.min(100, (net / t.long_profit_krw) * 100) : 0,
      splitReady: true,
    };
  }
  if (net >= t.short_profit_krw) {
    return {
      label: `도메인 분리 (${formatKrwCompact(t.domain_split_profit_krw)})`,
      target: t.domain_split_profit_krw,
      pct: t.domain_split_profit_krw > 0 ? Math.min(100, (net / t.domain_split_profit_krw) * 100) : 0,
      splitReady: false,
    };
  }
  return {
    label: `단기 목표 (${formatKrwCompact(t.short_profit_krw)})`,
    target: t.short_profit_krw,
    pct: t.short_profit_krw > 0 ? Math.min(100, (net / t.short_profit_krw) * 100) : 0,
    splitReady: false,
  };
}

function StatusChip({
  label,
  ok,
  onClick,
}: {
  label: string;
  ok: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium transition ${
        ok
          ? "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
          : "bg-slate-100 text-slate-500 hover:bg-slate-200 hover:text-slate-700"
      }`}
      title={ok ? `${label} 연동됨` : `${label} 미연동 — 클릭해서 설정`}
    >
      {ok ? <Check className="h-3 w-3" /> : <Minus className="h-3 w-3" />}
      {label}
    </button>
  );
}

export function OverviewTab({
  data,
  connectors,
  selectedProject,
  onSelectProject,
  onGoLedger,
  onGoSettings,
}: Props) {
  const s = data.summary;
  const activeCount = data.portfolio.filter((p) => p.status === "active").length;
  const pausedCount = data.portfolio.filter((p) => p.status !== "active").length;
  const downCount = data.portfolio.filter((p) => p.status === "active" && p.health.ok === false).length;

  const connMap = new Map(connectors.map((c) => [c.id, c.configured]));
  const hasTpGlobal = connMap.get("travelpayouts") ?? false;
  const hasGa4Global = connMap.get("ga4") ?? false;
  const hasGscGlobal = connMap.get("gsc") ?? false;

  return (
    <div className="space-y-6">
      {/* 1. Compact Overall Summary Bar */}
      <section className="grid grid-cols-2 divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white sm:grid-cols-5 sm:divide-x sm:divide-y-0">
        <div className="px-4 py-3.5">
          <div className="text-[11px] font-medium text-slate-500">프로젝트</div>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className="text-lg font-bold text-slate-900 tabular-nums">{data.portfolio.length}개</span>
            <span className="text-[11px] text-slate-500">
              운영 {activeCount} · 보류 {pausedCount}
            </span>
          </div>
          {downCount > 0 && (
            <div className="mt-0.5 text-[11px] font-semibold text-rose-600">장애 {downCount}건</div>
          )}
        </div>

        <div className="px-4 py-3.5">
          <div className="text-[11px] font-medium text-slate-500">이번 달 매출 ({data.as_of_month})</div>
          <div className="mt-1 text-lg font-bold text-slate-900 tabular-nums">{formatKrw(s.revenue_krw)}</div>
        </div>

        <div className="px-4 py-3.5">
          <div className="text-[11px] font-medium text-slate-500">이번 달 비용</div>
          <div className="mt-1 text-lg font-bold text-slate-900 tabular-nums">{formatKrw(s.cost_krw)}</div>
        </div>

        <div className="px-4 py-3.5">
          <div className="text-[11px] font-medium text-slate-500">이번 달 순이익</div>
          <div
            className={`mt-1 text-lg font-bold tabular-nums ${
              s.net_profit_krw > 0
                ? "text-emerald-700"
                : s.net_profit_krw < 0
                ? "text-rose-600"
                : "text-slate-900"
            }`}
          >
            {formatKrw(s.net_profit_krw)}
          </div>
        </div>

        <div className="col-span-2 px-4 py-3.5 sm:col-span-1">
          <div className="text-[11px] font-medium text-slate-500">30일 방문자 합계 · 검색 클릭</div>
          <div className="mt-1 flex items-baseline gap-1.5 tabular-nums">
            <span className="text-lg font-bold text-slate-900">{formatNumber(s.users_30d)}명</span>
            <span className="text-[11px] text-slate-500">검색 {formatNumber(s.search_clicks_30d)}</span>
          </div>
        </div>
      </section>

      {/* 2. All Projects Side-by-Side Status Cards */}
      <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {data.portfolio.map((proj) => {
          const m = proj.metrics;
          const paused = proj.status !== "active";
          const goal = nextGoal(proj);
          const ga4Ok = hasGa4Global && Boolean(proj.ga4_property_id);
          const gscOk = hasGscGlobal && Boolean(proj.gsc_site_url);
          const tpOk = hasTpGlobal && Boolean(proj.travelpayouts_marker);
          const deploy = deployText(proj);
          const service = serviceText(proj);

          return (
            <article
              key={proj.id}
              className={`flex flex-col justify-between rounded-xl border bg-white p-5 ${
                paused ? "border-slate-200/80 opacity-75" : "border-slate-200"
              }`}
            >
              <div>
                {/* Header */}
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: paused ? "#94a3b8" : proj.accent_color || "#2563eb" }}
                      />
                      <h2 className="truncate text-base font-bold text-slate-900">{proj.name.split(" ")[0]}</h2>
                    </div>
                    {proj.domain && (
                      <a
                        href={`https://${proj.domain}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-0.5 inline-flex items-center gap-0.5 text-xs text-slate-500 hover:text-slate-900"
                      >
                        {proj.domain}
                        <ArrowUpRight className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                  <HealthPill project={proj} />
                </div>
                {proj.tagline && <p className="mt-2 text-xs leading-relaxed text-slate-600">{proj.tagline}</p>}

                {/* Traffic Metrics */}
                <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-3.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">
                      30일 방문자
                      {!m.users_30d_distinct && m.users_30d > 0 && (
                        <span
                          className="ml-1 text-[10px] text-amber-700"
                          title="GA4 순방문자 수를 아직 받지 못해 일별 사용자 수를 더한 값입니다. 재방문자가 중복으로 셉니다."
                        >
                          (일별 합계)
                        </span>
                      )}
                    </span>
                    <span className="font-semibold text-slate-900 tabular-nums">{formatNumber(m.users_30d)}명</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">구글 검색 클릭</span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {formatNumber(m.search_clicks_30d)}회
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500" title="제휴 클릭 수 ÷ 30일 방문자 수. 한 사람이 여러 번 누르면 100%를 넘을 수 있습니다.">
                      제휴 클릭 (방문자 대비)
                    </span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {formatNumber(m.affiliate_clicks_30d)}회{" "}
                      <span className="font-normal text-slate-400">({m.ctr_pct.toFixed(1)}%)</span>
                    </span>
                  </div>
                </div>

                {/* Profit Metrics */}
                <div className="mt-3.5 space-y-1.5 border-t border-slate-100 pt-3.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">이번 달 매출</span>
                    <span className="font-semibold text-slate-900 tabular-nums">{formatKrw(m.revenue_krw)}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">이번 달 비용</span>
                    <span className="font-medium text-slate-600 tabular-nums">{formatKrw(m.cost_krw)}</span>
                  </div>
                  <div className="flex items-center justify-between pt-0.5">
                    <span className="font-semibold text-slate-800">순이익</span>
                    <span
                      className={`text-sm font-bold tabular-nums ${
                        m.net_profit_krw > 0
                          ? "text-emerald-700"
                          : m.net_profit_krw < 0
                          ? "text-rose-600"
                          : "text-slate-900"
                      }`}
                    >
                      {formatKrw(m.net_profit_krw)}
                    </span>
                  </div>
                </div>

                {/* Single Progress Bar */}
                {!paused && (
                  <div className="mt-4 border-t border-slate-100 pt-3.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-medium text-slate-600">
                        {goal.splitReady && (
                          <span className="mr-1.5 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
                            도메인 분리 가능
                          </span>
                        )}
                        {goal.label}
                      </span>
                      <span className="font-semibold text-slate-700 tabular-nums">{goal.pct.toFixed(0)}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full rounded-full ${goal.splitReady ? "bg-emerald-500" : "bg-slate-800"}`}
                        style={{ width: `${goal.pct}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>

              {/* Operations: deploy + service self-report */}
              <div className="mt-3.5 space-y-1.5 border-t border-slate-100 pt-3.5 text-xs">
                <div className="flex items-center justify-between gap-3">
                  <span className="shrink-0 text-slate-500">최근 배포</span>
                  {deploy.href ? (
                    <a
                      href={deploy.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={deploy.title}
                      className={`truncate text-right font-medium tabular-nums hover:underline ${
                        deploy.tone === "warn" ? "text-rose-600" : "text-slate-700"
                      }`}
                    >
                      {deploy.text}
                    </a>
                  ) : (
                    <span
                      title={deploy.title}
                      className={`truncate text-right ${deploy.tone === "warn" ? "text-rose-600" : "text-slate-500"}`}
                    >
                      {deploy.text}
                    </span>
                  )}
                </div>
                {service && (
                  <div className="flex items-center justify-between gap-3">
                    <span className="shrink-0 text-slate-500">서비스 자체 점검</span>
                    <span className="truncate text-right text-slate-700 tabular-nums">{service}</span>
                  </div>
                )}
                {proj.repo && (
                  <div className="flex items-center justify-between gap-3">
                    <span className="shrink-0 text-slate-500">저장소</span>
                    <a
                      href={`https://github.com/${proj.repo}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="truncate text-right font-mono text-[11px] text-slate-600 hover:text-slate-900"
                    >
                      {proj.repo}
                    </a>
                  </div>
                )}
              </div>

              {/* Footer: Connector status + Quick Ledger Action */}
              <div className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap items-center gap-1">
                  <StatusChip label="GA4" ok={ga4Ok} onClick={onGoSettings} />
                  <StatusChip label="GSC" ok={gscOk} onClick={onGoSettings} />
                  {proj.travelpayouts_marker && <StatusChip label="TP" ok={tpOk} onClick={onGoSettings} />}
                </div>
                <button
                  type="button"
                  onClick={() => onGoLedger(proj.id)}
                  className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-semibold text-slate-600 hover:text-slate-900"
                >
                  <Plus className="h-3 w-3" />
                  기록
                </button>
              </div>
            </article>
          );
        })}
      </section>

      {/* 3. Monthly P&L History Table */}
      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-bold text-slate-900">월별 추이</h2>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => onSelectProject("all")}
                className={`rounded px-2 py-0.5 text-xs font-medium ${
                  selectedProject === "all"
                    ? "bg-slate-900 text-white"
                    : "text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                }`}
              >
                전체
              </button>
              {data.portfolio.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onSelectProject(p.id)}
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    selectedProject === p.id
                      ? "bg-slate-900 text-white"
                      : "text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                  }`}
                >
                  {p.name.split(" ")[0]}
                </button>
              ))}
            </div>
          </div>

          <a
            href={`/api/export/pnl.csv?project=${encodeURIComponent(selectedProject)}&months=12`}
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
          >
            <Download className="h-3.5 w-3.5" />
            P&amp;L CSV
          </a>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold text-slate-500">
                <th className="py-2.5 pl-5 pr-3">월</th>
                <th className="py-2.5 px-3 text-right">방문자</th>
                <th className="py-2.5 px-3 text-right">매출</th>
                <th className="py-2.5 px-3 text-right">비용</th>
                <th className="py-2.5 pl-3 pr-5 text-right">순이익</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...data.monthly_series].reverse().map((row) => (
                <tr key={row.month} className="hover:bg-slate-50/60">
                  <td className="py-2.5 pl-5 pr-3 font-medium text-slate-700 tabular-nums">{row.month}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600 tabular-nums">
                    {formatNumber(row.users)}명
                    {!row.users_distinct && row.users > 0 && <span className="text-amber-700">*</span>}
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-900 tabular-nums">
                    {formatKrw(row.revenue_krw)}
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-500 tabular-nums">
                    {formatKrw(row.cost_krw)}
                  </td>
                  <td
                    className={`py-2.5 pl-3 pr-5 text-right font-bold tabular-nums ${
                      row.net_profit_krw > 0
                        ? "text-emerald-700"
                        : row.net_profit_krw < 0
                        ? "text-rose-600"
                        : "text-slate-900"
                    }`}
                  >
                    {formatKrw(row.net_profit_krw)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="border-t border-slate-100 px-5 py-2.5 text-[11px] text-slate-500">
          방문자는 GA4 월간 순방문자(activeUsers) 기준입니다. <span className="text-amber-700">*</span> 표시는 순방문자
          값이 없어 일별 사용자 수를 더한 값으로, 재방문자가 중복으로 셉니다.
        </p>
      </section>
    </div>
  );
}
