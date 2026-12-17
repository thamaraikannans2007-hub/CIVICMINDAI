import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, BarChart3, CheckCircle2, ClipboardList, Clock, Loader2, ShieldAlert, Users } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { ActivityFeed, StatCard } from "../../components/ui/Data";
import { EvidenceImage } from "../../components/ui/EvidenceImage";
import { PriorityBadge, StatusBadge } from "../../components/ui/Badges";
import { ApiError, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import type { ComplaintListItem } from "../../lib/types";
import { formatDate, hoursLabel } from "../../lib/utils";

interface Stats {
  total: number;
  pending: number;
  assigned: number;
  in_progress: number;
  verification: number;
  completed: number;
  rejected: number;
  high_priority: number;
  critical: number;
  reopened: number;
  recent: ComplaintListItem[];
}

interface Overview {
  average_resolution_hours: number | null;
  resolution_rate: number;
  high_priority_rate: number;
}

export function AdminDashboardPage() {
  const { user, isSuperAdmin, isAdmin } = useAuth();
  const [stats, setStats] = useState<Stats | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [activity, setActivity] = useState<{ complaint_id: string; title: string; status_label: string; note: string; at: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    setError("");
    Promise.all([
      api.get<Stats>("/api/complaints/stats/"),
      api.get<Overview>("/api/analytics/overview/").catch(() => null),
      api.get<{ complaint_id: string; title: string; status_label: string; note: string; at: string }[]>("/api/complaints/recent-activity/").catch(() => null),
    ])
      .then(([statsResponse, overviewResponse, activityResponse]) => {
        setStats(statsResponse.data);
        if (overviewResponse) setOverview(overviewResponse.data);
        if (activityResponse) setActivity(activityResponse.data);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load the dashboard."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  return (
    <div>
      <PageHeader
        eyebrow={
          isSuperAdmin
            ? "System-wide overview"
            : isAdmin
              ? `Department overview${user?.department_name ? ` · ${user.department_name}` : ""}`
              : "Complaint overview"
        }
        title="Government admin dashboard"
        description="Live complaint workload, SLA pressure and verification status for the cases you are authorised to see."
        actions={
          <>
            <Link to="/admin/complaints" className="btn-ghost btn-sm">
              <ClipboardList className="h-3.5 w-3.5" /> All complaints
            </Link>
            <Link to="/admin/analytics" className="btn-primary btn-sm">
              <BarChart3 className="h-3.5 w-3.5" /> Analytics
            </Link>
          </>
        }
      />

      {error && <ErrorState message={error} onRetry={load} />}
      {loading && !stats && <LoadingBlock label="Loading dashboard…" rows={4} />}

      {stats && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Total complaints" value={stats.total} icon={<ClipboardList className="h-5 w-5" />} tone="civic" hint={`${overview ? overview.resolution_rate : 0}% resolution rate`} />
            <StatCard label="New / pending" value={stats.pending} icon={<Clock className="h-5 w-5" />} tone="amber" hint="Awaiting acceptance" />
            <StatCard label="In progress" value={stats.in_progress} icon={<Loader2 className="h-5 w-5" />} tone="teal" hint="Investigation or additional work" />
            <StatCard label="High priority" value={stats.high_priority} icon={<ShieldAlert className="h-5 w-5" />} tone="rose" hint={`${stats.critical} critical`} />
          </div>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Assigned" value={stats.assigned} icon={<Users className="h-5 w-5" />} tone="civic" />
            <StatCard label="Awaiting verification" value={stats.verification} icon={<CheckCircle2 className="h-5 w-5" />} tone="amber" />
            <StatCard label="Resolved" value={stats.completed} icon={<CheckCircle2 className="h-5 w-5" />} tone="teal" hint={overview?.average_resolution_hours ? `Avg ${hoursLabel(overview.average_resolution_hours)}` : undefined} />
            <StatCard label="Reopened" value={stats.reopened} icon={<ShieldAlert className="h-5 w-5" />} tone="ink" hint={`${stats.rejected} rejected`} />
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <section className="card">
              <div className="flex items-center justify-between border-b border-ink-100 px-5 py-4">
                <div>
                  <h2 className="h3">Recent complaints</h2>
                  <p className="muted mt-0.5">Newest cases in your scope</p>
                </div>
                <Link to="/admin/complaints" className="text-xs font-semibold text-civic-700 hover:underline">
                  View all
                </Link>
              </div>
              {stats.recent.length === 0 ? (
                <div className="p-5">
                  <EmptyState title="No complaints yet" description="New citizen complaints will appear here after AI routing." />
                </div>
              ) : (
                <ul className="divide-y divide-ink-100">
                  {stats.recent.map((complaint) => (
                    <li key={complaint.id}>
                      <Link to={`/admin/complaints/${complaint.id}`} className="flex items-center gap-4 px-5 py-4 transition hover:bg-civic-50/40">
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
                            {complaint.citizen_name} · {complaint.category_label} · {formatDate(complaint.created_at)}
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
                <h2 className="h3">Latest case activity</h2>
                <p className="muted mt-0.5">Status transitions across your scope</p>
              </div>
              <div className="px-5">
                <ActivityFeed items={activity} />
              </div>
            </section>
          </div>

          {overview && (
            <section className="card-pad">
              <h2 className="h3">Service health</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-3">
                <div className="rounded-xl bg-civic-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-civic-700">Average resolution</p>
                  <p className="mt-1 font-display text-2xl font-bold text-ink-900">{hoursLabel(overview.average_resolution_hours)}</p>
                </div>
                <div className="rounded-xl bg-teal-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">Resolution rate</p>
                  <p className="mt-1 font-display text-2xl font-bold text-ink-900">{overview.resolution_rate}%</p>
                </div>
                <div className="rounded-xl bg-amber-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-amber-700">High priority share</p>
                  <p className="mt-1 font-display text-2xl font-bold text-ink-900">{overview.high_priority_rate}%</p>
                </div>
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
