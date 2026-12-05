import type { PortfolioProject, TrackStation } from "../types";

export const EXIT_MULTIPLE = 30;
export const LAST_STATION = 4;

/** Continuous position along ascending thresholds (mirror of backend `_segment_progress`). */
function segmentProgress(value: number, thresholds: number[]): number {
  if (value <= 0) return 0;
  for (let i = 1; i < thresholds.length; i += 1) {
    const lo = thresholds[i - 1];
    const hi = thresholds[i];
    if (hi <= 0) continue;
    if (value < hi) return i - 1 + Math.max(0, (value - lo) / Math.max(1, hi - lo));
  }
  return thresholds.length - 1;
}

/** 0.0 ~ 4.0 track position (mirror of backend `compute_track_progress`). */
export function trackProgress(netKrw: number, mau: number, stations: TrackStation[]): number {
  const profitPos = segmentProgress(netKrw, stations.map((s) => s.profit_krw));
  const mauPos = Math.min(3, segmentProgress(mau, stations.slice(0, 4).map((s) => s.mau)));
  return Math.min(LAST_STATION, Math.max(profitPos, mauPos));
}

/** Days until monthly net reaches target at a constant monthly growth (mirror of backend). */
export function etaDays(basisNet: number, targetNet: number, cmgrPct: number | null): number | null {
  if (basisNet >= targetNet) return 0;
  if (basisNet <= 0 || cmgrPct === null || cmgrPct <= 0) return null;
  const months = Math.log(targetNet / basisNet) / Math.log(1 + cmgrPct / 100);
  return Math.round(months * 30.4);
}

export function formatEtaDays(days: number | null): string {
  if (days === null) return "도달 어려움";
  if (days <= 0) return "도착";
  if (days > 365 * 5) return "5년 이상";
  if (days < 45) return `약 ${days}일`;
  return `약 ${Math.round(days / 30.4)}개월`;
}

export function etaMonthLabel(days: number | null, from = new Date()): string {
  if (days === null || days <= 0 || days > 365 * 5) return "";
  const d = new Date(from.getTime() + days * 86_400_000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export interface Levers {
  trafficPct: number; // 방문자 증감 %
  ctrPp: number; // 제휴 클릭률 증감 %p
  epcPct: number; // 클릭당 수익 증감 %
  hours: number; // 월 투입 시간 (absolute)
}

export function baseLevers(p: PortfolioProject): Levers {
  return { trafficPct: 0, ctrPp: 0, epcPct: 0, hours: Math.round(p.track.hours_30d) };
}

export interface SimResult {
  basisNet: number;
  progress: number;
  cmgrPct: number | null;
  focusIndex: number; // station we measure (도메인 분리 or the next one if already past)
  focusEtaDays: number | null;
  exitEtaDays: number | null;
  evKrw: number;
  hoursLeverActive: boolean;
  ctrLeverActive: boolean;
}

/**
 * Revenue ≈ visitors × CTR × EPC. Levers scale the revenue part of the basis month, costs stay.
 * Growth (CMGR) is assumed proportional to founder hours (only when hours were logged).
 */
export function simulate(p: PortfolioProject, lv: Levers): SimResult {
  const t = p.track;
  const m = p.metrics;
  const stations = t.stations;
  const ctrLeverActive = m.ctr_pct > 0;
  const ctrMult = ctrLeverActive ? Math.max(0, (m.ctr_pct + lv.ctrPp) / m.ctr_pct) : 1;
  const revMult = Math.max(0, 1 + lv.trafficPct / 100) * ctrMult * Math.max(0, 1 + lv.epcPct / 100);
  const basisNet = Math.round(t.basis_revenue_krw * revMult - t.basis_cost_krw);
  const users = Math.round(m.users_30d * Math.max(0, 1 + lv.trafficPct / 100));

  const hoursLeverActive = t.hours_30d > 0 && t.cmgr_pct !== null;
  let cmgrPct = t.cmgr_pct;
  if (hoursLeverActive && cmgrPct !== null && cmgrPct > 0) {
    cmgrPct = cmgrPct * Math.min(3, Math.max(0, lv.hours / t.hours_30d));
  }

  const progress = trackProgress(basisNet, users, stations);
  const baseProgress = t.track_progress;
  const focusIndex = baseProgress >= 2 ? Math.min(LAST_STATION, Math.floor(baseProgress) + 1) : 2;
  return {
    basisNet,
    progress,
    cmgrPct,
    focusIndex,
    focusEtaDays: etaDays(basisNet, stations[focusIndex].profit_krw, cmgrPct),
    exitEtaDays: etaDays(basisNet, stations[LAST_STATION].profit_krw, cmgrPct),
    evKrw: Math.max(0, basisNet) * EXIT_MULTIPLE,
    hoursLeverActive,
    ctrLeverActive,
  };
}

export interface LeverageItem {
  key: keyof Levers;
  label: string;
  evDeltaKrw: number;
  etaSavedDays: number | null;
}

/** Rank standard nudges to show the single best place to spend the next hours. */
export function rankLeverage(p: PortfolioProject): LeverageItem[] {
  const base = baseLevers(p);
  const baseSim = simulate(p, base);
  const nudges: Array<{ key: keyof Levers; label: string; lv: Levers }> = [
    { key: "trafficPct", label: "방문자 +20%", lv: { ...base, trafficPct: 20 } },
    { key: "ctrPp", label: "제휴 클릭률 +1%p", lv: { ...base, ctrPp: 1 } },
    { key: "epcPct", label: "클릭당 수익 +20%", lv: { ...base, epcPct: 20 } },
    { key: "hours", label: "월 투입 +10시간", lv: { ...base, hours: base.hours + 10 } },
  ];
  return nudges
    .map(({ key, label, lv }) => {
      const sim = simulate(p, lv);
      const saved =
        baseSim.focusEtaDays !== null && sim.focusEtaDays !== null ? baseSim.focusEtaDays - sim.focusEtaDays : null;
      return { key, label, evDeltaKrw: sim.evKrw - baseSim.evKrw, etaSavedDays: saved };
    })
    .filter((x) => x.evDeltaKrw > 0 || (x.etaSavedDays ?? 0) > 0)
    .sort((a, b) => (b.etaSavedDays ?? 0) - (a.etaSavedDays ?? 0) || b.evDeltaKrw - a.evDeltaKrw);
}

/** Line thickness (px) from 30-day founder hours. */
export function lineWeight(hours: number): number {
  return Math.round(3 + Math.min(9, hours / 5));
}
