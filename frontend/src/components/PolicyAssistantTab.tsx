import { useRef, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  FileText,
  Loader2,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  askCoverageQuestion,
  confirmPolicy,
  extractPolicyPreview,
  seedDemoPolicy,
} from "../api";
import type {
  CoverageAnswer,
  PolicyIdentity,
  PolicyPreviewResponse,
  PolicyRecord,
  PolicyType,
} from "../types";

interface PolicyAssistantTabProps {
  policies: PolicyRecord[];
  selectedPolicyId: number | null;
  onSelectPolicy: (id: number) => void;
  onPoliciesUpdated: (newPolicyId?: number) => Promise<void>;
}

const PRESET_SCENARIOS = [
  {
    label: "נהג בן 22 פגע ברכב חונה (10,000 ₪)",
    question: "נהג בן 22 פגע ברכב חונה, מה הכיסוי וכמה אשלם?",
    driverAge: "22",
    damage: "10000",
  },
  {
    label: "כיסוי שמשות וגרירה 24/7",
    question: "האם הפוליסה מכסה שבר שמשות ושירותי גרירה?",
    driverAge: "32",
    damage: "2500",
  },
  {
    label: "בדיקת חריג נהיגה בשכרות",
    question: "האם יש כיסוי לתאונה שנגרמה בעת נהיגה תחת השפעת אלכוהול?",
    driverAge: "29",
    damage: "15000",
  },
];

function formatIls(amount: number): string {
  return `${amount.toLocaleString("he-IL", { maximumFractionDigits: 2 })} ₪`;
}

export function PolicyAssistantTab({
  policies,
  selectedPolicyId,
  onSelectPolicy,
  onPoliciesUpdated,
}: PolicyAssistantTabProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const selectedPolicy = policies.find((p) => p.id === selectedPolicyId) ?? policies[0] ?? null;

  const [question, setQuestion] = useState(PRESET_SCENARIOS[0].question);
  const [driverAge, setDriverAge] = useState(PRESET_SCENARIOS[0].driverAge);
  const [estimatedDamage, setEstimatedDamage] = useState(PRESET_SCENARIOS[0].damage);
  const [incidentDate, setIncidentDate] = useState(
    () => new Date().toISOString().split("T")[0]
  );

  const [answer, setAnswer] = useState<CoverageAnswer | null>(null);
  const [previewData, setPreviewData] = useState<PolicyPreviewResponse | null>(null);
  const [loadingAsk, setLoadingAsk] = useState(false);
  const [loadingAction, setLoadingAction] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSeedDemo() {
    setError(null);
    setLoadingAction(true);
    try {
      const created = await seedDemoPolicy();
      await onPoliciesUpdated(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בטעינת פוליסת הדמו");
    } finally {
      setLoadingAction(false);
    }
  }

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setLoadingAction(true);
    try {
      const preview = await extractPolicyPreview(file);
      setPreviewData(preview);
      setAnswer(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בחילוץ נתוני הקובץ");
    } finally {
      setLoadingAction(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  function updatePreviewField<K extends keyof PolicyIdentity>(
    field: K,
    value: PolicyIdentity[K]
  ) {
    setPreviewData((prev) =>
      prev
        ? {
            ...prev,
            extracted_identity: {
              ...prev.extracted_identity,
              [field]: value,
            },
          }
        : null
    );
  }

  async function handleConfirmPreview(e: React.FormEvent) {
    e.preventDefault();
    if (!previewData) return;
    setError(null);
    setLoadingAction(true);
    try {
      const saved = await confirmPolicy(previewData);
      setPreviewData(null);
      await onPoliciesUpdated(saved.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בשמירת הפוליסה");
    } finally {
      setLoadingAction(false);
    }
  }

  async function handleSubmitQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedPolicy) return;
    setError(null);
    setLoadingAsk(true);
    try {
      const res = await askCoverageQuestion(selectedPolicy.id, {
        question: question.trim(),
        driver_age: driverAge ? Number(driverAge) : null,
        estimated_damage_ils: estimatedDamage ? Number(estimatedDamage) : null,
        incident_date: incidentDate || null,
      });
      setAnswer(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "שגיאה בניתוח השאלה");
    } finally {
      setLoadingAsk(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Policy Controls Bar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div className="flex-1">
            <label className="mb-1.5 block text-sm font-semibold text-slate-700">
              בחירת פוליסה לניתוח
            </label>
            <select
              value={selectedPolicy?.id ?? ""}
              onChange={(e) => {
                onSelectPolicy(Number(e.target.value));
                setAnswer(null);
              }}
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm font-medium text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
            >
              {policies.length === 0 ? (
                <option value="">אין פוליסות טעונות עדיין</option>
              ) : (
                policies.map((policy) => (
                  <option key={policy.id} value={policy.id}>
                    #{policy.id} — {policy.insurer_name} | {policy.policy_number} (
                    {policy.insured_name})
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={handleSeedDemo}
              disabled={loadingAction}
              className="inline-flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-sm font-semibold text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-50"
            >
              {loadingAction ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              טען פוליסת דמו
            </button>

            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.png,.jpg,.jpeg"
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={loadingAction}
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
            >
              <Upload className="h-4 w-4" />
              העלאת PDF / תמונה
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* HITL Policy Verification Card */}
      {previewData && (
        <form
          onSubmit={handleConfirmPreview}
          className="rounded-2xl border-2 border-indigo-300 bg-indigo-50/40 p-6 shadow-sm"
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-indigo-200 pb-3">
            <div>
              <h3 className="text-base font-bold text-indigo-950">
                אימות נתוני פוליסה לפני שמירה (Human-in-the-Loop)
              </h3>
              <p className="text-xs text-indigo-700">
                קובץ: {previewData.filename} ({previewData.page_count} עמודים) — בדוק ועדכן
                שדות במידת הצורך לפני השמירה למסד הנתונים.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                מספר פוליסה
              </label>
              <input
                type="text"
                required
                value={previewData.extracted_identity.policy_number}
                onChange={(e) => updatePreviewField("policy_number", e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                חברת ביטוח
              </label>
              <input
                type="text"
                required
                value={previewData.extracted_identity.insurer_name}
                onChange={(e) => updatePreviewField("insurer_name", e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                סוג פוליסה
              </label>
              <select
                value={previewData.extracted_identity.policy_type}
                onChange={(e) =>
                  updatePreviewField("policy_type", e.target.value as PolicyType)
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="car">רכב (car)</option>
                <option value="apartment">דירה (apartment)</option>
                <option value="health">בריאות (health)</option>
                <option value="other">אחר (other)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                תאריך תחילה
              </label>
              <input
                type="date"
                required
                value={previewData.extracted_identity.start_date}
                onChange={(e) => updatePreviewField("start_date", e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                תאריך סיום
              </label>
              <input
                type="date"
                required
                value={previewData.extracted_identity.expiration_date}
                onChange={(e) => updatePreviewField("expiration_date", e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                השתתפות עצמית בסיסית (₪)
              </label>
              <input
                type="number"
                min={0}
                required
                value={previewData.extracted_identity.base_deductible_ils}
                onChange={(e) =>
                  updatePreviewField("base_deductible_ils", Number(e.target.value))
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                תקרת כיסוי מקסימלית (₪)
              </label>
              <input
                type="number"
                min={0}
                required
                value={previewData.extracted_identity.max_coverage_limit_ils}
                onChange={(e) =>
                  updatePreviewField("max_coverage_limit_ils", Number(e.target.value))
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                תוספת נהג צעיר (₪)
              </label>
              <input
                type="number"
                min={0}
                value={previewData.extracted_identity.young_driver_extra_deductible_ils}
                onChange={(e) =>
                  updatePreviewField(
                    "young_driver_extra_deductible_ils",
                    Number(e.target.value)
                  )
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-800">
                <input
                  type="checkbox"
                  checked={previewData.extracted_identity.young_driver_covered}
                  onChange={(e) =>
                    updatePreviewField("young_driver_covered", e.target.checked)
                  }
                  className="accent-indigo-600"
                />
                כיסוי לנהג צעיר (&lt; 24)
              </label>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                תקופת אכשרה (ימים, בריאות)
              </label>
              <input
                type="number"
                min={0}
                value={previewData.extracted_identity.waiting_period_days ?? 0}
                onChange={(e) =>
                  updatePreviewField("waiting_period_days", Number(e.target.value))
                }
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                השתתפות עצמית נזקי צנרת (₪, דירה)
              </label>
              <input
                type="number"
                min={0}
                value={previewData.extracted_identity.water_damage_deductible_ils ?? ""}
                onChange={(e) =>
                  updatePreviewField(
                    "water_damage_deductible_ils",
                    e.target.value === "" ? null : Number(e.target.value)
                  )
                }
                placeholder="אופציונלי"
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="mt-5 flex justify-end gap-2.5">
            <button
              type="button"
              onClick={() => setPreviewData(null)}
              className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              בטל
            </button>
            <button
              type="submit"
              disabled={loadingAction}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {loadingAction && <Loader2 className="h-4 w-4 animate-spin" />}
              אשר ושמור פוליסה
            </button>
          </div>
        </form>
      )}

      {/* Policy Identity Card */}
      {selectedPolicy && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                <FileText className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  תעודת זהות פוליסה — {selectedPolicy.insurer_name}
                </h2>
                <p className="text-xs text-slate-500">
                  מספר פוליסה: {selectedPolicy.policy_number} | מבוטח:{" "}
                  {selectedPolicy.insured_name} | קובץ: {selectedPolicy.filename} (
                  {selectedPolicy.page_count} עמודים)
                </p>
              </div>
            </div>
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
              תוקף: {selectedPolicy.start_date} עד {selectedPolicy.expiration_date}
            </span>
          </div>

          <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="rounded-xl bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">השתתפות עצמית בסיסית</div>
              <div className="mt-1 text-base font-bold text-slate-900">
                {formatIls(selectedPolicy.base_deductible_ils)}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">נהג צעיר (&lt; 24)</div>
              <div className="mt-1 text-base font-bold text-slate-900">
                {selectedPolicy.young_driver_covered ? "מכוסה" : "לא מכוסה"}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">תוספת נהג צעיר</div>
              <div className="mt-1 text-base font-bold text-slate-900">
                {formatIls(selectedPolicy.young_driver_extra_deductible_ils)}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">תקרת כיסוי מקסימלית</div>
              <div className="mt-1 text-base font-bold text-slate-900">
                {formatIls(selectedPolicy.max_coverage_limit_ils)}
              </div>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-emerald-700">
                כיסויים עיקריים
              </h3>
              <div className="flex flex-wrap gap-2">
                {selectedPolicy.key_coverages.map((cov) => (
                  <span
                    key={cov}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800"
                  >
                    {cov}
                  </span>
                ))}
              </div>
            </div>
            <div>
              <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-rose-700">
                חריגים בולטים
              </h3>
              <div className="flex flex-wrap gap-2">
                {selectedPolicy.key_exclusions.map((exc) => (
                  <span
                    key={exc}
                    className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800"
                  >
                    {exc}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Coverage Question Form */}
      <form
        onSubmit={handleSubmitQuestion}
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h3 className="mb-3 text-base font-bold text-slate-900">
          בדיקת כיסוי וחישוב השתתפות עצמית
        </h3>

        <div className="mb-4 flex flex-wrap gap-2">
          {PRESET_SCENARIOS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setQuestion(preset.question);
                setDriverAge(preset.driverAge);
                setEstimatedDamage(preset.damage);
              }}
              className="rounded-full border border-indigo-200 bg-indigo-50/70 px-3 py-1.5 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100"
            >
              {preset.label}
            </button>
          ))}
        </div>

        <div className="space-y-4">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              שאלת המבוטח
            </label>
            <textarea
              rows={2}
              required
              minLength={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="לדוגמה: נהג בן 22 פגע ברכב חונה, מה הכיסוי וכמה אשלם?"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-600">
                גיל הנהג (אופציונלי)
              </label>
              <input
                type="number"
                min={16}
                max={120}
                value={driverAge}
                onChange={(e) => setDriverAge(e.target.value)}
                placeholder="למשל 22"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-600">
                נזק משוער בש"ח (אופציונלי)
              </label>
              <input
                type="number"
                min={0}
                value={estimatedDamage}
                onChange={(e) => setEstimatedDamage(e.target.value)}
                placeholder="למשל 10000"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-600">
                תאריך האירוע
              </label>
              <input
                type="date"
                value={incidentDate}
                onChange={(e) => setIncidentDate(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!selectedPolicy || loadingAsk}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
            >
              {loadingAsk ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ShieldCheck className="h-4 w-4" />
              )}
              נתח כיסוי וחשב שיפוי
            </button>
          </div>
        </div>
      </form>

      {/* Split Answer Display */}
      {answer && (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Panel 1: Grounded AI Analysis */}
          <div className="rounded-2xl border border-indigo-200 bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-indigo-600" />
                <h3 className="text-base font-bold text-slate-900">
                  ניתוח AI מבוסס סעיפים
                </h3>
              </div>
              <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
                ביטחון: {Math.round(answer.analysis.confidence_score * 100)}%
              </span>
            </div>

            <div className="mb-4">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold ${
                  answer.analysis.is_covered_by_text
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-rose-50 text-rose-700"
                }`}
              >
                {answer.analysis.is_covered_by_text ? (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    מכוסה לפי נוסח הפוליסה
                  </>
                ) : (
                  <>
                    <AlertTriangle className="h-3.5 w-3.5" />
                    לא מכוסה לפי נוסח הפוליסה
                  </>
                )}
              </span>
            </div>

            <p className="mb-4 text-sm leading-relaxed text-slate-800">
              {answer.analysis.plain_hebrew_explanation}
            </p>

            <div className="mb-4">
              <h4 className="mb-2 text-xs font-bold text-slate-600">
                ציטוטים מדויקים מהפוליסה
              </h4>
              <ul className="space-y-2">
                {answer.analysis.cited_clauses.map((clause, idx) => {
                  const verification = answer.analysis.verified_citations?.[idx];
                  const isVerified =
                    verification?.page_found && verification?.text_verified;
                  return (
                    <li
                      key={idx}
                      className="rounded-xl border border-indigo-100 bg-indigo-50/50 px-3 py-2 text-xs font-medium text-indigo-950"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span>{clause}</span>
                        {verification && (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                              isVerified
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {isVerified ? "מאומת מול המקור" : "דורש בדיקת עמוד"}
                          </span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>

            {answer.analysis.conditions_or_caveats.length > 0 && (
              <div>
                <h4 className="mb-1.5 text-xs font-bold text-slate-600">
                  תנאים וסייגים
                </h4>
                <ul className="list-inside list-disc space-y-1 text-xs text-slate-600">
                  {answer.analysis.conditions_or_caveats.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Panel 2: Deterministic Financial Breakdown */}
          <div className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Calculator className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-bold text-slate-900">
                  חישוב דטרמיניסטי ובדיקת תוקף
                </h3>
              </div>
              <span className="text-xs text-slate-400">{answer.latency_ms} ms</span>
            </div>

            {answer.financials.hard_stop_reason ? (
              <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-300 bg-rose-50 p-3.5 text-sm font-semibold text-rose-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{answer.financials.hard_stop_reason}</span>
              </div>
            ) : (
              <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm font-semibold text-emerald-800">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>הפוליסה בתוקף ועומדת בכללי הזכאות הדטרמיניסטיים</span>
              </div>
            )}

            {answer.financials.missing_context_warnings &&
              answer.financials.missing_context_warnings.length > 0 && (
                <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-900">
                  <div className="mb-1 flex items-center gap-1.5 font-bold">
                    <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                    <span>הנחות חישוב ופרמטרים חסרים:</span>
                  </div>
                  <ul className="list-inside list-disc space-y-1">
                    {answer.financials.missing_context_warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

            <div className="mb-4 grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="text-xs text-slate-500">השתתפות עצמית מחושבת</div>
                <div className="mt-1 text-xl font-extrabold text-slate-900">
                  {formatIls(answer.financials.calculated_deductible_ils)}
                </div>
              </div>
              <div className="rounded-xl bg-emerald-50 p-4">
                <div className="text-xs text-emerald-700">תשלום משוער מהמבטחת</div>
                <div className="mt-1 text-xl font-extrabold text-emerald-800">
                  {formatIls(answer.financials.estimated_insurer_payout_ils)}
                </div>
              </div>
            </div>

            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600">
                פירוט שלבי החישוב
              </h4>
              <ul className="space-y-1.5 text-xs text-slate-700">
                {(answer.financials.calculation_steps?.length
                  ? answer.financials.calculation_steps
                  : answer.financials.calculation_notes
                ).map((note, idx) => (
                  <li
                    key={idx}
                    className="rounded-lg bg-slate-50 px-3 py-2 font-medium"
                  >
                    {note}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

