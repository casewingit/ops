import { useMemo, useState } from "react";
import { ArrowRight, Clock3, Compass, MousePointerClick, RotateCcw, TrendingDown, TrendingUp, X } from "lucide-react";
import type { OverviewResponse, PortfolioProject, TrackStation } from "../types";
import { formatKrw, formatKrwCompact } from "../utils/format";
import {
  LAST_STATION,
  baseLevers,
  etaMonthLabel,
  formatEtaDays,
  lineWeight,
  rankLeverage,
  simulate,
  type Levers,
} from "../utils/track";

interface Props {
  data: OverviewResponse;
  selectedProject: string;
  onSelectProject: (id: string) => void;
}

/** Station i (0..4) → horizontal % inside the track column. */
const xPct = (pos: number) => 4 + (Math.min(LAST_STATION, Math.max(0, pos)) / LAST_STATION) * 92;

function shortName(p: { name: string }) {
  return p.name.split(" ")[0];
}

/* ------------------------------------------------------------------ */
/* Inline sparkline used inside the brief sentence                     */
/* ------------------------------------------------------------------ */
function Sparkline({ values, color = "#0f172a" }: { values: number[]; color?: string }) {
  if (values.length < 2 || values.every((v) => v === 0)) return null;
  const w = 72;
  const h = 18;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = Math.max(1, max - min);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - ((v - min) / span) * (h - 2) - 1]);
  const last = pts[pts.length - 1];
  return (
    <svg
      width={w}
      height={h}
      viewBox={`0 0 ${w} ${h}`}
      className="mx-1 inline-block align-[-2px]"
      aria-label="최근 6개월 순이익 추세"
    >
      <polyline
        points={pts.map((p) => p.join(",")).join(" ")}
        fill="none"
        stroke={color}
        strokeWidth={1.6}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <circle cx={last[0]} cy={last[1]} r={2.4} fill={color} />
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* 1. 이번 달 방향 브리핑                                                */
/* ------------------------------------------------------------------ */
function DirectionBrief({ data }: { data: OverviewResponse }) {
  const s = data.summary;
  const ev = data.exit_valuation;
  const momUp = s.mom_net_delta_krw >= 0;
  const series = data.monthly_series.map((m) => m.net_profit_krw);
  const exitPct = ev.target_exit_krw > 0 ? Math.min(100, (ev.base_30x_krw / ev.target_exit_krw) * 100) : 0;
  const active = data.portfolio.filter((p) => p.status === "active");
  const atStart =
    active.length > 0 && active.every((p) => p.track.track_progress === 0 && p.track.net_30d_krw <= 0);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white px-6 py-5 shadow-xs">
      <div className="flex items-center gap-2 text-[11px] font-semibold tracking-wide text-slate-400">
        <Compass className="h-3.5 w-3.5" />
        이번 달 방향 브리핑 · {data.as_of_month}
      </div>

      <p className="font-editorial mt-2 text-[22px] leading-[1.55] text-slate-900 sm:text-[24px]">
        {data.direction_brief}
        <Sparkline values={series} color={momUp ? "#059669" : "#e11d48"} />
      </p>

      {atStart && (
        <ol className="mt-3 flex flex-wrap gap-2 text-[11px] text-slate-600">
          {["GA4·제휴 계측 연결", "상위 페이지에 첫 제휴 CTA", "주간 투입 시간 기록 (수익·비용 입력 탭)"].map(
            (step, i) => (
              <li key={step} className="rounded-full bg-slate-100 px-2.5 py-1">
                <span className="mr-1 font-bold text-slate-900">{i + 1}</span>
                {step}
              </li>
            )
          )}
        </ol>
      )}

      <div className="mt-5 grid gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200 sm:grid-cols-3">
        <div className="bg-white px-4 py-3">
          <div className="text-[11px] text-slate-500">이번 달 순이익</div>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className="text-xl font-bold tracking-tight text-slate-900 tabular-nums">
              {formatKrw(s.net_profit_krw)}
            </span>
            <span className={`text-[11px] font-semibold tabular-nums ${momUp ? "text-emerald-600" : "text-rose-600"}`}>
              {momUp ? <TrendingUp className="mr-0.5 inline h-3 w-3" /> : <TrendingDown className="mr-0.5 inline h-3 w-3" />}
              {momUp ? "+" : ""}
              {formatKrwCompact(s.mom_net_delta_krw)}
            </span>
          </div>
        </div>

        <div className="bg-white px-4 py-3">
          <div className="text-[11px] text-slate-500">시간당 순이익 (최근 30일)</div>
          {s.krw_per_hour === null ? (
            <div className="mt-0.5 text-sm font-medium text-slate-400">
              투입 시간을 기록하면 계산됩니다
            </div>
          ) : (
            <div className="mt-0.5 flex items-baseline gap-2">
              <span className="text-xl font-bold tracking-tight text-slate-900 tabular-nums">
                {formatKrw(s.krw_per_hour)}
                <span className="ml-0.5 text-xs font-medium text-slate-400">/h</span>
              </span>
              <span className="text-[11px] text-slate-400 tabular-nums">{s.hours_30d}시간 투입</span>
            </div>
          )}
        </div>

        <div className="bg-white px-4 py-3">
          <div className="flex items-baseline justify-between text-[11px] text-slate-500">
            <span>추정 엑싯가 (최근 3개월 평균 ×30)</span>
          </div>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className="text-xl font-bold tracking-tight text-slate-900 tabular-nums">
              {formatKrwCompact(ev.base_30x_krw)}
            </span>
            <span className="text-[11px] text-slate-400 tabular-nums">
              목표 {formatKrwCompact(ev.target_exit_krw)}까지 {formatKrwCompact(ev.gap_to_target_krw)}
            </span>
          </div>
          <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-slate-900" style={{ width: `${Math.max(exitPct, 1)}%` }} />
          </div>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* 2. 프로젝트 마일스톤 노선도                                            */
/* ------------------------------------------------------------------ */
function TrackRow({
  project,
  stations,
  gridRow,
  selected,
  dimmed,
  ghostProgress,
  onClick,
}: {
  project: PortfolioProject;
  stations: TrackStation[];
  gridRow: number;
  selected: boolean;
  dimmed: boolean;
  ghostProgress: number | null;
  onClick: () => void;
}) {
  const t = project.track;
  const paused = project.status !== "active";
  const color = paused ? "#94a3b8" : project.accent_color || "#2563eb";
  const weight = paused ? 2 : lineWeight(t.hours_30d);
  const pos = t.track_progress;
  const hasProjection = !paused && t.eta_days !== null && t.eta_days > 0 && pos < LAST_STATION;
  const nextPos = Math.min(LAST_STATION, Math.floor(pos) + 1);
  const x0 = xPct(0) * 10;
  const xEnd = xPct(LAST_STATION) * 10;
  const xCur = xPct(pos) * 10;
  const xNext = xPct(nextPos) * 10;
  const midY = 32;

  return (
    <button
      type="button"
      onClick={onClick}
      style={{ gridRow }}
      className={`group col-span-3 grid grid-cols-subgrid items-center rounded-xl text-left transition ${
        selected ? "bg-slate-50 ring-1 ring-slate-300" : "hover:bg-slate-50/70"
      } ${dimmed ? "opacity-45" : ""}`}
    >
      {/* Name */}
      <div className="py-4 pl-3 pr-2">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: color }} />
          <span className="text-sm font-bold text-slate-900">{shortName(project)}</span>
        </div>
        <div className="mt-0.5 pl-[18px] text-[11px] text-slate-400">
          {paused
            ? "운휴 (보류)"
            : project.health.ok === false
            ? "서버 응답 없음"
            : t.hours_30d > 0
            ? `${t.hours_30d}h/월`
            : project.domain.split(".")[0]}
        </div>
      </div>

      {/* Interactive SVG Metro Track */}
      <div className="relative h-16">
        <svg
          viewBox="0 0 1000 64"
          preserveAspectRatio="none"
          className="h-full w-full overflow-visible"
          aria-hidden="true"
        >
          {/* Base rail */}
          <line
            x1={x0}
            y1={midY}
            x2={xEnd}
            y2={midY}
            stroke="#e2e8f0"
            strokeWidth={2}
            strokeDasharray={paused ? "6 6" : undefined}
            vectorEffect="non-scaling-stroke"
          />
          {/* Subtle forecast cone + dashed projection to next station */}
          {hasProjection && (
            <>
              <polygon
                points={`${xCur},${midY} ${xNext},${midY - 10} ${xNext},${midY + 10}`}
                fill={color}
                fillOpacity={0.09}
              />
              <line
                x1={xCur}
                y1={midY}
                x2={xNext}
                y2={midY}
                stroke={color}
                strokeOpacity={0.7}
                strokeWidth={2}
                strokeDasharray="5 5"
                vectorEffect="non-scaling-stroke"
              />
            </>
          )}
          {/* Travelled line — stroke width reflects recent 30d founder hours */}
          {pos > 0 && (
            <line
              x1={x0}
              y1={midY}
              x2={xCur}
              y2={midY}
              stroke={color}
              strokeWidth={weight}
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          )}
          {/* Ghost simulation segment */}
          {ghostProgress !== null && Math.abs(ghostProgress - pos) > 0.01 && (
            <line
              x1={xCur}
              y1={midY}
              x2={xPct(ghostProgress) * 10}
              y2={midY}
              stroke={color}
              strokeWidth={3}
              strokeDasharray="3 3"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>

        {/* ETA label above forecast line */}
        {hasProjection && (
          <div
            className="pointer-events-none absolute top-1 -translate-x-1/2 whitespace-nowrap rounded bg-white/85 px-1 text-[10px] font-semibold tabular-nums"
            style={{ left: `${(xPct(pos) + xPct(nextPos)) / 2}%`, color }}
          >
            {t.eta_label}
          </div>
        )}

        {/* Station circles (HTML circles never distort across aspect ratios) */}
        {stations.map((st) => {
          const passed = pos >= st.index;
          return (
            <span
              key={st.key}
              className="pointer-events-none absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2"
              style={{
                left: `${xPct(st.index)}%`,
                borderColor: passed ? color : "#cbd5e1",
                backgroundColor: passed ? color : "#ffffff",
              }}
            />
          );
        })}

        {/* Ghost train (what-if) */}
        {ghostProgress !== null && Math.abs(ghostProgress - pos) > 0.01 && (
          <span
            className="pointer-events-none absolute top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-dashed bg-white/80 transition-all"
            style={{ left: `${xPct(ghostProgress)}%`, borderColor: color }}
            title="시뮬레이션 위치"
          />
        )}

        {/* Current train marker */}
        <span
          className="pointer-events-none absolute top-1/2 flex h-5 w-5 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-white shadow-sm ring-2 transition-all group-hover:scale-110"
          style={{ left: `${xPct(pos)}%`, ["--tw-ring-color" as string]: color }}
        >
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: color }} />
        </span>
      </div>

      {/* Where next */}
      <div className="py-3 pl-4 pr-3">
        <div className="flex items-baseline gap-1.5 text-xs">
          <ArrowRight className="h-3 w-3 shrink-0 self-center text-slate-400" />
          <span className="font-bold text-slate-900">{t.next_station_label}</span>
          <span className="text-slate-500 tabular-nums">{t.eta_label}</span>
        </div>
        <div className="mt-0.5 text-[11px] text-slate-500 tabular-nums">
          월 {formatKrwCompact(project.metrics.net_profit_krw)}
          {" · "}
          {t.krw_per_hour === null ? "시간 미기록" : `${formatKrwCompact(t.krw_per_hour)}/h`}
          {t.cmgr_pct !== null && ` · 월 성장 ${t.cmgr_pct > 0 ? "+" : ""}${t.cmgr_pct}%`}
        </div>
        <div className="mt-1 text-[11px] leading-snug text-slate-700">{t.direction_hint}</div>
      </div>
    </button>
  );
}

function MilestoneMap({
  data,
  selectedProject,
  leverId,
  ghost,
  onPick,
}: {
  data: OverviewResponse;
  selectedProject: string;
  leverId: string | null;
  ghost: { id: string; progress: number } | null;
  onPick: (id: string) => void;
}) {
  const stations = data.stations;
  const rows = [...data.portfolio].sort(
    (a, b) =>
      Number(a.status !== "active") - Number(b.status !== "active") ||
      b.track.track_progress - a.track.track_progress
  );

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-slate-900">프로젝트 마일스톤 노선도</h2>
          <p className="text-[11px] text-slate-500">
            점 = 지금 위치 · 점선 = 최근 성장 추세로 본 다음 역 도착 예상 · 선 굵기 = 최근 30일 투입 시간
          </p>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
          <MousePointerClick className="h-3.5 w-3.5" />
          노선을 누르면 레버 시뮬레이션
        </div>
      </div>

      <div className="overflow-x-auto">
        <div className="relative grid min-w-[780px] grid-cols-[150px_minmax(0,1fr)_270px] gap-y-1">
          {/* Station rails (span every row in the track column) */}
          <div className="pointer-events-none relative col-start-2" style={{ gridRow: `1 / span ${rows.length + 1}` }}>
            {stations.map((st) => (
              <div
                key={st.key}
                className={`absolute bottom-0 top-7 w-px ${st.key === "domain_split" ? "bg-amber-300" : st.key === "exit" ? "bg-slate-900/30" : "bg-slate-200"}`}
                style={{ left: `${xPct(st.index)}%` }}
              />
            ))}
          </div>

          {/* Header: station names */}
          <div className="col-start-1 row-start-1 self-end pb-1 pl-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            프로젝트
          </div>
          <div className="relative col-start-2 row-start-1 h-7">
            {stations.map((st) => (
              <div
                key={st.key}
                className={`absolute top-0 -translate-x-1/2 whitespace-nowrap text-center text-[10px] font-semibold ${
                  st.key === "domain_split" ? "text-amber-700" : st.key === "exit" ? "text-slate-900" : "text-slate-500"
                }`}
                style={{ left: `${xPct(st.index)}%` }}
              >
                {st.label}
              </div>
            ))}
          </div>
          <div className="col-start-3 row-start-1 self-end pb-1 pl-4 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            다음 역 · 지금 방향
          </div>

          {rows.map((p, idx) => (
            <TrackRow
              key={p.id}
              project={p}
              stations={p.track.stations?.length ? p.track.stations : stations}
              gridRow={idx + 2}
              selected={leverId === p.id}
              dimmed={selectedProject !== "all" && selectedProject !== p.id}
              ghostProgress={ghost && ghost.id === p.id ? ghost.progress : null}
              onClick={() => onPick(p.id)}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* 3. What-If 레버 서랍                                                  */
/* ------------------------------------------------------------------ */
function LeverSlider({
  label,
  value,
  min,
  max,
  step,
  unit,
  disabledNote,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
  disabledNote?: string;
  onChange: (v: number) => void;
}) {
  const disabled = Boolean(disabledNote);
  return (
    <label className={`block ${disabled ? "opacity-50" : ""}`}>
      <div className="flex items-baseline justify-between text-xs">
        <span className="font-semibold text-slate-700">{label}</span>
        <span className="font-bold text-slate-900 tabular-nums">
          {unit === "h" ? value : `${value > 0 ? "+" : ""}${value}`}
          {unit === "h" ? "시간/월" : unit}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1.5 w-full accent-slate-900"
      />
      {disabledNote && <div className="text-[10px] text-slate-400">{disabledNote}</div>}
    </label>
  );
}

function EtaCompare({ title, before, after }: { title: string; before: number | null; after: number | null }) {
  const saved = before !== null && after !== null ? before - after : null;
  return (
    <div className="rounded-xl bg-white px-3.5 py-3 ring-1 ring-slate-200">
      <div className="text-[11px] text-slate-500">{title}</div>
      <div className="mt-1 flex flex-wrap items-baseline gap-x-2 text-sm tabular-nums">
        <span className="text-slate-400 line-through decoration-slate-300">
          {formatEtaDays(before)}
        </span>
        <ArrowRight className="h-3 w-3 self-center text-slate-400" />
        <span className="font-bold text-slate-900">{formatEtaDays(after)}</span>
        {etaMonthLabel(after) && <span className="text-[11px] text-slate-400">({etaMonthLabel(after)})</span>}
      </div>
      {saved !== null && saved !== 0 && (
        <div className={`mt-0.5 text-[11px] font-semibold ${saved > 0 ? "text-emerald-600" : "text-rose-600"}`}>
          {saved > 0 ? `${saved}일 당겨짐` : `${-saved}일 늦어짐`}
        </div>
      )}
      {before === null && after !== null && (
        <div className="mt-0.5 text-[11px] font-semibold text-emerald-600">도달 경로가 생김</div>
      )}
    </div>
  );
}

function LeverDrawer({
  project,
  levers,
  onChange,
  onClose,
}: {
  project: PortfolioProject;
  levers: Levers;
  onChange: (lv: Levers) => void;
  onClose: () => void;
}) {
  const base = useMemo(() => simulate(project, baseLevers(project)), [project]);
  const sim = simulate(project, levers);
  const ranking = useMemo(() => rankLeverage(project), [project]);
  const t = project.track;
  const focusLabel = t.stations[sim.focusIndex]?.label ?? "다음 역";
  const evDelta = sim.evKrw - base.evKrw;
  const netDelta = sim.basisNet - base.basisNet;
  const best = ranking[0];

  return (
    <section className="rounded-2xl border border-slate-300 bg-slate-50 p-5 shadow-xs">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: project.accent_color }} />
            {shortName(project)} · 레버 시뮬레이션
          </h3>
          <p className="text-[11px] text-slate-500">
            매출 ≈ 방문자 × 제휴 클릭률 × 클릭당 수익. 성장률은 투입 시간에 비례한다고 가정합니다.
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onChange(baseLevers(project))}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-slate-600 hover:bg-white"
          >
            <RotateCcw className="h-3 w-3" />
            초기화
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-500 hover:bg-white"
            aria-label="닫기"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="mt-4 grid gap-5 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-5">
          <LeverSlider
            label="방문자"
            value={levers.trafficPct}
            min={-50}
            max={200}
            step={5}
            unit="%"
            onChange={(v) => onChange({ ...levers, trafficPct: v })}
          />
          <LeverSlider
            label="제휴 클릭률"
            value={levers.ctrPp}
            min={-5}
            max={10}
            step={0.5}
            unit="%p"
            disabledNote={sim.ctrLeverActive ? undefined : "클릭 데이터가 쌓이면 활성화됩니다"}
            onChange={(v) => onChange({ ...levers, ctrPp: v })}
          />
          <LeverSlider
            label="클릭당 수익 (고단가 제휴)"
            value={levers.epcPct}
            min={-50}
            max={200}
            step={5}
            unit="%"
            onChange={(v) => onChange({ ...levers, epcPct: v })}
          />
          <LeverSlider
            label="월 투입 시간"
            value={levers.hours}
            min={0}
            max={Math.max(80, Math.round(t.hours_30d * 3))}
            step={1}
            unit="h"
            disabledNote={
              sim.hoursLeverActive
                ? undefined
                : t.hours_30d <= 0
                ? "투입 시간을 기록하면 활성화됩니다"
                : "성장 추세 데이터가 쌓이면 활성화됩니다"
            }
            onChange={(v) => onChange({ ...levers, hours: v })}
          />
        </div>

        <div className="space-y-3 lg:col-span-7">
          <div className="grid gap-3 sm:grid-cols-2">
            <EtaCompare title={`${focusLabel}역 도착`} before={base.focusEtaDays} after={sim.focusEtaDays} />
            <EtaCompare title="엑싯역 도착" before={base.exitEtaDays} after={sim.exitEtaDays} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl bg-white px-3.5 py-3 ring-1 ring-slate-200">
              <div className="text-[11px] text-slate-500">월 순이익 (기준 월)</div>
              <div className="mt-1 text-sm font-bold text-slate-900 tabular-nums">
                {formatKrw(sim.basisNet)}
                {netDelta !== 0 && (
                  <span className={`ml-2 text-[11px] ${netDelta > 0 ? "text-emerald-600" : "text-rose-600"}`}>
                    {netDelta > 0 ? "+" : ""}
                    {formatKrwCompact(netDelta)}
                  </span>
                )}
              </div>
            </div>
            <div className="rounded-xl bg-white px-3.5 py-3 ring-1 ring-slate-200">
              <div className="text-[11px] text-slate-500">추정 엑싯가 (×30)</div>
              <div className="mt-1 text-sm font-bold text-slate-900 tabular-nums">
                {formatKrwCompact(sim.evKrw)}
                {evDelta !== 0 && (
                  <span className={`ml-2 text-[11px] ${evDelta > 0 ? "text-emerald-600" : "text-rose-600"}`}>
                    {evDelta > 0 ? "+" : ""}
                    {formatKrwCompact(evDelta)}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="rounded-xl bg-slate-900 px-4 py-3 text-white">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-300">
              <Clock3 className="h-3.5 w-3.5" />
              다음 시간을 쓸 곳
            </div>
            {best ? (
              <>
                <div className="mt-1 text-sm font-bold">
                  {best.label}
                  <span className="ml-2 font-medium text-slate-300">
                    {best.etaSavedDays ? `${focusLabel}역 ${best.etaSavedDays}일 단축` : ""}
                    {best.etaSavedDays && best.evDeltaKrw > 0 ? " · " : ""}
                    {best.evDeltaKrw > 0 ? `엑싯가 +${formatKrwCompact(best.evDeltaKrw)}` : ""}
                  </span>
                </div>
                {ranking.length > 1 && (
                  <div className="mt-1 text-[11px] text-slate-400">
                    그다음:{" "}
                    {ranking
                      .slice(1, 3)
                      .map((r) =>
                        r.etaSavedDays ? `${r.label} (${r.etaSavedDays}일)` : `${r.label} (+${formatKrwCompact(r.evDeltaKrw)})`
                      )
                      .join(" · ")}
                  </div>
                )}
              </>
            ) : (
              <div className="mt-1 text-sm text-slate-300">
                아직 계산할 수익 데이터가 없습니다. 지금 방향: {t.direction_hint}
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Overview = 방향 브리핑 + 노선도 + 레버                                  */
/* ------------------------------------------------------------------ */
export function OverviewTab({ data, selectedProject, onSelectProject }: Props) {
  const [leverId, setLeverId] = useState<string | null>(null);
  const [levers, setLevers] = useState<Levers | null>(null);

  const leverProject = data.portfolio.find((p) => p.id === leverId) || null;
  const activeLevers = leverProject ? levers ?? baseLevers(leverProject) : null;
  const ghost =
    leverProject && activeLevers ? { id: leverProject.id, progress: simulate(leverProject, activeLevers).progress } : null;

  const pick = (id: string) => {
    if (leverId === id) {
      setLeverId(null);
      setLevers(null);
      return;
    }
    const p = data.portfolio.find((x) => x.id === id);
    setLeverId(id);
    setLevers(p ? baseLevers(p) : null);
  };

  return (
    <div className="space-y-4">
      <DirectionBrief data={data} />
      <MilestoneMap data={data} selectedProject={selectedProject} leverId={leverId} ghost={ghost} onPick={pick} />
      {leverProject && activeLevers && (
        <LeverDrawer
          project={leverProject}
          levers={activeLevers}
          onChange={setLevers}
          onClose={() => {
            setLeverId(null);
            setLevers(null);
          }}
        />
      )}
      {selectedProject !== "all" && (
        <div className="text-right">
          <button
            type="button"
            onClick={() => onSelectProject("all")}
            className="text-xs font-semibold text-slate-500 hover:text-slate-900 hover:underline"
          >
            전체 프로젝트 보기
          </button>
        </div>
      )}
    </div>
  );
}
