import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bell, CheckCircle2, ClipboardList, Clock, Loader2, PlusCircle } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { ActivityFeed, StatCard } from "../../components/ui/Data";
import { PriorityBadge, StatusBadge } from "../../components/ui/Badges";
import { EvidenceImage } from "../../components/ui/EvidenceImage";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import type { CitizenDashboardData } from "../../lib/types";
import { formatDate } from "../../lib/utils";

export function CitizenDashboardPage() {
  const [data, setData] = useState<CitizenDashboardData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    setError("");
    api
      .get<CitizenDashboardData>("/api/citizens/me/dashboard/")
      .then(({ data: payload }) => setData(payload))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load your dashboard."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  return (
    <div>
      <PageHeader
        eyebrow="Citizen dashboard"
        title="Your civic complaints at a glance"
        description="Every figure below is read live from your complaint records."
        actions={
          <Link to="/citizen/new" className="btn-primary">
            <PlusCircle className="h-4 w-4" /> Submit complaint
          </Link>
        }
      />

      {error && <ErrorState message={error} onRetry={load} />}
      {loading && !data && <LoadingBlock label="Loading your dashboard…" rows={4} />}

      {data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <StatCard label="Total complaints" value={data.total} icon={<ClipboardList className="h-5 w-5" />} tone="civic" />
            <StatCard label="Pending" value={data.pending} icon={<Clock className="h-5 w-5" />} tone="amber" hint="Awaiting department action" />
            <StatCard label="In progress" value={data.in_progress} icon={<Loader2 className="h-5 w-5" />} tone="teal" hint="Investigation or verification" />
            <StatCard label="Resolved" value={data.resolved} icon={<CheckCircle2 className="h-5 w-5" />} tone="teal" hint="Approved by the department" />
            <StatCard label="Unread alerts" value={data.unread_notifications} icon={<Bell className="h-5 w-5" />} tone="ink" />
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
            <section className="card">
              <div className="flex items-center justify-between border-b border-ink-100 px-5 py-4">
                <h2 className="h3">Recent complaints</h2>
                <Link to="/citizen/complaints" className="text-xs font-semibold text-civic-700 hover:underline">
                  View all
                </Link>
              </div>
              {data.recent_complaints.length === 0 ? (
                <div className="p-5">
                  <EmptyState
                    title="No complaints yet"
                    description="Report a civic issue and track it from submission to verified resolution."
                    action={
                      <Link to="/citizen/new" className="btn-primary btn-sm">
                        <PlusCircle className="h-3.5 w-3.5" /> Submit your first complaint
                      </Link>
                    }
                  />
                </div>
              ) : (
                <ul className="divide-y divide-ink-100">
                  {data.recent_complaints.map((complaint) => (
                    <li key={complaint.id}>
                      <Link to={`/citizen/complaints/${complaint.id}`} className="flex items-center gap-4 px-5 py-4 transition hover:bg-civic-50/40">
                        <div className="h-12 w-12 flex-shrink-0 overflow-hidden rounded-lg border border-ink-200">
                          <EvidenceImage
                            src={complaint.thumbnail}
                            contentSrc={complaint.thumbnail_content_url}
                            alt={`Evidence photograph for ${complaint.complaint_id}`}
                            className="h-full w-full object-cover"
                            onExpired={load}
                          />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink-900">
                            <span className="font-mono text-xs text-ink-500">{complaint.complaint_id}</span>
                            {complaint.title}
                          </p>
                          <p className="mt-1 text-xs text-ink-500">
                            {complaint.category_label} · {complaint.department_name ?? "Routing in progress"} ·{" "}
                            {formatDate(complaint.created_at)}
                          </p>
                        </div>
                        <div className="flex flex-shrink-0 flex-col items-end gap-1.5">
                          <StatusBadge status={complaint.status} label={complaint.status_label} />
                          <PriorityBadge priority={complaint.priority} label={complaint.priority_label} />
                        </div>
                        <ArrowRight className="h-4 w-4 flex-shrink-0 text-ink-300" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="card">
              <div className="border-b border-ink-100 px-5 py-4">
                <h2 className="h3">Recent activity</h2>
                <p className="muted mt-0.5">Status changes on your complaints</p>
              </div>
              <div className="px-5">
                <ActivityFeed
                  items={data.recent_activity.map((item) => ({
                    title: item.title,
                    status_label: item.status_label,
                    note: item.note,
                    at: item.at,
                    complaint_id: item.complaint_id,
                  }))}
                />
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
