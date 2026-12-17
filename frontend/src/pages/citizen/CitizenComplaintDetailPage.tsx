import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  BrainCircuit,
  Camera,
  CheckCircle2,
  ClipboardList,
  ImagePlus,
  MapPin,
  MessageSquare,
  RefreshCw,
  Route,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { TrackingTimeline } from "../../components/ui/Data";
import { ConfidencePill, PriorityBadge, StatusBadge, VerificationBadge } from "../../components/ui/Badges";
import { BeforeAfter } from "../../components/ui/ImageCompare";
import { EvidenceImage } from "../../components/ui/EvidenceImage";
import { Modal } from "../../components/ui/Modal";
import { Textarea } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useNotifications } from "../../lib/notifications";
import type { ComplaintDetail, Tracking } from "../../lib/types";
import { formatDate, hoursLabel, percent } from "../../lib/utils";

export function CitizenComplaintDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { pushToast } = useNotifications();
  const [complaint, setComplaint] = useState<ComplaintDetail | null>(null);
  const [tracking, setTracking] = useState<Tracking | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [feedbackSatisfied, setFeedbackSatisfied] = useState(true);
  const [feedbackMessage, setFeedbackMessage] = useState("");
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const [detail, track] = await Promise.all([
        api.get<ComplaintDetail>(`/api/complaints/${id}/`),
        api.get<Tracking>(`/api/complaints/${id}/tracking/`),
      ]);
      setComplaint(detail.data);
      setTracking(track.data);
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
   * refetch the complaint for freshly signed links, without flashing the page
   * back to its loading skeleton.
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

  const submitFeedback = async () => {
    if (!complaint) return;
    setFeedbackSubmitting(true);
    try {
      const { data } = await api.post<{ complaint_status: string }>(`/api/complaints/${complaint.id}/feedback/`, {
        satisfied: feedbackSatisfied,
        message: feedbackMessage.trim(),
        reopen: !feedbackSatisfied,
      });
      pushToast(
        feedbackSatisfied ? "Thank you for confirming" : "Complaint reopened",
        feedbackSatisfied
          ? "Your feedback has been recorded for the department."
          : "The department has been notified and will re-investigate.",
        "success",
      );
      setFeedbackOpen(false);
      setFeedbackMessage("");
      if (data.complaint_status) await load();
    } catch (err) {
      pushToast("Could not submit feedback", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setFeedbackSubmitting(false);
    }
  };

  const addPhotos = async (event: React.ChangeEvent<HTMLInputElement>) => {
    if (!complaint) return;
    const selected = Array.from(event.target.files ?? []);
    if (!selected.length) return;
    setUploading(true);
    try {
      const form = new FormData();
      selected.forEach((file) => form.append("images", file));
      await api.upload(`/api/complaints/${complaint.id}/images/`, form);
      pushToast("Photographs added", "Your additional evidence is now attached.", "success");
      await load();
    } catch (err) {
      pushToast("Upload failed", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  };

  if (loading) return <LoadingBlock label="Loading complaint…" rows={6} />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!complaint) return <EmptyState title="Complaint not found" />;

  const citizenImages = complaint.images.filter((image) => image.kind === "CITIZEN");
  const resolutionImages = complaint.images.filter((image) => image.kind === "RESOLUTION");
  const latestRun = complaint.verification_runs[0];
  const drivers = complaint.ai_priority_explanation?.explanation?.top_drivers ?? [];
  const canAddPhotos = !["COMPLETED", "REJECTED"].includes(complaint.status) && citizenImages.length < 8;

  return (
    <div>
      <Link to="/citizen/complaints" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-ink-500 hover:text-ink-800">
        <ArrowLeft className="h-4 w-4" /> Back to my complaints
      </Link>

      <PageHeader
        eyebrow={`Complaint ${complaint.complaint_id}`}
        title={complaint.title}
        description={`${complaint.category_label} · submitted ${formatDate(complaint.created_at, true)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={complaint.status} label={complaint.status_label} />
            <PriorityBadge priority={complaint.priority} label={complaint.priority_label} />
            <button className="btn-ghost btn-sm" onClick={() => void load()}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[1.45fr_1fr]">
        <div className="space-y-6">
          {/* Original complaint */}
          <section className="card-pad">
            <h2 className="h3 flex items-center gap-2">
              <ClipboardList className="h-4 w-4 text-civic-700" /> Original complaint
            </h2>
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-ink-700">{complaint.description}</p>
            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Location</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.location_text}</dd>
                <dd className="text-xs text-ink-500">{complaint.address}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Ward / landmark</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.ward || "—"}</dd>
                <dd className="text-xs text-ink-500">{complaint.landmark || "No landmark given"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Department</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.department_name ?? "Routing in progress"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">Officer</dt>
                <dd className="mt-0.5 text-ink-800">{complaint.assigned_officer?.display_name ?? "Not assigned yet"}</dd>
                <dd className="text-xs text-ink-500">{complaint.assigned_officer?.designation ?? ""}</dd>
              </div>
            </dl>

            {complaint.latitude && complaint.longitude && (
              <a
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-civic-700 hover:underline"
                href={`https://www.openstreetmap.org/?mlat=${complaint.latitude}&mlon=${complaint.longitude}#map=18/${complaint.latitude}/${complaint.longitude}`}
                target="_blank"
                rel="noreferrer"
              >
                <MapPin className="h-3.5 w-3.5" /> View location on the map
              </a>
            )}

            {citizenImages.length > 0 && (
              <div className="mt-5">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-400">Your photographs</p>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {citizenImages.map((image) => (
                    <a key={image.id} href={image.url ?? "#"} target="_blank" rel="noreferrer" className="group overflow-hidden rounded-lg border border-ink-200">
                      <EvidenceImage
                        src={image.url}
                        contentSrc={image.content_url}
                        alt={image.caption || "Complaint photograph"}
                        className="h-28 w-full object-cover transition group-hover:scale-105"
                        onExpired={refreshEvidence}
                      />
                    </a>
                  ))}
                </div>
              </div>
            )}

            {canAddPhotos && (
              <label className="mt-4 inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-civic-700 hover:underline">
                {uploading ? <Spinner className="h-3.5 w-3.5" /> : <ImagePlus className="h-3.5 w-3.5" />}
                {uploading ? "Uploading…" : "Add more photographs"}
                <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" onChange={addPhotos} disabled={uploading} />
              </label>
            )}
          </section>

          {/* AI analysis */}
          <section className="card-pad">
            <h2 className="h3 flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-civic-700" /> AI analysis
            </h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-ink-200 p-3.5">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Classification</p>
                <p className="mt-1 text-sm font-semibold text-ink-900">{complaint.ai_category || complaint.category}</p>
                <div className="mt-1.5">
                  <ConfidencePill value={complaint.ai_category_confidence} />
                </div>
              </div>
              <div className="rounded-xl border border-ink-200 p-3.5">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Priority prediction</p>
                <div className="mt-1 flex items-center gap-2">
                  <PriorityBadge priority={complaint.priority} label={complaint.priority_label} />
                  <ConfidencePill value={complaint.ai_priority_confidence} />
                </div>
              </div>
              <div className="rounded-xl border border-ink-200 p-3.5 sm:col-span-2">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Department routing</p>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-sm font-semibold text-ink-900">
                  <Route className="h-3.5 w-3.5 text-teal-600" />
                  {complaint.recommended_department_name ?? complaint.department_name ?? "Pending"}
                  <ConfidencePill value={complaint.routing_confidence} />
                </p>
              </div>
            </div>

            {complaint.ai_summary && (
              <div className="mt-4 rounded-xl bg-teal-50 p-4">
                <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide text-teal-700">
                  <Sparkles className="h-3.5 w-3.5" /> AI summary
                </p>
                <p className="mt-1.5 text-sm leading-relaxed text-teal-900">{complaint.ai_summary}</p>
              </div>
            )}

            {drivers.length > 0 && (
              <div className="mt-4">
                <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Why this priority?</p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {drivers.slice(0, 5).map((driver) => (
                    <li key={driver.feature} className="rounded-full bg-ink-100 px-2.5 py-1 text-[11px] font-medium text-ink-700">
                      {driver.feature.replace("signal:", "").replaceAll("_", " ")}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {complaint.ai_error && (
              <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
                AI processing note: {complaint.ai_error}
              </p>
            )}
          </section>

          {/* Resolution */}
          {(resolutionImages.length > 0 || complaint.resolution_description) && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <Camera className="h-4 w-4 text-teal-600" /> Government resolution
              </h2>
              <p className="mt-1 text-xs text-ink-500">
                {complaint.resolution_submitted_at
                  ? `Evidence submitted ${formatDate(complaint.resolution_submitted_at, true)}`
                  : "Evidence submitted"}
              </p>
              <div className="mt-4">
                <BeforeAfter
                  before={citizenImages[0]?.url ?? null}
                  after={resolutionImages[0]?.url ?? null}
                  beforeContentSrc={citizenImages[0]?.content_url ?? null}
                  afterContentSrc={resolutionImages[0]?.content_url ?? null}
                  onImageError={refreshEvidence}
                />
              </div>
              {complaint.resolution_description && (
                <div className="mt-4 rounded-xl border border-ink-200 p-4">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Officer's description</p>
                  <p className="mt-1 text-sm leading-relaxed text-ink-700">{complaint.resolution_description}</p>
                </div>
              )}
              {resolutionImages.length > 1 && (
                <div className="mt-3 grid grid-cols-3 gap-2">
                  {resolutionImages.slice(1).map((image) => (
                    <a key={image.id} href={image.url ?? "#"} target="_blank" rel="noreferrer" className="overflow-hidden rounded-lg border border-ink-200">
                      <EvidenceImage
                        src={image.url}
                        contentSrc={image.content_url}
                        alt="Resolution photograph"
                        className="h-20 w-full object-cover"
                        onExpired={refreshEvidence}
                      />
                    </a>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* Verification */}
          {latestRun && (
            <section className="card-pad">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="h3 flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-civic-700" /> AI verification
                </h2>
                <VerificationBadge status={latestRun.status} label={latestRun.status_label} />
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl bg-rose-50 p-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-rose-700">Issue before</p>
                  <p className="mt-1 text-sm text-rose-900">{latestRun.issue_before}</p>
                </div>
                <div className="rounded-xl bg-emerald-50 p-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-emerald-700">Issue after</p>
                  <p className="mt-1 text-sm text-emerald-900">{latestRun.issue_after}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <ConfidencePill value={latestRun.confidence} />
                <span className="text-xs text-ink-500">Model {latestRun.model_version}</span>
                {latestRun.requires_human_review && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-amber-700 ring-1 ring-inset ring-amber-200">
                    <TriangleAlert className="h-3 w-3" /> Human review required
                  </span>
                )}
              </div>
              <p className="mt-3 text-sm leading-relaxed text-ink-700">{latestRun.visual_comparison}</p>
              <p className="mt-2 text-xs leading-relaxed text-ink-500">{latestRun.explanation}</p>
              {latestRun.decision !== "PENDING" && (
                <p className="mt-3 rounded-lg bg-ink-50 p-3 text-xs text-ink-700">
                  Officer decision: <strong>{latestRun.decision_label}</strong>
                  {latestRun.reviewed_by_name ? ` · ${latestRun.reviewed_by_name}` : ""}
                  {latestRun.review_note ? ` — ${latestRun.review_note}` : ""}
                </p>
              )}
            </section>
          )}

          {/* Feedback */}
          {complaint.status === "COMPLETED" && (
            <section className="card-pad">
              <h2 className="h3 flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-civic-700" /> Was this resolved?
              </h2>
              <p className="mt-1 text-sm text-ink-500">
                Confirm the resolution, or tell the department the problem is still there. Reopening starts an
                authorised review.
              </p>
              {complaint.feedbacks.length > 0 && (
                <div className="mt-3 space-y-2">
                  {complaint.feedbacks.map((feedback) => (
                    <div key={feedback.id} className="rounded-lg border border-ink-200 p-3 text-sm">
                      <p className="font-medium text-ink-800">
                        {feedback.satisfied ? "Confirmed satisfied" : "Reported unresolved"}
                        <span className="ml-2 text-xs font-normal text-ink-400">{formatDate(feedback.created_at, true)}</span>
                      </p>
                      {feedback.message && <p className="mt-1 text-xs text-ink-600">{feedback.message}</p>}
                    </div>
                  ))}
                </div>
              )}
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  className="btn-accent btn-sm"
                  onClick={() => {
                    setFeedbackSatisfied(true);
                    setFeedbackOpen(true);
                  }}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Confirm satisfied
                </button>
                <button
                  className="btn-ghost btn-sm text-rose-600"
                  onClick={() => {
                    setFeedbackSatisfied(false);
                    setFeedbackOpen(true);
                  }}
                >
                  <TriangleAlert className="h-3.5 w-3.5" /> Report unresolved
                </button>
              </div>
            </section>
          )}
        </div>

        <aside className="space-y-6">
          <section className="card-pad">
            <h2 className="h3">Complaint tracking</h2>
            <p className="muted mt-0.5">Live status from the department workflow</p>
            <div className="mt-5">
              {tracking ? <TrackingTimeline stages={tracking.stages} /> : <Spinner />}
            </div>
          </section>

          <section className="card-pad">
            <h2 className="h3">Case details</h2>
            <dl className="mt-3 space-y-2.5 text-sm">
              {[
                ["Complaint ID", complaint.complaint_id],
                ["Submitted", formatDate(complaint.created_at, true)],
                ["Incident date", formatDate(complaint.incident_at, true)],
                ["SLA due", formatDate(complaint.sla_due_at, true)],
                ["Completed", complaint.completed_at ? formatDate(complaint.completed_at, true) : "—"],
                ["Resolution time", hoursLabel(complaint.resolution_hours)],
                ["Reopened", `${complaint.reopened_count} time(s)`],
              ].map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-3">
                  <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">{label}</dt>
                  <dd className="text-right text-ink-800">{value}</dd>
                </div>
              ))}
            </dl>
            {complaint.evidence_required && (
              <p className="mt-3 rounded-lg bg-ink-50 p-2.5 text-[11px] text-ink-600">
                Photographic evidence is mandatory for this category before the complaint can be closed.
              </p>
            )}
          </section>

          <section className="card-pad">
            <h2 className="h3">History</h2>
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
        </aside>
      </div>

      <Modal
        open={feedbackOpen}
        title={feedbackSatisfied ? "Confirm the resolution" : "Report the problem as unresolved"}
        description={
          feedbackSatisfied
            ? "Your confirmation is recorded for the department's performance reporting."
            : "The complaint will be reopened and the department notified for re-investigation."
        }
        onClose={() => setFeedbackOpen(false)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setFeedbackOpen(false)}>
              Cancel
            </button>
            <button className={feedbackSatisfied ? "btn-accent" : "btn-danger"} onClick={() => void submitFeedback()} disabled={feedbackSubmitting}>
              {feedbackSubmitting && <Spinner className="h-4 w-4 text-white" />}
              {feedbackSatisfied ? "Confirm satisfied" : "Reopen complaint"}
            </button>
          </>
        }
      >
        <Textarea
          label={feedbackSatisfied ? "Comments (optional)" : "What is still wrong?"}
          value={feedbackMessage}
          onChange={(event) => setFeedbackMessage(event.target.value)}
          placeholder={
            feedbackSatisfied
              ? "The team cleared the waste within two days."
              : "Waste has been dumped again near the gate and the smell is back."
          }
          required={!feedbackSatisfied}
        />
        <p className="mt-3 text-xs text-ink-500">
          AI verification reported <strong>{latestRun?.status_label ?? "no result"}</strong> with{" "}
          {percent(latestRun?.confidence ?? null)} confidence. Your report is reviewed by an authorised officer.
        </p>
      </Modal>
    </div>
  );
}
