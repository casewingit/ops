import { useState, type FormEvent } from "react";
import { Clock3, Download, PlusCircle, Trash2, Upload } from "lucide-react";
import type { CostEntry, Project, RevenueEntry, RevenueStatus, TimeEntry } from "../types";
import { api } from "../utils/api";
import { CATEGORY_LABELS, CHANNEL_LABELS, formatKrw, formatNumber, todayIso } from "../utils/format";

interface Props {
  projects: Project[];
  selectedProject: string;
  revenues: RevenueEntry[];
  costs: CostEntry[];
  timeEntries: TimeEntry[];
  onChanged: () => Promise<void>;
}

export function LedgerTab({ projects, selectedProject, revenues, costs, timeEntries, onChanged }: Props) {
  const defaultProj = selectedProject !== "all" ? selectedProject : projects[0]?.id || "trip";

  // Revenue form state
  const [revDate, setRevDate] = useState(todayIso);
  const [revProject, setRevProject] = useState(defaultProj);
  const [revChannel, setRevChannel] = useState("coupang");
  const [revSubId, setRevSubId] = useState("");
  const [revCurrency, setRevCurrency] = useState("KRW");
  const [revAmount, setRevAmount] = useState("");
  const [revFx, setRevFx] = useState("1");
  const [revClicks, setRevClicks] = useState("0");
  const [revConversions, setRevConversions] = useState("0");
  const [revStatus, setRevStatus] = useState<RevenueStatus>("confirmed");
  const [revMemo, setRevMemo] = useState("");

  // Cost form state
  const [costDate, setCostDate] = useState(todayIso);
  const [costProject, setCostProject] = useState("shared");
  const [costCategory, setCostCategory] = useState("api");
  const [costVendor, setCostVendor] = useState("");
  const [costAmount, setCostAmount] = useState("");
  const [costRecurring, setCostRecurring] = useState(true);
  const [costMemo, setCostMemo] = useState("");

  // CSV upload state
  const [csvProject, setCsvProject] = useState(defaultProj);
  const [csvChannel, setCsvChannel] = useState("coupang");
  const [csvFile, setCsvFile] = useState<File | null>(null);

  // Weekly founder time log state
  const [timeDate, setTimeDate] = useState(todayIso);
  const [timeProject, setTimeProject] = useState(defaultProj);
  const [timeHours, setTimeHours] = useState("5");
  const [timeNote, setTimeNote] = useState("");

  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleAddRevenue = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    const amountNum = Number(revAmount);
    if (!Number.isFinite(amountNum) || amountNum < 0) {
      setError("유효한 수익 금액을 입력하세요.");
      return;
    }
    setBusy(true);
    try {
      await api.addRevenue({
        date: revDate,
        project_id: revProject,
        channel: revChannel,
        sub_id: revSubId.trim(),
        currency: revCurrency,
        amount_original: amountNum,
        fx_rate_krw: revCurrency === "KRW" ? 1 : Number(revFx) || 1400,
        clicks: Number(revClicks) || 0,
        conversions: Number(revConversions) || 0,
        status: revStatus,
        memo: revMemo.trim(),
      });
      setRevAmount("");
      setRevSubId("");
      setRevMemo("");
      setFeedback("수익 항목을 등록했습니다.");
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "수익 등록 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleAddCost = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    const amountNum = Math.round(Number(costAmount));
    if (!costVendor.trim() || !Number.isFinite(amountNum) || amountNum < 0) {
      setError("지출처와 금액을 확인하세요.");
      return;
    }
    setBusy(true);
    try {
      await api.addCost({
        date: costDate,
        project_id: costProject,
        category: costCategory,
        vendor: costVendor.trim(),
        amount_krw: amountNum,
        is_recurring: costRecurring,
        memo: costMemo.trim(),
      });
      setCostVendor("");
      setCostAmount("");
      setCostMemo("");
      setFeedback("비용 항목을 등록했습니다.");
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "비용 등록 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleImportCsv = async (e: FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setError(null);
    setFeedback(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", csvFile);
      form.append("project_id", csvProject);
      form.append("channel", csvChannel);
      form.append("currency", "KRW");
      form.append("fx_rate_krw", "1");
      const res = await api.importCsv(form);
      setCsvFile(null);
      setFeedback(
        `CSV 반영 완료: 신규 ${res.inserted}건, 갱신(중복 제거) ${res.updated}건, 스킵 ${res.skipped_rows}건`
      );
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV 업로드 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteRevenue = async (id: number) => {
    setBusy(true);
    try {
      await api.deleteRevenue(id);
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteCost = async (id: number) => {
    setBusy(true);
    try {
      await api.deleteCost(id);
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  const handleAddTime = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    const hoursNum = Number(timeHours);
    if (!Number.isFinite(hoursNum) || hoursNum <= 0 || hoursNum > 168) {
      setError("투입 시간은 0보다 크고 168 이하로 입력하세요.");
      return;
    }
    setBusy(true);
    try {
      await api.addTime({
        date: timeDate,
        project_id: timeProject,
        hours: hoursNum,
        note: timeNote.trim(),
      });
      setTimeNote("");
      setFeedback("투입 시간을 기록했습니다. 노선도의 ₩/시간과 선 굵기에 반영됩니다.");
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "투입 시간 기록 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteTime = async (id: number) => {
    setBusy(true);
    try {
      await api.deleteTime(id);
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-slate-900">수익 · 비용 원장 (P&L Ledger)</h2>
          <p className="text-xs text-slate-500">
            쿠팡 파트너스 CSV 업로드, 수동 수익/비용 입력 및 엑싯 실사용 월별 손익표(CSV) 내보내기
          </p>
        </div>
        <a
          href={`/api/export/pnl.csv?project=${encodeURIComponent(selectedProject)}&months=12`}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 shadow-xs transition hover:bg-slate-50"
        >
          <Download className="h-3.5 w-3.5" />
          엑싯용 12개월 P&L CSV 다운로드 ({selectedProject})
        </a>
      </div>

      {feedback && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800">
          {feedback}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}

      {/* Forms Grid */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* 1. Manual Revenue Form */}
        <form onSubmit={handleAddRevenue} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <PlusCircle className="h-4 w-4 text-sky-600" />
            수익 등록
          </h3>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="date"
              value={revDate}
              onChange={(e) => setRevDate(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              required
            />
            <select
              value={revProject}
              onChange={(e) => setRevProject(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              {projects.filter((p) => p.status !== "archived").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name.split(" ")[0]}
                </option>
              ))}
            </select>
            <select
              value={revChannel}
              onChange={(e) => setRevChannel(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              {Object.entries(CHANNEL_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <select
              value={revStatus}
              onChange={(e) => setRevStatus(e.target.value as RevenueStatus)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              <option value="confirmed">확정</option>
              <option value="estimated">예상(대기)</option>
              <option value="paid">지급 완료</option>
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <select
              value={revCurrency}
              onChange={(e) => {
                setRevCurrency(e.target.value);
                setRevFx(e.target.value === "USD" ? "1400" : e.target.value === "EUR" ? "1500" : "1");
              }}
              className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            >
              <option value="KRW">KRW</option>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
            </select>
            <input
              type="number"
              step="any"
              placeholder="금액"
              value={revAmount}
              onChange={(e) => setRevAmount(e.target.value)}
              className="col-span-2 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              required
            />
          </div>
          {revCurrency !== "KRW" && (
            <input
              type="number"
              step="any"
              placeholder="적용 환율 (KRW)"
              value={revFx}
              onChange={(e) => setRevFx(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            />
          )}
          <div className="grid grid-cols-3 gap-2">
            <input
              type="text"
              placeholder="Sub-ID (예: jp-tokyo)"
              value={revSubId}
              onChange={(e) => setRevSubId(e.target.value)}
              className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="클릭수"
              value={revClicks}
              onChange={(e) => setRevClicks(e.target.value)}
              className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
            <input
              type="number"
              placeholder="전환수"
              value={revConversions}
              onChange={(e) => setRevConversions(e.target.value)}
              className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </div>
          <input
            type="text"
            placeholder="메모 (선택)"
            value={revMemo}
            onChange={(e) => setRevMemo(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-sky-600 py-2 text-xs font-semibold text-white transition hover:bg-sky-700 disabled:opacity-60"
          >
            수익 저장
          </button>
        </form>

        {/* 2. Coupang / Affiliate CSV Upload */}
        <form onSubmit={handleImportCsv} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <Upload className="h-4 w-4 text-emerald-600" />
            쿠팡 파트너스 · 제휴 CSV 업로드
          </h3>
          <p className="text-xs text-slate-500">
            쿠팡 파트너스 정산 CSV(UTF-8/CP949)를 올리면 날짜·수익·클릭·Sub-ID를 자동 인식하며 중복 행은 자동 병합됩니다.
          </p>
          <div className="grid grid-cols-2 gap-2">
            <select
              value={csvProject}
              onChange={(e) => setCsvProject(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              {projects.filter((p) => p.status !== "archived").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name.split(" ")[0]}
                </option>
              ))}
            </select>
            <select
              value={csvChannel}
              onChange={(e) => setCsvChannel(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              <option value="coupang">쿠팡 파트너스</option>
              <option value="travelpayouts">Travelpayouts</option>
              <option value="adsense">AdSense</option>
              <option value="insurance">여행자보험</option>
            </select>
          </div>
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-200 bg-slate-50 px-3 py-5 text-center transition hover:border-emerald-400">
            <Upload className="h-5 w-5 text-slate-400" />
            <span className="mt-1.5 text-xs font-semibold text-slate-700">
              {csvFile ? csvFile.name : "CSV 파일 선택 (최대 2MB)"}
            </span>
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
            />
          </label>
          <button
            type="submit"
            disabled={busy || !csvFile}
            className="w-full rounded-lg bg-emerald-600 py-2 text-xs font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
          >
            CSV 일괄 반영
          </button>
        </form>

        {/* 3. Cost Entry Form */}
        <form onSubmit={handleAddCost} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <PlusCircle className="h-4 w-4 text-rose-500" />
            고정비 · 변동비 등록
          </h3>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="date"
              value={costDate}
              onChange={(e) => setCostDate(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              required
            />
            <select
              value={costProject}
              onChange={(e) => setCostProject(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              <option value="shared">공통(스튜디오)</option>
              {projects.filter((p) => p.status !== "archived").map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name.split(" ")[0]}
                </option>
              ))}
            </select>
            <select
              value={costCategory}
              onChange={(e) => setCostCategory(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            >
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <input
              type="number"
              placeholder="금액 (KRW)"
              value={costAmount}
              onChange={(e) => setCostAmount(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              required
            />
          </div>
          <input
            type="text"
            placeholder="지출처 (예: Open-Meteo, 도메인 갱신)"
            value={costVendor}
            onChange={(e) => setCostVendor(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            required
          />
          <input
            type="text"
            placeholder="메모 (선택)"
            value={costMemo}
            onChange={(e) => setCostMemo(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={costRecurring}
              onChange={(e) => setCostRecurring(e.target.checked)}
              className="rounded border-slate-300"
            />
            정기 고정비 항목
          </label>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-slate-900 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
          >
            비용 저장
          </button>
        </form>
      </div>

      {/* Weekly Time Log (30s quick entry) */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Clock3 className="h-4 w-4 text-indigo-600" />
              주간 투입 시간 기록 (30초)
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              주 1회 대략적인 투입 시간만 남겨도 프로젝트별 시간당 순이익(₩/h)과 노선 굵기가 자동 계산됩니다.
            </p>
          </div>
          <div className="flex items-center gap-1">
            {[2, 5, 10, 15].map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setTimeHours(String(preset))}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                  Number(timeHours) === preset
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {preset}h
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleAddTime} className="mt-3 grid gap-2 sm:grid-cols-12">
          <input
            type="date"
            value={timeDate}
            onChange={(e) => setTimeDate(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs sm:col-span-2"
            required
          />
          <select
            value={timeProject}
            onChange={(e) => setTimeProject(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs sm:col-span-2"
          >
            {projects.filter((p) => p.status !== "archived").map((p) => (
              <option key={p.id} value={p.id}>
                {p.name.split(" ")[0]}
              </option>
            ))}
          </select>
          <input
            type="number"
            step="0.5"
            min="0.5"
            max="168"
            placeholder="시간 (예: 6)"
            value={timeHours}
            onChange={(e) => setTimeHours(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs sm:col-span-2"
            required
          />
          <input
            type="text"
            placeholder="무엇을 했나요? (예: 도쿄 숙소 페이지 + 제휴 CTA 배치)"
            value={timeNote}
            onChange={(e) => setTimeNote(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs sm:col-span-4"
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60 sm:col-span-2"
          >
            시간 저장
          </button>
        </form>

        {timeEntries.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
            {timeEntries.slice(0, 12).map((t) => (
              <div
                key={t.id}
                className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-[11px] text-slate-700"
              >
                <span className="tabular-nums text-slate-400">{t.date}</span>
                <strong className="text-slate-900">{t.project_id}</strong>
                <span className="font-bold text-indigo-700 tabular-nums">{t.hours}h</span>
                {t.note && <span className="max-w-[180px] truncate text-slate-500">{t.note}</span>}
                <button
                  type="button"
                  onClick={() => handleDeleteTime(t.id)}
                  className="text-slate-400 hover:text-rose-600"
                  title="삭제"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Tables */}
      <div className="grid gap-6 xl:grid-cols-12">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs xl:col-span-7">
          <h3 className="text-sm font-bold text-slate-900">최근 수익 내역 ({revenues.length})</h3>
          {revenues.length === 0 ? (
            <p className="mt-4 rounded-xl bg-slate-50 p-6 text-center text-xs text-slate-500">
              등록된 수익 내역이 없습니다.
            </p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-2 font-semibold">날짜</th>
                    <th className="py-2 px-2 font-semibold">프로젝트</th>
                    <th className="py-2 px-2 font-semibold">채널 / Sub-ID</th>
                    <th className="py-2 px-2 text-right font-semibold">금액(KRW)</th>
                    <th className="py-2 px-2 text-right font-semibold">클릭/전환</th>
                    <th className="py-2 px-2 font-semibold">상태</th>
                    <th className="py-2 pl-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {revenues.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/70">
                      <td className="py-2 pr-2 tabular-nums text-slate-600">{r.date}</td>
                      <td className="py-2 px-2 font-medium text-slate-800">{r.project_id}</td>
                      <td className="py-2 px-2">
                        <span className="font-semibold text-slate-900">{CHANNEL_LABELS[r.channel] || r.channel}</span>
                        {r.sub_id && <span className="ml-1.5 text-[11px] text-slate-500">#{r.sub_id}</span>}
                      </td>
                      <td className="py-2 px-2 text-right font-bold text-emerald-700 tabular-nums">
                        {formatKrw(r.amount_krw)}
                      </td>
                      <td className="py-2 px-2 text-right text-slate-600 tabular-nums">
                        {formatNumber(r.clicks)} / {formatNumber(r.conversions)}
                      </td>
                      <td className="py-2 px-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            r.status === "paid"
                              ? "bg-emerald-50 text-emerald-700"
                              : r.status === "confirmed"
                              ? "bg-sky-50 text-sky-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {r.status === "paid" ? "지급" : r.status === "confirmed" ? "확정" : "예상"}
                        </span>
                      </td>
                      <td className="py-2 pl-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteRevenue(r.id)}
                          className="text-slate-400 hover:text-rose-600"
                          title="삭제"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs xl:col-span-5">
          <h3 className="text-sm font-bold text-slate-900">최근 비용 내역 ({costs.length})</h3>
          {costs.length === 0 ? (
            <p className="mt-4 rounded-xl bg-slate-50 p-6 text-center text-xs text-slate-500">
              등록된 비용 내역이 없습니다.
            </p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-2 font-semibold">날짜</th>
                    <th className="py-2 px-2 font-semibold">귀속</th>
                    <th className="py-2 px-2 font-semibold">항목</th>
                    <th className="py-2 px-2 text-right font-semibold">금액</th>
                    <th className="py-2 pl-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {costs.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50/70">
                      <td className="py-2 pr-2 tabular-nums text-slate-600">{c.date}</td>
                      <td className="py-2 px-2 font-medium text-slate-700">
                        {c.project_id === "shared" ? "공통" : c.project_id}
                      </td>
                      <td className="py-2 px-2">
                        <div className="font-semibold text-slate-900">{c.vendor}</div>
                        <div className="text-[11px] text-slate-500">
                          {CATEGORY_LABELS[c.category] || c.category}
                          {c.is_recurring ? " · 정기" : ""}
                        </div>
                      </td>
                      <td className="py-2 px-2 text-right font-bold text-rose-600 tabular-nums">
                        -{formatKrw(c.amount_krw)}
                      </td>
                      <td className="py-2 pl-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteCost(c.id)}
                          className="text-slate-400 hover:text-rose-600"
                          title="삭제"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
