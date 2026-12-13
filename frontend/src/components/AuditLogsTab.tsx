import { useEffect, useState } from "react";
import { Activity, Clock, Cpu, DollarSign, Loader2, RefreshCw, Zap } from "lucide-react";
import { fetchAuditLogs, fetchAuditSummary } from "../api";
import type { AuditLogEntry, AuditSummaryResponse } from "../types";

export function AuditLogsTab() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [summary, setSummary] = useState<AuditSummaryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [logsData, summaryData] = await Promise.all([
        fetchAuditLogs(),
        fetchAuditSummary(),
      ]);
      setLogs(logsData);
      setSummary(summaryData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בטעינת לוג הבקרה");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  return (
    <div className="space-y-6">
      {/* FinOps & ROI KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-500">
            <Zap className="h-4 w-4 text-indigo-600" />
            סך הרצות AI
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900">
            {summary?.total_requests.toLocaleString("he-IL") ?? "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            ממוצע תגובה: {summary?.avg_latency_ms ?? 0} ms
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-500">
            <Cpu className="h-4 w-4 text-indigo-600" />
            סך טוקנים (קלט / פלט)
          </div>
          <div className="mt-2 text-xl font-extrabold text-slate-900">
            {summary
              ? `${summary.total_input_tokens.toLocaleString("he-IL")} / ${summary.total_output_tokens.toLocaleString("he-IL")}`
              : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500">מעקב צריכת מודל</div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-500">
            <DollarSign className="h-4 w-4 text-emerald-600" />
            עלות API מצטברת ($)
          </div>
          <div dir="ltr" className="mt-2 text-right text-2xl font-extrabold text-slate-900">
            {summary ? `$${summary.total_cost_usd.toFixed(6)}` : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500">תמחור $0.15/$0.60 ל-1M טוקנים</div>
        </div>

        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-bold text-emerald-800">
            <Clock className="h-4 w-4 text-emerald-700" />
            חיסכון זמן תפעולי משוער (שעות)
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-900">
            {summary ? `${summary.estimated_hours_saved} שעות` : "—"}
          </div>
          <div className="mt-1 text-xs text-emerald-700">חישוב: 12 דקות חיסכון להרצה</div>
        </div>
      </div>

      {/* Audit Logs Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Activity className="h-5 w-5 text-indigo-600" />
            <h2 className="text-lg font-bold text-slate-900">
              לוג בקרה, השהיות, טוקנים ועלויות AI
            </h2>
          </div>

          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            רענן לוג
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-right text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-bold text-slate-600">
                <th className="px-3 py-3">ID</th>
                <th className="px-3 py-3">Endpoint</th>
                <th className="px-3 py-3">מצב</th>
                <th className="px-3 py-3">פוליסה</th>
                <th className="px-3 py-3">טוקנים (קלט/פלט)</th>
                <th className="px-3 py-3">עלות ($)</th>
                <th className="px-3 py-3">Latency</th>
                <th className="px-3 py-3">ביטחון</th>
                <th className="px-3 py-3">סיכום החלטה</th>
                <th className="px-3 py-3">זמן</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-3 py-8 text-center text-slate-500">
                    אין רשומות בקרה עדיין. הפעל שאלת כיסוי או מיון תביעה כדי לראות נתונים.
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="px-3 py-2.5 font-mono text-xs text-slate-500">
                      #{log.id}
                    </td>
                    <td dir="ltr" className="px-3 py-2.5 text-right font-mono text-xs text-indigo-700">
                      {log.endpoint}
                    </td>
                    <td className="px-3 py-2.5 text-xs">
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                          log.is_offline_fallback
                            ? "bg-slate-100 text-slate-700"
                            : "bg-emerald-50 text-emerald-700"
                        }`}
                      >
                        {log.is_offline_fallback ? "Offline Fallback" : "AI Live"}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-xs text-slate-700">
                      {log.policy_id ?? "—"}
                    </td>
                    <td dir="ltr" className="px-3 py-2.5 text-right font-mono text-xs text-slate-700">
                      {log.input_tokens} / {log.output_tokens}
                    </td>
                    <td dir="ltr" className="px-3 py-2.5 text-right font-mono text-xs text-slate-700">
                      ${log.estimated_cost_usd.toFixed(6)}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs text-slate-700">
                      {log.latency_ms} ms
                    </td>
                    <td className="px-3 py-2.5 text-xs font-semibold text-emerald-700">
                      {log.confidence_score !== null
                        ? `${Math.round(log.confidence_score * 100)}%`
                        : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-xs text-slate-800">
                      {log.decision_summary ?? "—"}
                    </td>
                    <td dir="ltr" className="px-3 py-2.5 text-right font-mono text-xs text-slate-500">
                      {log.created_at}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
