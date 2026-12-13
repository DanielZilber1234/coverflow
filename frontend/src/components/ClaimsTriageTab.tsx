import { useState } from "react";
import {
  AlertOctagon,
  Check,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Copy,
  FileWarning,
  Loader2,
  Send,
} from "lucide-react";
import { triageClaim } from "../api";
import type { ClaimTriageResult, PolicyRecord, TriageDecision } from "../types";

interface ClaimsTriageTabProps {
  policies: PolicyRecord[];
  selectedPolicyId: number | null;
  onSelectPolicy: (id: number) => void;
}

const AVAILABLE_DOCUMENTS = [
  "דוח שמאי",
  "צילום רישיון נהיגה",
  "אישור משטרה",
  "תמונות מזירת האירוע",
];

const DECISION_BADGE: Record<
  TriageDecision,
  { label: string; className: string }
> = {
  approved_for_processing: {
    label: "אושר להמשך טיפול (Approved)",
    className: "border-emerald-300 bg-emerald-50 text-emerald-800",
  },
  missing_documents: {
    label: "ממתין להשלמת מסמכים (Missing Documents)",
    className: "border-amber-300 bg-amber-50 text-amber-800",
  },
  rejected_hard_stop: {
    label: "נדחה — חסימת סף דטרמיניסטית (Hard-Stop)",
    className: "border-rose-300 bg-rose-50 text-rose-800",
  },
  manual_underwriter_review: {
    label: "מועבר לבחינת חתם (Manual Review)",
    className: "border-indigo-300 bg-indigo-50 text-indigo-800",
  },
};

export function ClaimsTriageTab({
  policies,
  selectedPolicyId,
  onSelectPolicy,
}: ClaimsTriageTabProps) {
  const selectedPolicy = policies.find((p) => p.id === selectedPolicyId) ?? policies[0] ?? null;

  const [incidentDate, setIncidentDate] = useState(
    () => new Date().toISOString().split("T")[0]
  );
  const [driverAge, setDriverAge] = useState("22");
  const [estimatedDamage, setEstimatedDamage] = useState("12000");
  const [description, setDescription] = useState(
    "תאונת פח בחניון מול רכב חונה, נגרם נזק לפגוש ולכנף הקדמית."
  );
  const [attachedDocs, setAttachedDocs] = useState<string[]>([
    "צילום רישיון נהיגה",
  ]);

  const [result, setResult] = useState<ClaimTriageResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [showRawJson, setShowRawJson] = useState(false);

  function toggleDoc(doc: string) {
    setAttachedDocs((prev) =>
      prev.includes(doc) ? prev.filter((item) => item !== doc) : [...prev, doc]
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedPolicy) return;
    setError(null);
    setLoading(true);
    setCopied(false);
    try {
      const res = await triageClaim({
        policy_id: selectedPolicy.id,
        incident_date: incidentDate,
        incident_description: description.trim(),
        driver_age: driverAge ? Number(driverAge) : null,
        estimated_damage_ils: Number(estimatedDamage || 0),
        attached_documents: attachedDocs,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה במיון התביעה");
    } finally {
      setLoading(false);
    }
  }

  async function handleCopyReply() {
    if (!result) return;
    await navigator.clipboard.writeText(result.classification.customer_draft_reply);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h2 className="mb-4 text-lg font-bold text-slate-900">
          מיון תביעה חדשה לצוות התפעול
        </h2>

        <div className="grid gap-4 md:grid-cols-4">
          <div className="md:col-span-2">
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              פוליסה משויכת
            </label>
            <select
              value={selectedPolicy?.id ?? ""}
              onChange={(e) => onSelectPolicy(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2.5 text-sm focus:border-indigo-500 focus:bg-white focus:outline-none"
            >
              {policies.map((p) => (
                <option key={p.id} value={p.id}>
                  #{p.id} — {p.policy_number} ({p.insured_name})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              תאריך האירוע
            </label>
            <input
              type="date"
              required
              value={incidentDate}
              onChange={(e) => setIncidentDate(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              גיל הנהג
            </label>
            <input
              type="number"
              min={16}
              max={120}
              value={driverAge}
              onChange={(e) => setDriverAge(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              נזק מוערך (₪)
            </label>
            <input
              type="number"
              min={0}
              required
              value={estimatedDamage}
              onChange={(e) => setEstimatedDamage(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="md:col-span-2">
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              תיאור המקרה
            </label>
            <textarea
              rows={2}
              required
              minLength={5}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4">
          <span className="mb-2 block text-xs font-semibold text-slate-600">
            מסמכים שצורפו על ידי המבוטח
          </span>
          <div className="flex flex-wrap gap-3">
            {AVAILABLE_DOCUMENTS.map((doc) => {
              const checked = attachedDocs.includes(doc);
              return (
                <label
                  key={doc}
                  className={`inline-flex cursor-pointer items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-medium transition ${
                    checked
                      ? "border-indigo-300 bg-indigo-50 text-indigo-800"
                      : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleDoc(doc)}
                    className="accent-indigo-600"
                  />
                  {doc}
                </label>
              );
            })}
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </div>
        )}

        <div className="mt-5 flex justify-end">
          <button
            type="submit"
            disabled={!selectedPolicy || loading}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            בצע מיון תביעה (Triage)
          </button>
        </div>
      </form>

      {result && (
        <div className="space-y-4">
          {/* Hard-Stop Override Alert */}
          {result.financials.hard_stop_reason && (
            <div className="flex items-start gap-3 rounded-2xl border-2 border-rose-400 bg-rose-50 p-4 text-rose-900 shadow-sm">
              <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
              <div>
                <div className="text-sm font-extrabold">
                  התראת Hard-Stop דטרמיניסטית — המלצת ה-AI נדרסה
                </div>
                <p className="mt-0.5 text-sm">{result.financials.hard_stop_reason}</p>
              </div>
            </div>
          )}

          {/* Decision Header Card */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <div className="text-xs text-slate-500">
                  קטגוריית תביעה: {result.classification.claim_category} | זמן עיבוד:{" "}
                  {result.latency_ms} ms
                </div>
                <div className="mt-1.5 inline-flex items-center gap-2">
                  <span
                    className={`rounded-full border px-3.5 py-1 text-xs font-bold ${
                      DECISION_BADGE[result.final_decision].className
                    }`}
                  >
                    {DECISION_BADGE[result.final_decision].label}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                    שיפוי משוער:{" "}
                    {result.financials.estimated_insurer_payout_ils.toLocaleString("he-IL")}{" "}
                    ₪
                  </span>
                </div>
              </div>
              <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                ביטחון AI: {Math.round(result.classification.confidence_score * 100)}%
              </span>
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              {/* Missing Docs & Ops Summary */}
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <div className="mb-1.5 flex items-center gap-2 text-xs font-bold text-slate-700">
                    <ClipboardCheck className="h-4 w-4 text-indigo-600" />
                    תקציר פנימי לצוות התפעול
                  </div>
                  <p className="text-sm leading-relaxed text-slate-800">
                    {result.classification.ops_internal_summary}
                  </p>
                </div>

                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
                  <div className="mb-2 flex items-center gap-2 text-xs font-bold text-amber-900">
                    <FileWarning className="h-4 w-4 text-amber-600" />
                    מסמכים חסרים להשלמת התיק
                  </div>
                  {result.classification.missing_documents.length === 0 ? (
                    <p className="text-xs font-medium text-emerald-700">
                      כל מסמכי החובה צורפו לתיק.
                    </p>
                  ) : (
                    <ul className="list-inside list-disc space-y-1 text-xs font-medium text-amber-900">
                      {result.classification.missing_documents.map((doc) => (
                        <li key={doc}>{doc}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {/* Customer Draft Reply */}
              <div className="flex flex-col justify-between rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-bold text-emerald-900">
                      טיוטת מענה ללקוח (עברית)
                    </span>
                    <button
                      type="button"
                      onClick={handleCopyReply}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-white px-2.5 py-1 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-50"
                    >
                      {copied ? (
                        <>
                          <Check className="h-3.5 w-3.5" />
                          הועתק
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          העתק הודעה
                        </>
                      )}
                    </button>
                  </div>
                  <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800">
                    {result.classification.customer_draft_reply}
                  </pre>
                </div>

                {result.classification.cited_policy_sections.length > 0 && (
                  <div className="mt-3 border-t border-emerald-200/70 pt-2.5 text-xs text-slate-600">
                    <span className="font-semibold">סעיפים מצוטטים: </span>
                    {result.classification.cited_policy_sections.join(" | ")}
                  </div>
                )}
              </div>
            </div>

            {/* Deterministic Calculation Steps */}
            {(result.financials.calculation_steps?.length ||
              result.financials.calculation_notes.length > 0) && (
              <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="mb-2 text-xs font-bold text-slate-700">
                  פירוט שלבי החישוב הדטרמיניסטי
                </div>
                <ul className="space-y-1.5 text-xs text-slate-700">
                  {(result.financials.calculation_steps?.length
                    ? result.financials.calculation_steps
                    : result.financials.calculation_notes
                  ).map((step, idx) => (
                    <li
                      key={idx}
                      className="rounded-lg bg-white px-3 py-1.5 font-medium shadow-xs"
                    >
                      {step}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Collapsible Raw CRM JSON */}
            <div className="mt-5 border-t border-slate-100 pt-4">
              <button
                type="button"
                onClick={() => setShowRawJson((prev) => !prev)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900"
              >
                {showRawJson ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
                תצוגת Raw CRM JSON
              </button>
              {showRawJson && (
                <pre
                  dir="ltr"
                  className="mt-3 max-h-72 overflow-auto rounded-xl bg-slate-900 p-4 text-left text-xs text-emerald-300"
                >
                  {JSON.stringify(result, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

