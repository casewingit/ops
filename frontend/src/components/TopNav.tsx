import { RefreshCw, ShieldCheck } from "lucide-react";
import type { TabId } from "../types";

interface Props {
  user: string;
  appVersion: string;
  accessEnforced: boolean;
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  syncing: boolean;
  onSyncAll: () => void;
}

const TABS: Array<{ id: TabId; label: string }> = [
  { id: "overview", label: "프로젝트 현황" },
  { id: "ledger", label: "수익 · 비용" },
  { id: "settings", label: "설정" },
];

export function TopNav({
  user,
  appVersion,
  accessEnforced,
  activeTab,
  onSelectTab,
  syncing,
  onSyncAll,
}: Props) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <button
            type="button"
            onClick={() => onSelectTab("overview")}
            className="text-sm font-bold tracking-tight text-slate-900"
          >
            Wingcraft Ops
          </button>
          {appVersion && (
            <a
              href={`https://github.com/wingcraft-co/ops/commit/${appVersion}`}
              target="_blank"
              rel="noopener noreferrer"
              className="-ml-4 hidden font-mono text-[10px] text-slate-400 hover:text-slate-700 sm:inline"
              title="지금 실행 중인 ops 커밋"
            >
              {appVersion}
            </a>
          )}

          <nav className="flex items-center gap-1" aria-label="메인 메뉴">
            {TABS.map(({ id, label }) => {
              const active = activeTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onSelectTab(id)}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          {accessEnforced && (
            <span
              className="hidden items-center gap-1 text-[11px] font-medium text-emerald-700 sm:inline-flex"
              title={`Cloudflare Access: ${user}`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Access
            </span>
          )}

          <button
            type="button"
            onClick={onSyncAll}
            disabled={syncing}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "동기화 중..." : "동기화"}
          </button>
        </div>
      </div>
    </header>
  );
}
