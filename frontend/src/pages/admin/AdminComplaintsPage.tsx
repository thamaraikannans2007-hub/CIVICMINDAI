import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Filter, Search } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { Pagination } from "../../components/ui/Data";
import { PriorityBadge, StatusBadge } from "../../components/ui/Badges";
import { Select } from "../../components/ui/Form";
import { ApiError, api } from "../../lib/api";
import type { ComplaintListItem, Department } from "../../lib/types";
import { CATEGORY_OPTIONS, PRIORITY_OPTIONS, STATUS_OPTIONS, formatDate, titleCase } from "../../lib/utils";

const SCOPE_TITLES: Record<string, string> = {
  pending: "Pending complaints",
  assigned: "Assigned complaints",
  "in-progress": "In-progress complaints",
  investigation: "Complaints under investigation",
  verification: "Resolution verification queue",
  completed: "Completed complaints",
  rejected: "Rejected complaints",
};

export function AdminComplaintsPage() {
  const [params, setParams] = useSearchParams();
  const [items, setItems] = useState<ComplaintListItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [pagination, setPagination] = useState({ count: 0, page: 1, total_pages: 1 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const scope = params.get("scope") ?? "";
  const highPriority = params.get("high_priority") === "true";
  const page = Number(params.get("page") ?? 1);
  const search = params.get("search") ?? "";
  const status = params.get("status") ?? "";
  const priority = params.get("priority") ?? "";
  const category = params.get("category") ?? "";
  const department = params.get("department") ?? "";
  const ordering = params.get("ordering") ?? "-created_at";

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  };

  const query = useMemo(() => {
    const query: Record<string, string | number> = { page, page_size: 10, ordering };
    if (scope) query.scope = scope;
    if (highPriority) query.high_priority = "true";
    if (search) query.search = search;
    if (status) query.status = status;
    if (priority) query.priority = priority;
    if (category) query.category = category;
    if (department) query.department = department;
    return query;
  }, [page, ordering, scope, highPriority, search, status, priority, category, department]);

  useEffect(() => {
    api
      .get<Department[]>("/api/departments/", { params: { page_size: 50, active_only: "true" } })
      .then(({ data }) => setDepartments(data))
      .catch(() => setDepartments([]));
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api
      .get<ComplaintListItem[]>("/api/complaints/", { params: query })
      .then(({ data, meta }) => {
        if (!active) return;
        setItems(data);
        const info = (meta?.pagination ?? {}) as { count?: number; page?: number; total_pages?: number };
        setPagination({ count: info.count ?? data.length, page: info.page ?? 1, total_pages: info.total_pages ?? 1 });
      })
      .catch((err) => active && setError(err instanceof ApiError ? err.message : "Could not load complaints."))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [query]);

  const heading = highPriority ? "High-priority complaints" : SCOPE_TITLES[scope] ?? "All complaints";

  return (
    <div>
      <PageHeader
        eyebrow="Case management"
        title={heading}
        description="Filter, search and open any case. Officers can only act on complaints inside their department."
      />

      <div className="card mb-5 p-4">
        <div className="grid gap-3 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
            <input
              className="input pl-9"
              placeholder="Search ID, title, location"
              defaultValue={search}
              onKeyDown={(event) => {
                if (event.key === "Enter") setParam("search", (event.target as HTMLInputElement).value);
              }}
              onBlur={(event) => setParam("search", event.target.value)}
              aria-label="Search complaints"
            />
          </div>
          <Select aria-label="Status" value={status} onChange={(event) => setParam("status", event.target.value)}>
            <option value="">All statuses</option>
            {STATUS_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </Select>
          <Select aria-label="Priority" value={priority} onChange={(event) => setParam("priority", event.target.value)}>
            <option value="">All priorities</option>
            {PRIORITY_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </Select>
          <Select aria-label="Category" value={category} onChange={(event) => setParam("category", event.target.value)}>
            <option value="">All categories</option>
            {CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
          <div className="flex gap-2">
            <Select aria-label="Department" value={department} onChange={(event) => setParam("department", event.target.value)}>
              <option value="">All departments</option>
              {departments.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
            <button
              className="btn-ghost px-3"
              onClick={() => setParams(new URLSearchParams(), { replace: true })}
              title="Clear filters"
              aria-label="Clear filters"
            >
              <Filter className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-500">
          <span>Sort:</span>
          <select
            className="rounded-md border border-ink-200 bg-white px-2 py-1 text-xs font-medium text-ink-700"
            value={ordering}
            onChange={(event) => setParam("ordering", event.target.value)}
            aria-label="Sort"
          >
            <option value="-created_at">Newest first</option>
            <option value="created_at">Oldest first</option>
            <option value="-priority">Priority (high to low)</option>
            <option value="-updated_at">Recently updated</option>
            <option value="status">Status</option>
          </select>
          {scope && <span className="rounded-full bg-civic-50 px-2 py-0.5 font-semibold text-civic-700">Scope: {scope}</span>}
          {highPriority && <span className="rounded-full bg-rose-50 px-2 py-0.5 font-semibold text-rose-700">High priority only</span>}
        </div>
      </div>

      {error && <ErrorState message={error} />}
      {loading && <LoadingBlock label="Loading complaints…" rows={5} />}

      {!loading && !error && items.length === 0 && (
        <EmptyState
          title="No complaints match this view"
          description="Adjust the filters or choose another queue from the sidebar."
          action={
            <button className="btn-ghost btn-sm" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
              Clear filters
            </button>
          }
        />
      )}

      {!loading && items.length > 0 && (
        <div className="card overflow-hidden">
          <div className="table-wrap">
            <table className="table-base">
              <thead>
                <tr>
                  <th>Complaint</th>
                  <th>Citizen</th>
                  <th>Department / officer</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Submitted</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <Link to={`/admin/complaints/${item.id}`} className="block">
                        <span className="font-mono text-[11px] text-ink-500">{item.complaint_id}</span>
                        <span className="mt-0.5 block max-w-xs truncate font-semibold text-ink-900">{item.title}</span>
                        <span className="mt-0.5 block text-xs text-ink-500">{item.category_label}</span>
                      </Link>
                    </td>
                    <td className="text-sm text-ink-700">
                      {item.citizen_name}
                      <span className="block text-xs text-ink-500">{item.ward || "—"}</span>
                    </td>
                    <td className="text-sm text-ink-700">
                      {item.department_name ?? "Unassigned"}
                      <span className="block text-xs text-ink-500">{item.officer_name ?? "No officer"}</span>
                    </td>
                    <td>
                      <PriorityBadge priority={item.priority} label={item.priority_label} />
                    </td>
                    <td>
                      <StatusBadge status={item.status} label={item.status_label} />
                      {item.is_overdue && <span className="mt-1 block text-[10px] font-bold uppercase text-rose-600">SLA breached</span>}
                    </td>
                    <td className="whitespace-nowrap text-sm text-ink-600">{formatDate(item.created_at)}</td>
                    <td>
                      <Link to={`/admin/complaints/${item.id}`} className="text-xs font-semibold text-civic-700 hover:underline">
                        Open
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="px-4">
            <Pagination
              page={pagination.page}
              totalPages={pagination.total_pages}
              count={pagination.count}
              onChange={(next) => setParam("page", String(next))}
            />
          </div>
        </div>
      )}
    </div>
  );
}
