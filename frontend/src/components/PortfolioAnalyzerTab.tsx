import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Layers,
  Loader2,
  PiggyBank,
  PlusCircle,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { crossAnalyzePolicies, seedSecondDemoPolicy } from "../api";
import type { CrossPolicyAnalysisResult, PolicyRecord } from "../types";

interface PortfolioAnalyzerTabProps {
  policies: PolicyRecord[];
  onPoliciesUpdated: (newPolicyId?: number) => Promise<void>;
}

const SEVERITY_BADGE: Record<string, { label: string; className: string }> = {
  high: {
    label: "חומרה גבוהה",
    className: "border-rose-300 bg-rose-50 text-rose-800",
  },
  medium: {
    label: "חומרה בינונית",
    className: "border-amber-300 bg-amber-50 text-amber-800",
  },
  low: {
    label: "חומרה נמוכה",
    className: "border-slate-300 bg-slate-100 text-slate-700",
  },
};

export function PortfolioAnalyzerTab({
  policies,
  onPoliciesUpdated,
}: PortfolioAnalyzerTabProps) {
  const [selectedIds, setSelectedIds] = useState<number[]>(() =>
    policies.slice(0, 2).map((p) => p.id)
  );
  const [result, setResult] = useState<CrossPolicyAnalysisResult | null>(null);
  const [loadingAnalyze, setLoadingAnalyze] = useState(false);
  const [loadingSeed, setLoadingSeed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedIds((prev) => {
      const validPrev = prev.filter((id) => policies.some((p) => p.id === id));
      if (validPrev.length > 0) return validPrev;
      return policies.slice(0, 2).map((p) => p.id);
    });
  }, [policies]);

  function togglePolicy(id: number) {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function handleSeedSecondDemo() {
    setError(null);
    setLoadingSeed(true);
    try {
      const created = await seedSecondDemoPolicy();
      await onPoliciesUpdated();
      setSelectedIds((prev) =>
        prev.includes(created.id) ? prev : [...prev, created.id]
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בטעינת פוליסת הדמו הנוספת");
    } finally {
      setLoadingSeed(false);
    }
  }

  async function handleAnalyze() {
    if (selectedIds.length < 2) {
      setError("יש לבחור לפחות 2 פוליסות להשוואת כפילויות ופערי כיסוי.");
      return;
    }
    setError(null);
    setLoadingAnalyze(true);
    try {
      const res = await crossAnalyzePolicies(selectedIds);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בניתוח התיק הביטוחי");
    } finally {
      setLoadingAnalyze(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Layers className="h-5 w-5 text-indigo-600" />
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                גלאי כפילויות ביטוחיות ופערי כיסוי (Cross-Policy Analyzer)
              </h2>
              <p className="text-xs text-slate-500">
                בחר 2 פוליסות או יותר מהתיק כדי לזהות חפיפות יקרות וסיכונים לא מכוסים.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={handleSeedSecondDemo}
            disabled={loadingSeed}
            className="inline-flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-50"
          >
            {loadingSeed ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <PlusCircle className="h-4 w-4" />
            )}
            הוסף פוליסה נוספת להשוואה (דמו)
          </button>
        </div>

        <div className="space-y-2.5">
          {policies.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-4 text-center text-sm text-slate-500">
              אין פוליסות שמורות עדיין.
            </p>
          ) : (
            policies.map((p) => {
              const checked = selectedIds.includes(p.id);
              return (
                <label
                  key={p.id}
                  className={`flex cursor-pointer flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5 transition ${
                    checked
                      ? "border-indigo-300 bg-indigo-50/60"
                      : "border-slate-200 bg-slate-50/50 hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => togglePolicy(p.id)}
                      className="h-4 w-4 accent-indigo-600"
                    />
                    <div>
                      <div className="text-sm font-bold text-slate-900">
                        #{p.id} — {p.insurer_name} ({p.policy_number})
                      </div>
                      <div className="text-xs text-slate-500">
                        מבוטח: {p.insured_name} | תוקף: {p.start_date} –{" "}
                        {p.expiration_date}
                      </div>
                    </div>
                  </div>
                  <span className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 shadow-xs">
                    {p.policy_type}
                  </span>
                </label>
              );
            })
          )}
        </div>

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="mt-5 flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500">
            נבחרו {selectedIds.length} פוליסות להשוואה
          </span>
          <button
            type="button"
            onClick={handleAnalyze}
            disabled={loadingAnalyze || selectedIds.length < 2}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
          >
            {loadingAnalyze ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            נתח כפילויות ופערי כיסוי
          </button>
        </div>
      </div>

      {result && (
        <div className="space-y-6">
          {/* Executive Summary & Total Savings */}
          <div className="grid gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 shadow-sm">
              <div className="flex items-center gap-2 text-xs font-bold text-emerald-800">
                <PiggyBank className="h-4 w-4" />
                סך חיסכון שנתי משוער
              </div>
              <div className="mt-2 text-2xl font-extrabold text-emerald-900">
                {result.total_estimated_annual_savings_ils.toLocaleString("he-IL")} ₪
              </div>
              <div className="mt-1 text-xs text-emerald-700">
                זמן ניתוח: {result.latency_ms} ms | ביטחון:{" "}
                {Math.round(result.confidence_score * 100)}%
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:col-span-2">
              <h3 className="mb-1.5 text-sm font-bold text-slate-900">
                סיכום מנהלים לתיק הביטוחי
              </h3>
              <p className="text-sm leading-relaxed text-slate-700">
                {result.executive_summary_hebrew}
              </p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Overlaps */}
            <div className="rounded-2xl border border-amber-200 bg-white p-6 shadow-sm">
              <h3 className="mb-4 flex items-center gap-2 text-base font-bold text-slate-900">
                <Layers className="h-5 w-5 text-amber-600" />
                כפילויות ביטוחיות שזוהו ({result.overlaps.length})
              </h3>
              <div className="space-y-3">
                {result.overlaps.map((ov, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-amber-200 bg-amber-50/50 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-bold text-slate-900">
                        {ov.area}
                      </span>
                      <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                        חיסכון: {ov.estimated_annual_savings_ils.toLocaleString("he-IL")} ₪/שנה
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                      {ov.explanation}
                    </p>
                    <div className="mt-2 text-[11px] font-semibold text-slate-500">
                      פוליסות חופפות: {ov.overlapping_policy_numbers.join(", ")}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Coverage Gaps */}
            <div className="rounded-2xl border border-rose-200 bg-white p-6 shadow-sm">
              <h3 className="mb-4 flex items-center gap-2 text-base font-bold text-slate-900">
                <ShieldAlert className="h-5 w-5 text-rose-600" />
                פערי כיסוי וסיכונים ({result.coverage_gaps.length})
              </h3>
              <div className="space-y-3">
                {result.coverage_gaps.map((gap, idx) => {
                  const badge =
                    SEVERITY_BADGE[gap.severity.toLowerCase()] ?? SEVERITY_BADGE.medium;
                  return (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-sm font-bold text-slate-900">
                          {gap.area}
                        </span>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${badge.className}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                        {gap.explanation}
                      </p>
                      <div className="mt-2 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-indigo-800">
                        המלצה: {gap.recommendation}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

