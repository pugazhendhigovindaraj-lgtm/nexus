import React, { useEffect, useState } from "react";
import {
  LayoutDashboard, Network, GitBranch, ShieldCheck, FlaskConical,
  Briefcase, BarChart3, FileText, Settings, Play, RefreshCw
} from "lucide-react";
import { apiGet, apiPost } from "./services/api";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

const NAV_ITEMS = [
  { id: "dashboard", label: "Overview Dashboard", icon: LayoutDashboard },
  { id: "network", label: "Network Intelligence", icon: Network },
  { id: "traceweave", label: "TRACEWEAVE", icon: GitBranch },
  { id: "merchantshield", label: "MERCHANTSHIELD", icon: ShieldCheck },
  { id: "graphtwin", label: "GRAPH TWIN", icon: FlaskConical },
  { id: "investigations", label: "Investigation Centre", icon: Briefcase },
  { id: "analytics", label: "Analytics & Performance", icon: BarChart3 },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function App() {
  const [active, setActive] = useState("dashboard");
  const [summary, setSummary] = useState<any>({});
  const [alerts, setAlerts] = useState<any[]>([]);
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [perf, setPerf] = useState<any[]>([]);
  const [statusMsg, setStatusMsg] = useState("");
  const [selectedScenario, setSelectedScenario] = useState("");
  const [traceAccount, setTraceAccount] = useState("");
  const [traceResult, setTraceResult] = useState<any>(null);

  const loadAll = async () => {
    try {
      const [s, a, sc, p] = await Promise.all([
        apiGet<any>("/dashboard/summary"),
        apiGet<any[]>("/dashboard/alerts"),
        apiGet<any[]>("/simulation/scenarios"),
        apiGet<any[]>("/detection/performance"),
      ]);
      setSummary(s);
      setAlerts(a);
      setScenarios(sc);
      setPerf(p);
      if (sc.length > 0 && !selectedScenario) setSelectedScenario(sc[0].id);
    } catch (e: any) {
      setStatusMsg(`Backend connection pending: ${e.message}`);
    }
  };

  useEffect(() => { loadAll(); }, []);

  const runFullPipeline = async () => {
    try {
      setStatusMsg("Generating 3 synthetic banks (300 accounts)...");
      const gen = await apiPost<any>("/simulation/generate", {
        scenario_type: "mixed", num_banks: 3, accounts_per_bank: 100, seed: 42
      });
      setStatusMsg("Generating cross-bank transactions...");
      await apiPost("/simulation/transactions", { scenario_id: gen.id, normal_tx_count: 450, window_days: 14 });
      setStatusMsg("Running TRACEWEAVE + MERCHANTSHIELD + Unified Risk Engine...");
      const det = await apiPost<any>(`/detection/run?scenario_id=${encodeURIComponent(gen.id)}`);
      setSelectedScenario(gen.id);
      setStatusMsg(`Complete: ${det.alerts_created} alerts generated in ${det.latency_ms} ms.`);
      await loadAll();
    } catch (e: any) {
      setStatusMsg(`Error: ${e.message}`);
    }
  };

  const runTrace = async (direction: "forward" | "reverse") => {
    if (!selectedScenario || !traceAccount) return;
    try {
      const res = await apiPost<any>(`/trace/${direction}`, {
        scenario_id: selectedScenario, account_id: traceAccount, max_depth: 3
      });
      setTraceResult(res);
    } catch (e: any) {
      setStatusMsg(`Trace error: ${e.message}`);
    }
  };

  return (
    <div className="min-h-screen flex bg-[#071626] text-[#F4F8FA]">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-[#0D2033] border-r border-[#29445A] flex flex-col">
        <div className="p-5 border-b border-[#29445A]">
          <div className="text-xl font-bold tracking-wider text-[#70DCC2]">NEXUS</div>
          <div className="text-[11px] uppercase tracking-widest text-[#B4C4CF]">Financial Network Intelligence</div>
          <div className="text-[10px] text-[#D7AB5B] mt-1">Powered by Zorvique Technologies</div>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map(item => {
            const Icon = item.icon;
            const isAct = active === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActive(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition ${
                  isAct ? "bg-[#18374D] text-[#70DCC2] border border-[#18AE94]/40" : "text-[#B4C4CF] hover:bg-[#122B40]"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-[#29445A] text-[11px] text-[#B4C4CF]">
          Synthetic Demo Mode — No real bank data connected.
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col overflow-auto">
        <header className="h-16 px-6 bg-[#0D2033] border-b border-[#29445A] flex items-center justify-between">
          <div className="font-semibold text-base">
            {NAV_ITEMS.find(n => n.id === active)?.label}
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={loadAll}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#122B40] border border-[#29445A] text-xs hover:bg-[#18374D]"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
            <button
              onClick={runFullPipeline}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#18AE94] text-[#071626] font-semibold text-xs hover:bg-[#70DCC2]"
            >
              <Play className="w-3.5 h-3.5" /> Run GRAPH TWIN Pipeline
            </button>
          </div>
        </header>

        {statusMsg && (
          <div className="mx-6 mt-4 px-4 py-2 rounded bg-[#122B40] border border-[#18AE94]/50 text-xs text-[#70DCC2]">
            {statusMsg}
          </div>
        )}

        <div className="p-6 space-y-6">
          {active === "dashboard" && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {[
                  ["Banking Institutions", summary.total_banks ?? 0],
                  ["Simulated Accounts", summary.total_accounts ?? 0],
                  ["Total Transactions", summary.total_transactions ?? 0],
                  ["Flagged Accounts", summary.flagged_accounts ?? 0],
                  ["Critical Alerts", summary.critical_alerts ?? 0],
                  ["Legitimate Merchants", summary.legitimate_merchants ?? 0],
                  ["Detection Scenarios", summary.total_scenarios ?? 0],
                  ["Open Cases", summary.open_cases ?? 0],
                ].map(([label, val]) => (
                  <div key={String(label)} className="bg-[#122B40] border border-[#29445A] rounded-xl p-4">
                    <div className="text-xs text-[#B4C4CF]">{label}</div>
                    <div className="text-2xl font-bold font-mono text-[#F4F8FA] mt-1">{val}</div>
                  </div>
                ))}
              </div>

              <div className="bg-[#122B40] border border-[#29445A] rounded-xl p-5">
                <h2 className="text-sm font-semibold mb-3 text-[#70DCC2]">Recent Detection Alerts</h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[#B4C4CF] border-b border-[#29445A]">
                      <tr>
                        <th className="py-2 pr-4">Alert ID</th>
                        <th className="py-2 pr-4">Account</th>
                        <th className="py-2 pr-4">Score</th>
                        <th className="py-2 pr-4">Category</th>
                        <th className="py-2">Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {alerts.length === 0 ? (
                        <tr><td colSpan={5} className="py-6 text-center text-[#B4C4CF]">No alerts yet. Click "Run GRAPH TWIN Pipeline" above.</td></tr>
                      ) : alerts.slice(0, 12).map(a => (
                        <tr key={a.id} className="border-b border-[#29445A]/50">
                          <td className="py-2 pr-4 font-mono">{a.id}</td>
                          <td className="py-2 pr-4 font-mono text-[#70DCC2]">{a.account_id}</td>
                          <td className="py-2 pr-4 font-mono">{a.final_risk_score}</td>
                          <td className="py-2 pr-4">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                              a.risk_category === "Critical" ? "bg-[#EF6F6C]/20 text-[#EF6F6C]" :
                              a.risk_category === "High" ? "bg-[#E6A94E]/20 text-[#E6A94E]" :
                              "bg-[#18AE94]/20 text-[#70DCC2]"
                            }`}>{a.risk_category}</span>
                          </td>
                          <td className="py-2 text-[#B4C4CF]">{a.detection_reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {active === "traceweave" && (
            <div className="bg-[#122B40] border border-[#29445A] rounded-xl p-5 space-y-4">
              <h2 className="text-sm font-semibold text-[#70DCC2]">TRACEWEAVE — Multi-Hop Transaction Tracer</h2>
              <div className="flex flex-wrap gap-3">
                <input
                  value={traceAccount}
                  onChange={e => setTraceAccount(e.target.value)}
                  placeholder="Account ID (e.g. ACC-A-0001)"
                  className="px-3 py-2 rounded bg-[#071626] border border-[#29445A] text-xs font-mono w-64"
                />
                <button onClick={() => runTrace("forward")} className="px-4 py-2 rounded bg-[#18AE94] text-[#071626] font-semibold text-xs">Forward Trace</button>
                <button onClick={() => runTrace("reverse")} className="px-4 py-2 rounded bg-[#18374D] border border-[#29445A] text-xs">Reverse Trace</button>
              </div>
              {traceResult && (
                <pre className="p-4 rounded bg-[#071626] border border-[#29445A] text-xs font-mono overflow-auto max-h-96">
                  {JSON.stringify(traceResult, null, 2)}
                </pre>
              )}
            </div>
          )}

          {active === "analytics" && (
            <div className="bg-[#122B40] border border-[#29445A] rounded-xl p-5">
              <h2 className="text-sm font-semibold text-[#70DCC2] mb-4">Detection Method Comparison (Synthetic Ground-Truth Evaluation)</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={perf}>
                    <XAxis dataKey="method" stroke="#B4C4CF" />
                    <YAxis stroke="#B4C4CF" />
                    <Tooltip contentStyle={{ backgroundColor: "#0D2033", borderColor: "#29445A" }} />
                    <Bar dataKey="precision" fill="#18AE94" name="Precision" />
                    <Bar dataKey="recall" fill="#D7AB5B" name="Recall" />
                    <Bar dataKey="false_positive_rate" fill="#EF6F6C" name="False Positive Rate" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {["network", "merchantshield", "graphtwin", "investigations", "reports", "settings"].includes(active) && (
            <div className="bg-[#122B40] border border-[#29445A] rounded-xl p-6">
              <h2 className="text-sm font-semibold text-[#70DCC2] mb-2">
                {NAV_ITEMS.find(n => n.id === active)?.label}
              </h2>
              <p className="text-xs text-[#B4C4CF] leading-relaxed">
                This module is connected to the FastAPI backend endpoints in <code>backend/app/api/routes/nexus.py</code>.
                Active scenarios loaded: <span className="font-mono text-[#F4F8FA]">{scenarios.length}</span>.
                Use the <strong>Run GRAPH TWIN Pipeline</strong> button in the header to generate synthetic banks, transactions, and explainable risk scores.
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
