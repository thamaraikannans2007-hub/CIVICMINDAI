import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  BrainCircuit,
  Camera,
  CheckCircle2,
  ClipboardList,
  Copy,
  FileText,
  Gavel,
  MapPin,
  MessageSquare,
  PlayCircle,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Upload,
  UserCheck,
  UserPlus,
  Users,
  XCircle,
} from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { ConfidencePill, PriorityBadge, StatusBadge, VerificationBadge } from "../../components/ui/Badges";
import { BeforeAfter } from "../../components/ui/ImageCompare";
import { EvidenceImage } from "../../components/ui/EvidenceImage";
import { Modal } from "../../components/ui/Modal";
import { Select, Textarea } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useNotifications } from "../../lib/notifications";
import type { ComplaintDetail, Department, VerificationRun } from "../../lib/types";
import { formatDate, hoursLabel, percent } from "../../lib/utils";

interface WorkloadRow {
  id: number;
  name: string;
  officer_id: string;
  designation: string;
  department: string | null;
  department_id: number | null;
  open_cases: number;
  high_priority: number;
}

type ActionKind = "additional" | "reject" | "assign" | "feedback-note" | null;

export function AdminComplaintDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user, isAdmin } = useAuth();
  const { pushToast } = useNotifications();
  const [complaint, setComplaint] = useState<ComplaintDetail | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [officers, setOfficers] = useState<WorkloadRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string>("");
  const [action, setAction] = useState<ActionKind>(null);
  const [note, setNote] = useState("");
  const [assignForm, setAssignForm] = useState({ department: "", officer: "" });
  const [remark, setRemark] = useState("");
  const [evidenceFiles, setEvidenceFiles] = useState<File[]>([]);
  const [resolutionDescription, setResolutionDescription] = useState("");
  const [verificationModal, setVerificationModal] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<ComplaintDetail>(`/api/complaints/${id}/`);
      setComplaint(data);
      setResolutionDescription(data.resolution_description || "");
      setAssignForm({ department: String(data.department ?? ""), officer: String(data.assigned_officer?.id ?? "") });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load this complaint.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  /**
   * Signed evidence URLs expire after an hour. When an image stops loading we
   * refetch the complaint for freshly signed links without a loading flash.
   */
  const refreshEvidence = useCallback(async () => {
    if (!id) return;
    try {
      const { data } = await api.get<ComplaintDetail>(`/api/complaints/${id}/`);
      setComplaint(data);
    } catch {
      // Keep the last good record on screen; the placeholder explains the image.
    }
  }, [id]);

  useEffect(() => {
    if (!isAdmin) return;
    api.get<Department[]>("/api/departments/", { params: { page_size: 50, active_only: "true" } }).then(({ data }) => setDepartments(data)).catch(() => undefined);
    api.get<WorkloadRow[]>("/api/assignments/workload/").then(({ data }) => setOfficers(data)).catch(() => undefined);
  }, [isAdmin]);

  const eligibleOfficers = useMemo(() => {
    const departmentId = Number(assignForm.department);
    if (!departmentId) return officers;
    return officers.filter((officer) => officer.department_id === departmentId);
  }, [officers, assignForm.department]);

  const act = async (label: string, request: () => Promise<unknown>, successMessage: string) => {
    setBusy(label);
    try {
      await request();
      pushToast("Done", successMessage, "success");
      await load();
      setAction(null);
      setNote("");
    } catch (err) {
      pushToast("Action failed", err instanceof ApiError ? err.message : "Please try again.", "error");
    } finally {
      setBusy("");
    }
  };

  const submitEvidence = async () => {
    if (!complaint) return;
    if (!evidenceFiles.length) {
      pushToast("Photographs required", "Attach at least one resolution photograph.", "error");
      return;
    }
    if (resolutionDescription.trim().length < 20) {
      pushToast("Description too short", "Describe the work completed (at least 20 characters).", "error");
      return;
    }
    setBusy("evidence");
    try {
      const form = new FormData();
      form.append("resolution_description", resolutionDescription.trim());
      evidenceFiles.forEach((file) => form.append("images", file));
      await api.upload(`/api/verification/complaints/${complaint.id}/submit-evidence/`, form);
      setEvidenceFiles([]);
      pushToast("Evidence uploaded", "Run AI verification next to compare before and after.", "success");
      await load();
    } catch (err) {
      pushToast("Upload failed", err instanceof ApiError ? err.message : "Please try again.", "error");
    } finally {
      setBusy("");
    }
  };

  const runVerification = async () => {
    if (!complaint) return;
    setBusy("verify");
    try {
      const { data } = await api.post<VerificationRun>(`/api/verification/complaints/${complaint.id}/run/`);
      pushToast(
        `AI verification: ${data.status_label}`,
        `Calibrated confidence ${percent(data.confidence)}. Officer approval is still required.`,
        data.status === "NOT_RESOLVED" ? "error" : "success",
      );
      await load();
    } catch (err) {
      pushToast("Verification failed", err instanceof ApiError ? err.message : "Please try again.", "error");
    } finally {
      setBusy("");
    }
  };

  const decide = async (decision: "APPROVE" | "ADDITIONAL_WORK" | "REJECT", decisionNote = "") => {
    if (!complaint) return;
    setBusy(decision);
    try {
      await api.post(`/api/verification/complaints/${complaint.id}/decision/`, { decision, note: decisionNote });
      pushToast(
        decision === "APPROVE" ? "Resolution approved" : decision === "ADDITIONAL_WORK" ? "Additional work requested" : "Resolution rejected",
        "The citizen has been notified.",
        "success",
      );
      setVerificationModal(false);
      await load();
    } catch (err) {
      pushToast("Decision failed", err instanceof ApiError ? err.message : "Please try again.", "error");
    } finally {
      setBusy("");
    }
  };

  const reviewDuplicate = async (suggestionId: number, status: "CONFIRMED" | "DISMISSED") => {
    if (!complaint) return;
    try {
      await api.post(`/api/complaints/${complaint.id}/duplicates/review/`, { suggestion: suggestionId, status });
      pushToast("Duplicate review saved", `Marked as ${status.toLowerCase()}.`, "success");
      await load();
    } catch (err) {
      pushToast("Could not save review", err instanceof ApiError ? err.message : "Please try again.", "error");
    }
  };

  if (loading) return <LoadingBlock label="Loading case file…" rows={6} />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!complaint) return <EmptyState title="Complaint not found" />;

  const citizenImages = complaint.images.filter((image) => image.kind === "CITIZEN");
  const resolutionImages = complaint.images.filter((image) => image.kind === "RESOLUTION");
  const latestRun = complaint.verification_runs[0];
  const drivers = complaint.ai_priority_explanation?.explanation?.top_drivers ?? [];
  const isAssignedToMe = complaint.assigned_officer?.id === user?.id;
  // Officers can work every department explicitly attached to their account.
  const inDepartment =
    user?.role === "SUPER_ADMIN" ||
    !complaint.department ||
    complaint.department === user?.department ||
    Boolean(user?.departments?.includes(complaint.department));
  const canAct = ["OFFICER", "DEPARTMENT_ADMIN", "SUPER_ADMIN"].includes(user?.role ?? "") && inDepartment;
  const canAccept =
    ["DEPARTMENT_ASSIGNED", "OFFICER_ASSIGNED"].includes(complaint.status) &&
    (isAssignedToMe || !complaint.assigned_officer);
  const canInvestigate = ["ACCEPTED", "ADDITIONAL_WORK_REQUESTED"].includes(complaint.status);
  const canSubmitEvidence = ["INVESTIGATION", "ADDITIONAL_WORK_REQUESTED", "AI_VERIFIED"].includes(complaint.status);
  const canDecide = latestRun && ["RESOLUTION_SUBMITTED", "AI_VERIFIED"].includes(complaint.status);

  return (
    <div>
      <Link to="/admin/complaints" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-ink-500 hover:text-ink-800">
        <ArrowLeft className="h-4 w-4" /> Back to complaints
      </Link>

      <PageHeader
        eyebrow={`Case file ${complaint.complaint_id}`}
        title={complaint.title}
        description={`${complaint.category_label} · ${complaint.citizen.display_name} · submitted ${formatDate(complaint.created_at, true)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={complaint.status} label={complaint.status_label} />
            <PriorityBadge priority={complaint.priority} label={complaint.priority_label} />
            {complaint.is_overdue && (
              <span className="rounded-full bg-rose-50 px-2.5 py-1 text-[10px] font-bold uppercase text-rose-700 ring-1 ring-inset ring-rose-200">
                SLA breached
              </span>
            )}
            <button className="btn-ghost btn-sm" onClick={() => void load()}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
        }
      />

      {!inDepartment && (
        <div className="mb-5 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <ShieldCheck className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <p>
            <span className="font-semibold">Read-only case.</span> This complaint belongs to{" "}
            {complaint.department_name ?? "another department"}. Only officers of that department (or a Super Admin) can
            action it.
          </p>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.5fr_1fr]">
        <div className="space-y-6">
          {/* Complaint + AI */}
          <section className="card-pad">
            <h2 className="h3 flex items-center gap-2">
              <FileText className="h-4 w-4 text-civic-700" /> Complaint
            </h2>
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-ink-700">{complaint.description}</p>

            <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div className="rounded-xl bg-civic-50 p-3.5">
                <p className="text-[11px] font-bold uppercase tracking-wide text-civic-700">AI summary</p>
                <p className="mt-1 text-sm text-ink-800">{complaint.ai_summary || "Not available"}</p>
              </div>
              <div className="rounded-xl bg-teal-50 p-3.5">
                <p className="text-[11px] font-bold uppercase tracking-wide text-teal-700">Routing</p>
                <p className="mt-1 text-sm text-ink-800">
                  {complaint.recommended_department_name ?? "—"} · {complaint.department_name ?? "unassigned"}
                </p>
                <ConfidencePill value={complaint.routing_confidence} />
              </div>
            </div>

            {drivers.length > 0 && (
              <div className="mt-3">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Priority drivers</p>
                <ul className="mt-1.5 flex flex-wrap gap-2">
                  {drivers.slice(0, 6).map((driver) => (
                    <li key={driver.feature} className="rounded-full bg-ink-100 px-2.5 py-1 text-[11px] font-medium text-ink-700">
                      {driver.feature.replace("signal:", "").replaceAll("_", " ")}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Location</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.location_text}</dd>
                <dd className="text-xs text-ink-500">{complaint.address}</dd>
                {complaint.latitude && complaint.longitude && (
                  <a
                    className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-civic-700 hover:underline"
                    href={`https://www.openstreetmap.org/?mlat=${complaint.latitude}&mlon=${complaint.longitude}#map=18/${complaint.latitude}/${complaint.longitude}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <MapPin className="h-3 w-3" /> Open map
                  </a>
                )}
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Citizen</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.citizen.display_name}</dd>
                <dd className="text-xs text-ink-500">{complaint.citizen.email ?? "—"}</dd>
                <dd className="text-xs text-ink-500">{complaint.citizen.mobile ?? ""}</dd>
              </div>
            </dl>

            {citizenImages.length > 0 && (
              <div className="mt-4">
                <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-ink-400">Original photographs</p>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {citizenImages.map((image) => (
                    <a key={image.id} href={image.url ?? "#"} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg border border-ink-200">
                      <EvidenceImage
                        src={image.url}
                        contentSrc={image.content_url}
                        alt={image.caption || "Complaint photograph"}
                        className="h-28 w-full object-cover"
                        onExpired={refreshEvidence}
                      />
                    </a>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* Officer actions */}
          {canAct && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <Gavel className="h-4 w-4 text-civic-700" /> Case actions
              </h2>
              <p className="mt-1 text-xs text-ink-500">
                Status transitions are validated by the backend state machine — invalid actions are rejected.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                {canAccept && (
                  <button
                    className="btn-primary btn-sm"
                    disabled={busy === "accept"}
                    onClick={() => void act("accept", () => api.post(`/api/complaints/${complaint.id}/accept/`), "Complaint accepted.")}
                  >
                    {busy === "accept" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <UserCheck className="h-3.5 w-3.5" />} Accept complaint
                  </button>
                )}
                {canInvestigate && (
                  <button
                    className="btn-accent btn-sm"
                    disabled={busy === "investigate"}
                    onClick={() => void act("investigate", () => api.post(`/api/complaints/${complaint.id}/investigate/`), "Investigation started.")}
                  >
                    {busy === "investigate" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <PlayCircle className="h-3.5 w-3.5" />} Start investigation
                  </button>
                )}
                {canDecide && (
                  <button className="btn-primary btn-sm" onClick={() => setVerificationModal(true)}>
                    <ShieldCheck className="h-3.5 w-3.5" /> Review verification
                  </button>
                )}
                {["INVESTIGATION", "AI_VERIFIED"].includes(complaint.status) && (
                  <button className="btn-ghost btn-sm text-amber-700" onClick={() => setAction("additional")}>
                    <MessageSquare className="h-3.5 w-3.5" /> Request additional work
                  </button>
                )}
                {isAdmin && (
                  <button className="btn-ghost btn-sm" onClick={() => setAction("assign")}>
                    <UserPlus className="h-3.5 w-3.5" /> Reassign
                  </button>
                )}
                {!["COMPLETED", "REJECTED"].includes(complaint.status) && (
                  <button className="btn-ghost btn-sm text-rose-600" onClick={() => setAction("reject")}>
                    <XCircle className="h-3.5 w-3.5" /> Reject complaint
                  </button>
                )}
              </div>
            </section>
          )}

          {/* Resolution evidence */}
          {canAct && (canSubmitEvidence || resolutionImages.length > 0) && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <Camera className="h-4 w-4 text-teal-600" /> Resolution evidence
              </h2>
              <p className="mt-1 text-xs text-ink-500">
                {complaint.evidence_required
                  ? "Photographic evidence is mandatory for this category before verification."
                  : "Evidence is recommended for this category."}
              </p>

              {resolutionImages.length > 0 && (
                <div className="mt-4">
                  <BeforeAfter
                    before={latestRun ? latestRun.before_image_url : citizenImages[0]?.url ?? null}
                    after={latestRun ? latestRun.after_image_url : resolutionImages[0]?.url ?? null}
                    beforeContentSrc={latestRun ? latestRun.before_image_content_url : citizenImages[0]?.content_url ?? null}
                    afterContentSrc={latestRun ? latestRun.after_image_content_url : resolutionImages[0]?.content_url ?? null}
                    onImageError={refreshEvidence}
                  />
                </div>
              )}

              {canSubmitEvidence && (
                <div className="mt-4 space-y-3 rounded-xl border border-ink-200 p-4">
                  <Textarea
                    label="What work was completed?"
                    value={resolutionDescription}
                    onChange={(event) => setResolutionDescription(event.target.value)}
                    placeholder="The waste was removed, the area was disinfected and a new bin was installed."
                    hint="Minimum 20 characters. This text is shown to the citizen."
                  />
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-ink-300 px-4 py-3 text-sm font-medium text-ink-600 hover:border-teal-400 hover:bg-teal-50/40">
                    <Upload className="h-4 w-4" />
                    {evidenceFiles.length ? `${evidenceFiles.length} photograph(s) selected` : "Attach completion photographs"}
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      multiple
                      className="sr-only"
                      onChange={(event) => setEvidenceFiles(Array.from(event.target.files ?? []).slice(0, 6))}
                    />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <button className="btn-accent btn-sm" onClick={() => void submitEvidence()} disabled={busy === "evidence"}>
                      {busy === "evidence" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <Upload className="h-3.5 w-3.5" />} Submit evidence
                    </button>
                    {complaint.status === "RESOLUTION_SUBMITTED" && (
                      <button className="btn-primary btn-sm" onClick={() => void runVerification()} disabled={busy === "verify"}>
                        {busy === "verify" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <ShieldCheck className="h-3.5 w-3.5" />} Run AI verification
                      </button>
                    )}
                  </div>
                </div>
              )}

              {complaint.status === "RESOLUTION_SUBMITTED" && (
                <button className="btn-primary btn-sm mt-3" onClick={() => void runVerification()} disabled={busy === "verify"}>
                  {busy === "verify" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <ShieldCheck className="h-3.5 w-3.5" />} Run AI verification
                </button>
              )}
            </section>
          )}

          {/* Verification result */}
          {latestRun && (
            <section className="card-pad">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="h3 flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-civic-700" /> AI verification result
                </h2>
                <VerificationBadge status={latestRun.status} label={latestRun.status_label} />
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl bg-rose-50 p-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-rose-700">Before</p>
                  <p className="mt-1 text-sm text-rose-900">{latestRun.issue_before}</p>
                </div>
                <div className="rounded-xl bg-emerald-50 p-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-emerald-700">After</p>
                  <p className="mt-1 text-sm text-emerald-900">{latestRun.issue_after}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-ink-500">
                <ConfidencePill value={latestRun.confidence} />
                <span>Model {latestRun.model_version}</span>
                {latestRun.requires_human_review && <span className="font-semibold text-amber-700">Human review required</span>}
              </div>
              <p className="mt-3 text-sm text-ink-700">{latestRun.visual_comparison}</p>
              <p className="mt-2 text-xs leading-relaxed text-ink-500">{latestRun.explanation}</p>
              {latestRun.quality_flags?.length > 0 && (
                <p className="mt-2 text-xs font-medium text-amber-700">Quality flags: {latestRun.quality_flags.join(", ")}</p>
              )}
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-ink-600 sm:grid-cols-4">
                {Object.entries(latestRun.metrics ?? {})
                  .filter(([key]) =>
                    [
                      "defect_persistence",
                      "defect_area_before",
                      "defect_area_after",
                      "defect_change",
                      "ssim",
                      "change_magnitude",
                    ].includes(key),
                  )
                  .map(([key, value]) => (
                    <div key={key} className="rounded-lg bg-ink-50 p-2">
                      <p className="font-semibold uppercase tracking-wide text-ink-400">{key.replaceAll("_", " ")}</p>
                      <p className="font-mono text-ink-800">{typeof value === "number" ? value.toFixed(3) : String(value)}</p>
                    </div>
                  ))}
              </div>
              {canDecide && (
                <div className="mt-4 flex flex-wrap gap-2">
                  <button className="btn-accent btn-sm" onClick={() => void decide("APPROVE")} disabled={busy === "APPROVE"}>
                    {busy === "APPROVE" ? <Spinner className="h-3.5 w-3.5 text-white" /> : <CheckCircle2 className="h-3.5 w-3.5" />} Approve resolution
                  </button>
                  <button className="btn-ghost btn-sm text-amber-700" onClick={() => setAction("additional")}>
                    <MessageSquare className="h-3.5 w-3.5" /> Request additional work
                  </button>
                </div>
              )}
            </section>
          )}

          {/* Duplicates */}
          {complaint.duplicate_suggestions.length > 0 && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <Copy className="h-4 w-4 text-civic-700" /> Possible duplicate reports
              </h2>
              <p className="mt-1 text-xs text-ink-500">
                Found with embeddings, cosine similarity, category agreement and geographic proximity. Both submissions are
                always preserved.
              </p>
              <ul className="mt-3 space-y-2">
                {complaint.duplicate_suggestions.map((suggestion) => (
                  <li key={suggestion.id} className="rounded-xl border border-ink-200 p-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <Link to={`/admin/complaints/${suggestion.candidate_pk}`} className="text-sm font-semibold text-civic-700 hover:underline">
                          {suggestion.candidate_code}
                        </Link>
                        <p className="truncate text-sm text-ink-800">{suggestion.candidate_title}</p>
                        <p className="text-[11px] text-ink-500">
                          similarity {percent(suggestion.similarity)} · score {percent(suggestion.combined_score)} ·{" "}
                          {suggestion.category_match ? "same category" : "different category"}
                          {suggestion.distance_m !== null ? ` · ${Math.round(suggestion.distance_m)} m apart` : ""}
                        </p>
                      </div>
                      {suggestion.status === "PENDING" ? (
                        <div className="flex gap-1.5">
                          <button className="btn-ghost btn-sm" onClick={() => void reviewDuplicate(suggestion.id, "CONFIRMED")}>
                            Confirm
                          </button>
                          <button className="btn-ghost btn-sm" onClick={() => void reviewDuplicate(suggestion.id, "DISMISSED")}>
                            Dismiss
                          </button>
                        </div>
                      ) : (
                        <span className="rounded-full bg-ink-100 px-2.5 py-1 text-[10px] font-bold uppercase text-ink-600">
                          {suggestion.status}
                        </span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Remarks */}
          {canAct && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-civic-700" /> Internal remarks
              </h2>
              <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                <input
                  className="input"
                  placeholder="Add an internal note (not visible to the citizen)"
                  value={remark}
                  onChange={(event) => setRemark(event.target.value)}
                />
                <button
                  className="btn-ghost"
                  disabled={!remark.trim() || busy === "remark"}
                  onClick={() =>
                    void act(
                      "remark",
                      () => api.post(`/api/complaints/${complaint.id}/remarks/`, { body: remark, is_internal: true }),
                      "Remark added.",
                    ).then(() => setRemark(""))
                  }
                >
                  {busy === "remark" ? <Spinner className="h-4 w-4" /> : <MessageSquare className="h-4 w-4" />} Add
                </button>
              </div>
              <ul className="mt-3 space-y-2">
                {complaint.remarks.length === 0 && <li className="text-sm text-ink-500">No remarks yet.</li>}
                {complaint.remarks.map((item) => (
                  <li key={item.id} className="rounded-lg bg-ink-50 p-3 text-sm">
                    <p className="text-ink-800">{item.body}</p>
                    <p className="mt-1 text-[11px] text-ink-500">
                      {item.officer_name ?? "Officer"} · {formatDate(item.created_at, true)}
                      {item.is_internal ? " · internal" : ""}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <aside className="space-y-6">
          <section className="card-pad">
            <h2 className="h3">Assignment</h2>
            <dl className="mt-3 space-y-2.5 text-sm">
              {[
                ["Department", complaint.department_name ?? "Unassigned"],
                ["Officer", complaint.assigned_officer?.display_name ?? "Not assigned"],
                ["Officer ID", complaint.assigned_officer?.officer_id ?? "—"],
                ["Approved by", complaint.approved_by ?? "—"],
                ["Completed", complaint.completed_at ? formatDate(complaint.completed_at, true) : "—"],
                ["Resolution time", hoursLabel(complaint.resolution_hours)],
                ["SLA due", formatDate(complaint.sla_due_at, true)],
                ["Reopened", `${complaint.reopened_count} time(s)`],
              ].map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-3">
                  <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">{label}</dt>
                  <dd className="text-right text-ink-800">{value}</dd>
                </div>
              ))}
            </dl>
            {complaint.assignments.length > 0 && (
              <div className="mt-4">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Assignment history</p>
                <ul className="mt-2 space-y-2">
                  {complaint.assignments.map((assignment) => (
                    <li key={assignment.id} className="rounded-lg border border-ink-200 p-2.5 text-[11px] text-ink-600">
                      <p className="font-semibold text-ink-800">
                        {assignment.department}
                        {assignment.officer ? ` · ${assignment.officer}` : ""}
                      </p>
                      <p>
                        {assignment.source} · {formatDate(assignment.created_at, true)}
                        {assignment.is_active ? " · active" : ""}
                      </p>
                      {assignment.reason && <p className="mt-0.5 text-ink-500">{assignment.reason}</p>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          <section className="card-pad">
            <h2 className="h3 flex items-center gap-2">
              <ClipboardList className="h-4 w-4 text-civic-700" /> Status history
            </h2>
            <ul className="mt-3 space-y-3">
              {complaint.history.map((entry) => (
                <li key={entry.id} className="border-l-2 border-ink-200 pl-3">
                  <p className="text-xs font-semibold text-ink-800">{entry.status_label}</p>
                  <p className="text-[11px] text-ink-500">
                    {formatDate(entry.created_at, true)} · {entry.actor_name ?? "Civic Mind AI"}
                  </p>
                  {entry.note && <p className="mt-0.5 text-[11px] text-ink-500">{entry.note}</p>}
                </li>
              ))}
            </ul>
          </section>

          <section className="card-pad">
            <h2 className="h3 flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-civic-700" /> Model versions
            </h2>
            <ul className="mt-2 space-y-1 text-[11px] text-ink-600">
              {Object.entries(complaint.ai_model_versions ?? {}).map(([key, value]) => (
                <li key={key} className="flex justify-between gap-2">
                  <span className="capitalize text-ink-500">{key}</span>
                  <span className="truncate font-mono">{value || "—"}</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 flex items-start gap-1.5 text-[11px] text-ink-500">
              <Sparkles className="mt-0.5 h-3 w-3 flex-shrink-0 text-teal-600" /> Predictions are stored with the complaint
              and never recomputed on read.
            </p>
          </section>

          {complaint.feedbacks.length > 0 && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <Users className="h-4 w-4 text-civic-700" /> Citizen feedback
              </h2>
              <ul className="mt-2 space-y-2">
                {complaint.feedbacks.map((feedback) => (
                  <li key={feedback.id} className="rounded-lg border border-ink-200 p-2.5 text-xs">
                    <p className="font-semibold text-ink-800">
                      {feedback.satisfied ? "Satisfied" : "Reported unresolved"} · {formatDate(feedback.created_at, true)}
                    </p>
                    {feedback.message && <p className="mt-1 text-ink-600">{feedback.message}</p>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </aside>
      </div>

      {/* Action modals */}
      <Modal
        open={action === "assign"}
        title="Reassign complaint"
        description="Change the department or the responsible officer. Both changes are recorded in the assignment history."
        onClose={() => setAction(null)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setAction(null)}>Cancel</button>
            <button
              className="btn-primary"
              disabled={busy === "assign"}
              onClick={() =>
                void act(
                  "assign",
                  () =>
                    api.post(`/api/complaints/${complaint.id}/reassign/`, {
                      department: assignForm.department || null,
                      officer: assignForm.officer || null,
                      reason: note,
                    }),
                  "Complaint reassigned.",
                )
              }
            >
              {busy === "assign" && <Spinner className="h-4 w-4 text-white" />} Save assignment
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <Select
            label="Department"
            value={assignForm.department}
            onChange={(event) => setAssignForm({ department: event.target.value, officer: "" })}
          >
            <option value="">Keep current department</option>
            {departments.map((department) => (
              <option key={department.id} value={department.id}>
                {department.name}
              </option>
            ))}
          </Select>
          <Select
            label="Officer"
            value={assignForm.officer}
            onChange={(event) => setAssignForm({ ...assignForm, officer: event.target.value })}
            hint="Only officers in the selected department are listed."
          >
            <option value="">Keep current officer</option>
            {eligibleOfficers.map((officer) => (
              <option key={officer.id} value={officer.id}>
                {officer.name} · {officer.officer_id} ({officer.open_cases} open)
              </option>
            ))}
          </Select>
          <Textarea label="Reason" value={note} onChange={(event) => setNote(event.target.value)} placeholder="Nearest field engineer with capacity." />
        </div>
      </Modal>

      <Modal
        open={action === "additional"}
        title="Request additional work"
        description="The complaint returns to the department. The citizen is told that more work is required."
        onClose={() => setAction(null)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setAction(null)}>Cancel</button>
            <button
              className="btn-primary"
              disabled={busy === "additional" || !note.trim()}
              onClick={() =>
                void act(
                  "additional",
                  () => api.post(`/api/complaints/${complaint.id}/request-work/`, { note }),
                  "Additional work requested.",
                )
              }
            >
              {busy === "additional" && <Spinner className="h-4 w-4 text-white" />} Request work
            </button>
          </>
        }
      >
        <Textarea
          label="What additional work is required?"
          required
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Waste is still visible near the gate; the bin needs to be replaced."
        />
      </Modal>

      <Modal
        open={action === "reject"}
        title="Reject complaint"
        description="Rejecting closes the case without a resolution. The citizen is notified with your reason."
        onClose={() => setAction(null)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setAction(null)}>Cancel</button>
            <button
              className="btn-danger"
              disabled={busy === "reject" || !note.trim()}
              onClick={() =>
                void act("reject", () => api.post(`/api/complaints/${complaint.id}/reject/`, { reason: note }), "Complaint rejected.")
              }
            >
              {busy === "reject" && <Spinner className="h-4 w-4 text-white" />} Reject complaint
            </button>
          </>
        }
      >
        <Textarea label="Reason for rejection" required value={note} onChange={(event) => setNote(event.target.value)} />
      </Modal>

      <Modal
        open={verificationModal}
        title="Review AI verification"
        description="You retain final approval authority. AI never closes a complaint on its own."
        onClose={() => setVerificationModal(false)}
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setVerificationModal(false)}>Close</button>
            <button className="btn-ghost text-amber-700" onClick={() => void decide("ADDITIONAL_WORK", note || "Additional work required.")}>
              Request additional work
            </button>
            <button className="btn-accent" disabled={busy === "APPROVE"} onClick={() => void decide("APPROVE", note)}>
              {busy === "APPROVE" ? <Spinner className="h-4 w-4 text-white" /> : <CheckCircle2 className="h-4 w-4" />} Approve resolution
            </button>
          </>
        }
      >
        {latestRun ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <VerificationBadge status={latestRun.status} label={latestRun.status_label} />
              <ConfidencePill value={latestRun.confidence} />
              <span className="text-xs text-ink-500">{latestRun.requires_human_review ? "Human review required" : "High-confidence result"}</span>
            </div>
            <BeforeAfter
              before={latestRun.before_image_url}
              after={latestRun.after_image_url}
              beforeContentSrc={latestRun.before_image_content_url}
              afterContentSrc={latestRun.after_image_content_url}
              onImageError={refreshEvidence}
            />
            <p className="text-sm text-ink-700">{latestRun.visual_comparison}</p>
            <p className="text-xs leading-relaxed text-ink-500">{latestRun.explanation}</p>
            <Textarea
              label="Review note (optional, stored with the verification report)"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Verified on site with the ward supervisor."
            />
          </div>
        ) : (
          <p className="text-sm text-ink-500">No verification has been run for this complaint yet.</p>
        )}
      </Modal>
    </div>
  );
}
