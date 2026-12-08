import { useCallback, useEffect, useState } from "react";
import type { BootstrapResponse, CostEntry, OverviewResponse, RevenueEntry, TabId, TimeEntry } from "./types";
import { api } from "./utils/api";
import { TopNav } from "./components/TopNav";
import { OverviewTab } from "./components/OverviewTab";
import { LedgerTab } from "./components/LedgerTab";
import { SettingsTab } from "./components/SettingsTab";

export default function App() {
  const [selectedProject, setSelectedProject] = useState("all");
  const [activeTab, setActiveTab] = useState<TabId>("overview");

  const [bootstrap, setBootstrap] = useState<BootstrapResponse | null>(null);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [revenues, setRevenues] = useState<RevenueEntry[]>([]);
  const [costs, setCosts] = useState<CostEntry[]>([]);
  const [timeEntries, setTimeEntries] = useState<TimeEntry[]>([]);

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [bs, ov, rev, cst, tm] = await Promise.all([
        api.bootstrap(),
        api.overview(selectedProject, 6),
        api.revenueList(selectedProject),
        api.costList(selectedProject),
        api.timeList(selectedProject),
      ]);
      setBootstrap(bs);
      setOverview(ov);
      setRevenues(rev);
      setCosts(cst);
      setTimeEntries(tm);
    } catch (err) {
      setError(err instanceof Error ? err.message : "데이터를 불러오지 못했습니다.");
    } finally {
      setLoading(false);
    }
  }, [selectedProject]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSyncAll = async () => {
    setSyncing(true);
    try {
      await api.sync();
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "동기화에 실패했습니다.");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <TopNav
        user={bootstrap?.user || "local-dev"}
        appVersion={bootstrap?.app_version || ""}
        accessEnforced={bootstrap?.auth.cloudflare_access_enforced ?? false}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        syncing={syncing}
        onSyncAll={handleSyncAll}
      />

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
            {error}
          </div>
        )}

        {loading && !overview ? (
          <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500">
            불러오는 중...
          </div>
        ) : (
          <>
            {activeTab === "overview" && overview && (
              <OverviewTab
                data={overview}
                connectors={bootstrap?.connectors || []}
                selectedProject={selectedProject}
                onSelectProject={setSelectedProject}
                onGoLedger={(projectId) => {
                  setSelectedProject(projectId);
                  setActiveTab("ledger");
                }}
                onGoSettings={() => setActiveTab("settings")}
              />
            )}

            {activeTab === "ledger" && bootstrap && (
              <LedgerTab
                projects={bootstrap.projects}
                selectedProject={selectedProject}
                revenues={revenues}
                costs={costs}
                timeEntries={timeEntries}
                onChanged={loadAll}
              />
            )}

            {activeTab === "settings" && bootstrap && (
              <SettingsTab
                projects={bootstrap.projects}
                connectors={bootstrap.connectors}
                recentSyncs={bootstrap.recent_syncs}
                onRefresh={loadAll}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}
