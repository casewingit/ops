import { useState, type FormEvent } from "react";
import { CheckCircle2, FolderPlus, Plug, RefreshCw, Save, XCircle } from "lucide-react";
import type { ConnectorStatus, DeployMode, Project, ProjectStatus, StageTargets, SyncConnectorId, SyncRun } from "../types";
import { api } from "../utils/api";
import { formatTimestampKst } from "../utils/format";

interface Props {
  projects: Project[];
  connectors: ConnectorStatus[];
  recentSyncs: SyncRun[];
  onRefresh: () => Promise<void>;
}

const DEFAULT_TARGETS: StageTargets = {
  short_mau: 5000,
  short_profit_krw: 300000,
  domain_split_mau: 10000,
  domain_split_profit_krw: 500000,
  long_mau: 50000,
  long_profit_krw: 3000000,
  target_exit_krw: 100_000_000,
};

function ProjectEditorCard({ project, onSaved }: { project: Project; onSaved: () => Promise<void> }) {
  const [status, setStatus] = useState<ProjectStatus>(project.status);
  const [domain, setDomain] = useState(project.domain);
  const [healthUrl, setHealthUrl] = useState(project.health_url);
  const [ga4Id, setGa4Id] = useState(project.ga4_property_id);
  const [gscUrl, setGscUrl] = useState(project.gsc_site_url);
  const [tpMarker, setTpMarker] = useState(project.travelpayouts_marker);
  const [repo, setRepo] = useState(project.repo);
  const [deployMode, setDeployMode] = useState<DeployMode>(project.deploy_mode);
  const [targets, setTargets] = useState<StageTargets>(project.stage_targets);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState(false);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(false);
    try {
      await api.updateProject(project.id, {
        status,
        domain: domain.trim(),
        health_url: healthUrl.trim(),
        ga4_property_id: ga4Id.trim(),
        gsc_site_url: gscUrl.trim(),
        travelpayouts_marker: tpMarker.trim(),
        repo: repo.trim(),
        deploy_mode: deployMode,
        stage_targets: targets,
      });
      setSavedMsg(true);
      await onSaved();
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full" style={{ backgroundColor: project.accent_color }} />
          <h4 className="text-sm font-bold text-slate-900">{project.name}</h4>
          <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">{project.id}</code>
        </div>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value as ProjectStatus)}
          className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold"
        >
          <option value="active">운영 중 (Active)</option>
          <option value="paused">보류 (Paused)</option>
          <option value="archived">제외 (현황·동기화에서 숨김)</option>
        </select>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 text-xs">
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">도메인</span>
          <input
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">헬스체크 URL</span>
          <input
            value={healthUrl}
            onChange={(e) => setHealthUrl(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">GA4 속성 ID (숫자)</span>
          <input
            placeholder="예: 456789012"
            value={ga4Id}
            onChange={(e) => setGa4Id(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">GSC 속성 URL</span>
          <input
            placeholder="sc-domain:wingcraft.co"
            value={gscUrl}
            onChange={(e) => setGscUrl(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">Travelpayouts 마커</span>
          <input
            placeholder="예: 815074"
            value={tpMarker}
            onChange={(e) => setTpMarker(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">GitHub 저장소</span>
          <input
            placeholder="wingcraft-co/이름"
            value={repo}
            onChange={(e) => setRepo(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-semibold text-slate-500">배포 방식</span>
          <select
            value={deployMode}
            onChange={(e) => setDeployMode(e.target.value as DeployMode)}
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5"
          >
            <option value="home-deployer">home-deployer 자동 배포</option>
            <option value="manual">수동 배포</option>
            <option value="">미지정</option>
          </select>
        </label>
      </div>

      {/* Stage-Gate Target Editor */}
      <div className="rounded-xl bg-slate-50 p-3.5">
        <div className="mb-2 text-[11px] font-bold text-slate-600">
          단기 · 도메인 분리 · 장기 목표 기준 (MAU / 월 순이익 원)
        </div>
        <div className="grid gap-2 sm:grid-cols-3 text-xs">
          <div className="space-y-1.5 rounded-lg bg-white p-2.5 border border-slate-200">
            <div className="text-[11px] font-semibold text-slate-600">단기 목표</div>
            <input
              type="number"
              value={targets.short_mau}
              onChange={(e) => setTargets({ ...targets, short_mau: Number(e.target.value) || 0 })}
              className="w-full rounded border border-slate-200 px-2 py-1"
              title="단기 MAU"
            />
            <input
              type="number"
              value={targets.short_profit_krw}
              onChange={(e) => setTargets({ ...targets, short_profit_krw: Number(e.target.value) || 0 })}
              className="w-full rounded border border-slate-200 px-2 py-1"
              title="단기 월 순이익(원)"
            />
          </div>
          <div className="space-y-1.5 rounded-lg bg-amber-50/70 p-2.5 border border-amber-200">
            <div className="text-[11px] font-semibold text-amber-800">도메인 분리 Gate</div>
            <input
              type="number"
              value={targets.domain_split_mau}
              onChange={(e) => setTargets({ ...targets, domain_split_mau: Number(e.target.value) || 0 })}
              className="w-full rounded border border-amber-200 bg-white px-2 py-1"
              title="도메인 분리 MAU"
            />
            <input
              type="number"
              value={targets.domain_split_profit_krw}
              onChange={(e) => setTargets({ ...targets, domain_split_profit_krw: Number(e.target.value) || 0 })}
              className="w-full rounded border border-amber-200 bg-white px-2 py-1"
              title="도메인 분리 월 순이익(원)"
            />
          </div>
          <div className="space-y-1.5 rounded-lg bg-white p-2.5 border border-slate-200">
            <div className="text-[11px] font-semibold text-slate-600">장기 · 목표 엑싯</div>
            <input
              type="number"
              value={targets.long_mau}
              onChange={(e) => setTargets({ ...targets, long_mau: Number(e.target.value) || 0 })}
              className="w-full rounded border border-slate-200 px-2 py-1"
              title="장기 MAU"
            />
            <input
              type="number"
              value={targets.long_profit_krw}
              onChange={(e) => setTargets({ ...targets, long_profit_krw: Number(e.target.value) || 0 })}
              className="w-full rounded border border-slate-200 px-2 py-1"
              title="장기 월 순이익(원)"
            />
            <input
              type="number"
              value={targets.target_exit_krw}
              onChange={(e) => setTargets({ ...targets, target_exit_krw: Number(e.target.value) || 0 })}
              className="w-full rounded border border-slate-200 px-2 py-1"
              title="목표 엑싯가(원)"
              placeholder="목표 엑싯가(원)"
            />
          </div>
        </div>
      </div>

      <div className="flex items-center justify-end gap-2">
        {savedMsg && <span className="text-xs font-medium text-emerald-700">저장되었습니다.</span>}
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? "저장 중..." : "설정 저장"}
        </button>
      </div>
    </form>
  );
}

export function SettingsTab({ projects, connectors, recentSyncs, onRefresh }: Props) {
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [newId, setNewId] = useState("");
  const [newName, setNewName] = useState("");
  const [newTagline, setNewTagline] = useState("");
  const [newDomain, setNewDomain] = useState("");
  const [newColor, setNewColor] = useState("#7c3aed");
  const [err, setErr] = useState<string | null>(null);

  const runSingleSync = async (id: SyncConnectorId) => {
    setSyncingId(id);
    try {
      await api.sync([id]);
      await onRefresh();
    } finally {
      setSyncingId(null);
    }
  };

  const handleAddProject = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      const domain = newDomain.trim();
      await api.createProject({
        id: newId.trim().toLowerCase(),
        name: newName.trim(),
        tagline: newTagline.trim(),
        domain,
        health_url: domain ? `https://${domain}/api/health` : "",
        status: "active",
        accent_color: newColor,
        ga4_property_id: "",
        gsc_site_url: domain.endsWith("wingcraft.co") ? "sc-domain:wingcraft.co" : "",
        travelpayouts_marker: "",
        stage_targets: DEFAULT_TARGETS,
      });
      setNewId("");
      setNewName("");
      setNewTagline("");
      setNewDomain("");
      await onRefresh();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "프로젝트 추가 실패");
    }
  };

  return (
    <div className="space-y-6">
      {/* Connectors */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
          <Plug className="h-4 w-4 text-sky-600" />
          외부 데이터 커넥터 상태 (매일 오전 07:00 KST 자동 동기화)
        </h2>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {connectors.map((c) => {
            const runnable = ["health", "deploys", "travelpayouts", "ga4", "gsc"].includes(c.id);
            return (
              <div key={c.id} className="flex flex-col justify-between rounded-xl border border-slate-200 p-4">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">{c.name}</span>
                    {c.configured ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3 w-3" /> 연결됨
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                        <XCircle className="h-3 w-3" /> 설정 필요
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs text-slate-500">{c.description}</p>
                  {c.missing_hint && (
                    <p className="mt-1.5 text-[11px] font-medium text-amber-700">필요 설정: {c.missing_hint}</p>
                  )}
                </div>

                {runnable && (
                  <div className="mt-3 flex justify-end">
                    <button
                      type="button"
                      disabled={syncingId === c.id}
                      onClick={() => runSingleSync(c.id as SyncConnectorId)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${syncingId === c.id ? "animate-spin" : ""}`} />
                      지금 실행
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* Project Manager */}
      <section className="space-y-4">
        <h2 className="text-sm font-bold text-slate-900">등록된 프로젝트 및 목표치 관리</h2>
        {projects.map((p) => (
          <ProjectEditorCard key={p.id} project={p} onSaved={onRefresh} />
        ))}

        {/* Add New Project */}
        <form onSubmit={handleAddProject} className="rounded-2xl border border-dashed border-slate-300 bg-white p-5 space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <FolderPlus className="h-4 w-4 text-indigo-600" />
            새 프로젝트 추가 (2호 · 3호 프로젝트 확장)
          </h3>
          {err && <div className="text-xs font-medium text-rose-600">{err}</div>}
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5 text-xs">
            <input
              placeholder="ID (소문자, 예: staywiki)"
              value={newId}
              onChange={(e) => setNewId(e.target.value)}
              pattern="^[a-z0-9][a-z0-9-]*$"
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
              required
            />
            <input
              placeholder="프로젝트 이름"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
              required
            />
            <input
              placeholder="도메인 (예: stay.wingcraft.co)"
              value={newDomain}
              onChange={(e) => setNewDomain(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
            />
            <input
              placeholder="한 줄 설명"
              value={newTagline}
              onChange={(e) => setNewTagline(e.target.value)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
            />
            <div className="flex items-center gap-2">
              <input
                type="color"
                value={newColor}
                onChange={(e) => setNewColor(e.target.value)}
                className="h-8 w-10 cursor-pointer rounded border border-slate-200"
              />
              <button
                type="submit"
                className="flex-1 rounded-lg bg-indigo-600 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                추가
              </button>
            </div>
          </div>
        </form>
      </section>

      {/* Recent Sync Logs */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-bold text-slate-900">최근 동기화 로그</h3>
        {recentSyncs.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">아직 동기화 실행 이력이 없습니다.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-2 font-semibold">시각 (KST)</th>
                  <th className="py-2 px-2 font-semibold">커넥터</th>
                  <th className="py-2 px-2 font-semibold">상태</th>
                  <th className="py-2 px-2 text-right font-semibold">건수</th>
                  <th className="py-2 pl-2 font-semibold">메시지</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recentSyncs.map((run) => (
                  <tr key={run.id}>
                    <td className="py-2 pr-2 tabular-nums text-slate-500">{formatTimestampKst(run.finished_at)}</td>
                    <td className="py-2 px-2 font-semibold text-slate-800">{run.connector}</td>
                    <td className="py-2 px-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          run.status === "ok"
                            ? "bg-emerald-50 text-emerald-700"
                            : run.status === "skipped"
                            ? "bg-slate-100 text-slate-600"
                            : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {run.status}
                      </span>
                    </td>
                    <td className="py-2 px-2 text-right tabular-nums text-slate-700">{run.records_synced}</td>
                    <td className="py-2 pl-2 text-slate-600">{run.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
