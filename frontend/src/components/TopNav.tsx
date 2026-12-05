import { Activity, BookOpen, Eye, LayoutDashboard, RefreshCw, Settings, ShieldCheck } from "lucide-react";
import type { Project, TabId } from "../types";

interface Props {
  user: string;
  accessEnforced: boolean;
  projects: Project[];
  selectedProject: string;
  onSelectProject: (id: string) => void;
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  syncing: boolean;
  onSyncAll: () => void;
  demoMode: boolean;
  onToggleDemo: () => void;
}

const TABS: Array<{ id: TabId; label: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "인사이트 대시보드", icon: LayoutDashboard },
  { id: "ledger", label: "수익 · 비용 입력", icon: BookOpen },
  { id: "settings", label: "연동 · 설정", icon: Settings },
];

export function TopNav({
  user,
  accessEnforced,
  projects,
  selectedProject,
  onSelectProject,
  activeTab,
  onSelectTab,
  syncing,
  onSyncAll,
  demoMode,
  onToggleDemo,
}: Props) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-sky-400">
              <Activity className="h-4 w-4" />
            </div>
            <div className="flex items-baseline gap-2">
              <h1 className="text-sm font-extrabold tracking-tight text-slate-900">Wingcraft Ops</h1>
              {accessEnforced && (
                <span
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700"
                  title={`Cloudflare Access: ${user}`}
                >
                  <ShieldCheck className="h-3 w-3" /> Access
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onToggleDemo}
              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                demoMode
                  ? "bg-amber-100 text-amber-900 ring-1 ring-amber-300"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
              title="실제 DB를 건드리지 않고 샘플 숫자로 인사이트 화면을 미리 봅니다."
            >
              <Eye className="h-3.5 w-3.5" />
              {demoMode ? "샘플 미리보기 ON" : "샘플 미리보기"}
            </button>

            <button
              type="button"
              onClick={onSyncAll}
              disabled={syncing}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "동기화 중" : "동기화"}
            </button>
          </div>
        </div>

        <div className="flex flex-col gap-2.5 pb-2.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              onClick={() => onSelectProject("all")}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                selectedProject === "all"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              전체
            </button>
            {projects.map((p) => {
              const active = selectedProject === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onSelectProject(p.id)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition ${
                    active
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: p.accent_color || "#2563eb" }}
                  />
                  {p.name.split(" ")[0]}
                </button>
              );
            })}
          </div>

          <nav className="flex items-center gap-1" aria-label="메인 탭">
            {TABS.map(({ id, label, icon: Icon }) => {
              const active = activeTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onSelectTab(id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-slate-100 text-slate-900"
                      : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              );
            })}
          </nav>
        </div>
      </div>
    </header>
  );
}
