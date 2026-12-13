import { useCallback, useEffect, useState } from "react";
import { Activity, ClipboardList, FileSearch, Layers, Shield } from "lucide-react";
import { checkHealth, fetchPolicies } from "./api";
import { AuditLogsTab } from "./components/AuditLogsTab";
import { ClaimsTriageTab } from "./components/ClaimsTriageTab";
import { PolicyAssistantTab } from "./components/PolicyAssistantTab";
import { PortfolioAnalyzerTab } from "./components/PortfolioAnalyzerTab";
import type { PolicyRecord } from "./types";

type ActiveTab = "assistant" | "triage" | "portfolio" | "audit";

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("assistant");
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [policies, setPolicies] = useState<PolicyRecord[]>([]);
  const [selectedPolicyId, setSelectedPolicyId] = useState<number | null>(null);

  const loadPolicies = useCallback(async (preferId?: number) => {
    try {
      const list = await fetchPolicies();
      setPolicies(list);
      if (preferId !== undefined) {
        setSelectedPolicyId(preferId);
      } else if (list.length > 0) {
        setSelectedPolicyId((prev) => prev ?? list[0].id);
      }
    } catch {
      // handled by health indicator
    }
  }, []);

  useEffect(() => {
    async function init() {
      try {
        await checkHealth();
        setBackendOnline(true);
        await loadPolicies();
      } catch {
        setBackendOnline(false);
      }
    }
    void init();
  }, [loadPolicies]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-600 text-white shadow-sm">
              <Shield className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-extrabold tracking-tight text-slate-900">
                CoverFlow
              </h1>
              <p className="text-xs font-medium text-slate-500">
                מנוע AI לניתוח פוליסות ומיון תביעות
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1.5 text-xs font-semibold">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                backendOnline === true
                  ? "bg-emerald-500"
                  : backendOnline === false
                    ? "bg-rose-500"
                    : "bg-amber-400"
              }`}
            />
            <span className="text-slate-700">
              {backendOnline === true
                ? "שרת Backend מחובר"
                : backendOnline === false
                  ? "שרת Backend לא זמין"
                  : "בודק חיבור..."}
            </span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mx-auto flex max-w-6xl gap-2 px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setActiveTab("assistant")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "assistant"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <FileSearch className="h-4 w-4" />
            עוזר פוליסה וכיסוי
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("triage")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "triage"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <ClipboardList className="h-4 w-4" />
            מיון תביעות לתפעול
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("portfolio")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "portfolio"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Layers className="h-4 w-4" />
            ניתוח תיק וכפילויות
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("audit")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
              activeTab === "audit"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Activity className="h-4 w-4" />
            לוג בקרה וביצועים
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {activeTab === "assistant" && (
          <PolicyAssistantTab
            policies={policies}
            selectedPolicyId={selectedPolicyId}
            onSelectPolicy={setSelectedPolicyId}
            onPoliciesUpdated={loadPolicies}
          />
        )}
        {activeTab === "triage" && (
          <ClaimsTriageTab
            policies={policies}
            selectedPolicyId={selectedPolicyId}
            onSelectPolicy={setSelectedPolicyId}
          />
        )}
        {activeTab === "portfolio" && (
          <PortfolioAnalyzerTab
            policies={policies}
            onPoliciesUpdated={loadPolicies}
          />
        )}
        {activeTab === "audit" && <AuditLogsTab />}
      </main>
    </div>
  );
}

