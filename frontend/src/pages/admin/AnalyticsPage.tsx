import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Building2, CheckCircle2, MapPin, ShieldCheck, Timer, Users } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { StatCard } from "../../components/ui/Data";
import { ApiError, api } from "../../lib/api";
import type { AnalyticsOverview, DepartmentStat, TrendPoint } from "../../lib/types";
import { hoursLabel, titleCase } from "../../lib/utils";

const CHART_COLORS = ["#1646e1", "#0d9488", "#f59e0b", "#e11d48", "#7c3aed", "#0891b2", "#65a30d", "#db2777", "#475569", "#b45309"];

interface VerificationStats {
  total: number;
  average_confidence: number | null;
  human_review: number;
  approved: number;
  additional_work: number;
  rejected: number;
  by_status: { status: string; total: number }[];
}

interface GeoPoint {
  complaint_id: string;
  latitude: number;
  longitude: number;
  category: string;
  priority: string;
  status: string;
  ward: string;
}

interface OfficerRow {
  id: number;
  name: string;
  officer_id: string;
  department: string | null;
  open: number;
  completed: number;
}

export function AnalyticsPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [departments, setDepartments] = useState<DepartmentStat[]>([]);
  const [categories, setCategories] = useState<{ category: string; total: number; completed: number }[]>([]);
  const [priorities, setPriorities] = useState<{ priority: string; total: number; completed: number }[]>([]);
  const [daily, setDaily] = useState<TrendPoint[]>([]);
  const [monthly, setMonthly] = useState<TrendPoint[]>([]);
  const [verification, setVerification] = useState<VerificationStats | null>(null);
  const [officers, setOfficers] = useState<OfficerRow[]>([]);
  const [geo, setGeo] = useState<GeoPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    setError("");
    Promise.all([
      api.get<AnalyticsOverview>("/api/analytics/overview/"),
      api.get<{ by_department: DepartmentStat[]; performance: DepartmentStat[] }>("/api/analytics/departments/"),
      api.get<{ category: string; total: number; completed: number }[]>("/api/analytics/categories/"),
      api.get<{ by_priority: { priority: string; total: number; completed: number }[] }>("/api/analytics/priorities/"),
      api.get<{ daily: TrendPoint[]; monthly: TrendPoint[] }>("/api/analytics/trends/", { params: { days: 30, months: 12 } }),
      api.get<VerificationStats>("/api/analytics/verification/"),
      api.get<OfficerRow[]>("/api/analytics/officers/"),
      api.get<GeoPoint[]>("/api/analytics/geo/"),
    ])
      .then(([overviewRes, deptRes, catRes, prioRes, trendRes, verRes, offRes, geoRes]) => {
        setOverview(overviewRes.data);
        setDepartments(deptRes.data.performance?.length ? deptRes.data.performance : deptRes.data.by_department);
        setCategories(catRes.data);
        setPriorities(prioRes.data.by_priority);
        setDaily(trendRes.data.daily);
        setMonthly(trendRes.data.monthly);
        setVerification(verRes.data);
        setOfficers(offRes.data);
        setGeo(geoRes.data);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load analytics."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  if (loading) return <LoadingBlock label="Aggregating civic intelligence…" rows={6} />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const latRange = geo.length ? [Math.min(...geo.map((p) => p.latitude)), Math.max(...geo.map((p) => p.latitude))] : [0, 1];
  const lonRange = geo.length ? [Math.min(...geo.map((p) => p.longitude)), Math.max(...geo.map((p) => p.longitude))] : [0, 1];

  return (
    <div>
      <PageHeader
        eyebrow="Civic intelligence"
        title="Analytics dashboard"
        description="Every chart below is aggregated from complaint records in PostgreSQL — no sample or placeholder data."
        actions={
          <button className="btn-ghost btn-sm" onClick={load}>
            <BarChart3 className="h-3.5 w-3.5" /> Refresh
          </button>
        }
      />

      {overview && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Total complaints" value={overview.total} icon={<BarChart3 className="h-5 w-5" />} hint={`${overview.open} open`} />
          <StatCard label="Completed" value={overview.completed} icon={<CheckCircle2 className="h-5 w-5" />} tone="teal" hint={`${overview.resolution_rate}% resolution rate`} />
          <StatCard label="Avg. resolution" value={hoursLabel(overview.average_resolution_hours)} icon={<Timer className="h-5 w-5" />} tone="amber" hint="From submission to approval" />
          <StatCard label="High priority" value={overview.high_priority} icon={<ShieldCheck className="h-5 w-5" />} tone="rose" hint={`${overview.critical} critical · ${overview.reopened} reopened`} />
        </div>
      )}

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <section className="card-pad">
          <h2 className="h3">Complaint trend (last 30 days)</h2>
          <p className="muted mt-0.5">Created vs completed per day</p>
          <div className="mt-4 h-64">
            {daily.length === 0 ? (
              <EmptyState title="No trend data yet" description="Trends appear once complaints are recorded." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={daily} margin={{ top: 5, right: 8, bottom: 0, left: -18 }}>
                  <defs>
                    <linearGradient id="created" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#1646e1" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#1646e1" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="completed" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#0d9488" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#0d9488" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf3" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(value: string) => value.slice(5)} />
                  <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="created" stroke="#1646e1" fill="url(#created)" name="Created" />
                  <Area type="monotone" dataKey="completed" stroke="#0d9488" fill="url(#completed)" name="Completed" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="card-pad">
          <h2 className="h3">Complaints by department</h2>
          <p className="muted mt-0.5">Volume and completion</p>
          <div className="mt-4 h-64">
            {departments.length === 0 ? (
              <EmptyState title="No department data" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={departments} margin={{ top: 5, right: 8, bottom: 0, left: -18 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf3" />
                  <XAxis dataKey="code" tick={{ fontSize: 9 }} interval={0} angle={-18} textAnchor="end" height={54} />
                  <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="total" fill="#1646e1" name="Total" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="completed" fill="#0d9488" name="Completed" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="card-pad">
          <h2 className="h3">Category distribution</h2>
          <div className="mt-4 h-64">
            {categories.length === 0 ? (
              <EmptyState title="No category data" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={categories}
                    dataKey="total"
                    nameKey="category"
                    innerRadius={45}
                    outerRadius={85}
                    paddingAngle={2}
                  >
                    {categories.map((entry, index) => (
                      <Cell key={entry.category} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ fontSize: 12, borderRadius: 8 }}
                    formatter={(value: number, name: string) => [value, titleCase(name)]}
                  />
                  <Legend wrapperStyle={{ fontSize: 10 }} formatter={(value: string) => titleCase(value)} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="card-pad">
          <h2 className="h3">Priority distribution</h2>
          <div className="mt-4 h-64">
            {priorities.length === 0 ? (
              <EmptyState title="No priority data" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={priorities} margin={{ top: 5, right: 8, bottom: 0, left: -18 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf3" />
                  <XAxis dataKey="priority" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="total" name="Total" radius={[4, 4, 0, 0]}>
                    {priorities.map((entry) => (
                      <Cell
                        key={entry.priority}
                        fill={
                          entry.priority === "CRITICAL"
                            ? "#e11d48"
                            : entry.priority === "HIGH"
                              ? "#f59e0b"
                              : entry.priority === "MEDIUM"
                                ? "#1646e1"
                                : "#64748b"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <section className="card-pad">
          <h2 className="h3">Department performance</h2>
          <div className="table-wrap mt-3">
            <table className="table-base min-w-[640px]">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>Total</th>
                  <th>Completed</th>
                  <th>Completion</th>
                  <th>Avg. hours</th>
                  <th>SLA breaches</th>
                </tr>
              </thead>
              <tbody>
                {departments.map((row) => (
                  <tr key={row.code}>
                    <td className="font-medium text-ink-800">{row.department}</td>
                    <td>{row.total}</td>
                    <td>{row.completed}</td>
                    <td>{row.completion_rate}%</td>
                    <td>{row.average_resolution_hours ?? "—"}</td>
                    <td className={row.sla_breaches ? "font-semibold text-rose-600" : ""}>{row.sla_breaches ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card-pad">
          <h2 className="h3 flex items-center gap-2">
            <Users className="h-4 w-4 text-civic-700" /> Officer workload
          </h2>
          <div className="mt-3 h-56">
            {officers.length === 0 ? (
              <EmptyState title="No officers in scope" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={officers.slice(0, 8)} layout="vertical" margin={{ top: 5, right: 12, bottom: 0, left: 24 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf3" />
                  <XAxis type="number" tick={{ fontSize: 10 }} allowDecimals={false} />
                  <YAxis type="category" dataKey="name" tick={{ fontSize: 10 }} width={100} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Bar dataKey="open" fill="#1646e1" name="Open" radius={[0, 4, 4, 0]} />
                  <Bar dataKey="completed" fill="#0d9488" name="Completed" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_1fr]">
        <section className="card-pad">
          <h2 className="h3 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-teal-600" /> AI verification outcomes
          </h2>
          {verification && verification.total > 0 ? (
            <>
              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[
                  ["Runs", verification.total],
                  ["Approved", verification.approved],
                  ["More work", verification.additional_work],
                  ["Human review", verification.human_review],
                ].map(([label, value]) => (
                  <div key={label} className="rounded-lg bg-ink-50 p-3">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-ink-400">{label}</p>
                    <p className="font-display text-lg font-bold text-ink-900">{value}</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={verification.by_status} dataKey="total" nameKey="status" outerRadius={70} label={(entry) => `${titleCase(entry.status)} (${entry.total})`} labelLine={false}>
                      {verification.by_status.map((entry, index) => (
                        <Cell key={entry.status} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} formatter={(value: number, name: string) => [value, titleCase(name)]} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <p className="text-xs text-ink-500">
                Mean calibrated confidence: <strong>{verification.average_confidence !== null ? `${Math.round(verification.average_confidence * 100)}%` : "—"}</strong>
              </p>
            </>
          ) : (
            <EmptyState title="No verification runs yet" description="Outcomes appear once officers submit resolution evidence." />
          )}
        </section>

        <section className="card-pad">
          <h2 className="h3 flex items-center gap-2">
            <MapPin className="h-4 w-4 text-civic-700" /> Geographic distribution
          </h2>
          <p className="muted mt-0.5">{geo.length} complaint(s) with coordinates</p>
          {geo.length === 0 ? (
            <div className="mt-4">
              <EmptyState title="No coordinates captured" description="Citizens can attach a location when submitting a complaint." />
            </div>
          ) : (
            <svg viewBox="0 0 320 220" className="mt-3 w-full rounded-xl border border-ink-200 bg-ink-50" role="img" aria-label="Complaint locations">
              {geo.slice(0, 200).map((point, index) => {
                const x = ((point.longitude - lonRange[0]) / Math.max(1e-6, lonRange[1] - lonRange[0])) * 300 + 10;
                const y = 210 - ((point.latitude - latRange[0]) / Math.max(1e-6, latRange[1] - latRange[0])) * 200;
                const colour =
                  point.priority === "CRITICAL" ? "#e11d48" : point.priority === "HIGH" ? "#f59e0b" : point.priority === "MEDIUM" ? "#1646e1" : "#64748b";
                return (
                  <circle key={`${point.complaint_id}-${index}`} cx={x} cy={y} r={5} fill={colour} fillOpacity={0.72}>
                    <title>{`${point.complaint_id} · ${point.priority} · ${point.ward || "ward unknown"}`}</title>
                  </circle>
                );
              })}
              <rect x={0} y={0} width={320} height={220} fill="none" stroke="#dde4ec" />
            </svg>
          )}
          <p className="mt-2 text-[11px] text-ink-500">
            Points are plotted from real latitude/longitude values; colour indicates predicted priority.
          </p>
        </section>
      </div>

      <section className="card-pad mt-6">
        <h2 className="h3 flex items-center gap-2">
          <Building2 className="h-4 w-4 text-civic-700" /> Monthly report
        </h2>
        <div className="mt-3 h-60">
          {monthly.length === 0 ? (
            <EmptyState title="No monthly data yet" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={monthly} margin={{ top: 5, right: 12, bottom: 0, left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf3" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="created" stroke="#1646e1" strokeWidth={2} name="Created" dot={false} />
                <Line type="monotone" dataKey="completed" stroke="#0d9488" strokeWidth={2} name="Completed" dot={false} />
                <Line type="monotone" dataKey="reopened" stroke="#e11d48" strokeWidth={2} name="Reopened" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </section>
    </div>
  );
}
