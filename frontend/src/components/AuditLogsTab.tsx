import { useEffect, useState } from "react";
import { Activity, Loader2, RefreshCw } from "lucide-react";
import { fetchAuditLogs } from "../api";
import type { AuditLogEntry } from "../types";

export function AuditLogsTab() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadLogs() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAuditLogs();
      setLogs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בטעינת לוג הבקרה");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadLogs();
  }, []);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <Activity className="h-5 w-5 text-indigo-600" />
          <h2 className="text-lg font-bold text-slate-900">
            לוג בקרה, השהיות וביטחון AI
          </h2>
        </div>

        <button
          type="button"
          onClick={() => void loadLogs()}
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
              <th className="px-3 py-3">פוליסה</th>
              <th className="px-3 py-3">Latency</th>
              <th className="px-3 py-3">ביטחון</th>
              <th className="px-3 py-3">סיכום החלטה</th>
              <th className="px-3 py-3">זמן</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-3 py-8 text-center text-slate-500">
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
                  <td className="px-3 py-2.5 text-xs text-slate-700">
                    {log.policy_id ?? "—"}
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
  );
}

