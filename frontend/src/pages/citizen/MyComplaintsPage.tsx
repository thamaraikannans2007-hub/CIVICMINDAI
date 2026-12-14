import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Filter, PlusCircle, Search } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { Pagination } from "../../components/ui/Data";
import { PriorityBadge, StatusBadge } from "../../components/ui/Badges";
import { Select } from "../../components/ui/Form";
import { ApiError, api } from "../../lib/api";
import type { ComplaintListItem } from "../../lib/types";
import { CATEGORY_OPTIONS, PRIORITY_OPTIONS, STATUS_OPTIONS, formatDate, titleCase } from "../../lib/utils";

const PAGE_SIZE = 10;

export function MyComplaintsPage() {
  const [items, setItems] = useState<ComplaintListItem[]>([]);
  const [pagination, setPagination] = useState({ count: 0, page: 1, total_pages: 1 });
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [category, setCategory] = useState("");
  const [ordering, setOrdering] = useState("-created_at");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const params = useMemo(() => {
    const query: Record<string, string | number> = { page, page_size: PAGE_SIZE, ordering };
    if (search.trim()) query.search = search.trim();
    if (status) query.status = status;
    if (priority) query.priority = priority;
    if (category) query.category = category;
    return query;
  }, [page, search, status, priority, category, ordering]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api
      .get<ComplaintListItem[]>("/api/complaints/", { params })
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
  }, [params]);

  const resetFilters = () => {
    setSearch("");
    setStatus("");
    setPriority("");
    setCategory("");
    setPage(1);
  };

  return (
    <div>
      <PageHeader
        eyebrow="My complaints"
        title="All your civic complaints"
        description="Search, filter and open any complaint to see its live tracking timeline."
        actions={
          <Link to="/citizen/new" className="btn-primary">
            <PlusCircle className="h-4 w-4" /> Submit complaint
          </Link>
        }
      />

      <div className="card mb-5 p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
            <input
              className="input pl-9"
              placeholder="Search by ID, title or location"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              aria-label="Search complaints"
            />
          </div>
          <Select aria-label="Filter by status" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            {STATUS_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </Select>
          <Select aria-label="Filter by priority" value={priority} onChange={(event) => { setPriority(event.target.value); setPage(1); }}>
            <option value="">All priorities</option>
            {PRIORITY_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </Select>
          <div className="flex gap-2">
            <Select aria-label="Filter by category" value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }}>
              <option value="">All categories</option>
              {CATEGORY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
            <button className="btn-ghost px-3" onClick={resetFilters} title="Reset filters" aria-label="Reset filters">
              <Filter className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-500">
          <span>Sort:</span>
          <select
            className="rounded-md border border-ink-200 bg-white px-2 py-1 text-xs font-medium text-ink-700"
            value={ordering}
            onChange={(event) => setOrdering(event.target.value)}
            aria-label="Sort complaints"
          >
            <option value="-created_at">Newest first</option>
            <option value="created_at">Oldest first</option>
            <option value="-priority">Priority (high to low)</option>
            <option value="-updated_at">Recently updated</option>
          </select>
        </div>
      </div>

      {error && <ErrorState message={error} />}
      {loading && <LoadingBlock label="Loading complaints…" rows={5} />}

      {!loading && !error && items.length === 0 && (
        <EmptyState
          title="No complaints match your filters"
          description="Try clearing the filters, or submit a new complaint."
          action={
            <button className="btn-ghost btn-sm" onClick={resetFilters}>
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
                  <th>Category</th>
                  <th>Department</th>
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
                      <Link to={`/citizen/complaints/${item.id}`} className="block">
                        <span className="font-mono text-[11px] text-ink-500">{item.complaint_id}</span>
                        <span className="mt-0.5 block max-w-xs truncate font-semibold text-ink-900">{item.title}</span>
                        <span className="mt-0.5 block text-xs text-ink-500">{item.location_text}</span>
                      </Link>
                    </td>
                    <td className="text-sm text-ink-700">{item.category_label}</td>
                    <td className="text-sm text-ink-700">{item.department_name ?? "—"}</td>
                    <td>
                      <PriorityBadge priority={item.priority} label={item.priority_label} />
                    </td>
                    <td>
                      <StatusBadge status={item.status} label={item.status_label} />
                    </td>
                    <td className="whitespace-nowrap text-sm text-ink-600">{formatDate(item.created_at)}</td>
                    <td>
                      <Link to={`/citizen/complaints/${item.id}`} className="text-xs font-semibold text-civic-700 hover:underline">
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="px-4">
            <Pagination page={pagination.page} totalPages={pagination.total_pages} count={pagination.count} onChange={setPage} />
          </div>
        </div>
      )}
    </div>
  );
}
