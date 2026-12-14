import { useEffect, useState } from "react";
import { FileClock, RefreshCw } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { Pagination } from "../../components/ui/Data";
import { ApiError, api } from "../../lib/api";
import { formatDate, titleCase } from "../../lib/utils";

interface AuditEntry {
  id: number;
  actor_email: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  request_id: string;
  created_at: string;
}

const ACTIONS = [
  "LOGIN",
  "LOGOUT",
  "CITIZEN_REGISTERED",
  "COMPLAINT_SUBMITTED",
  "COMPLAINT_VIEWED",
  "AI_PROCESSED",
  "DEPARTMENT_ASSIGNED",
  "OFFICER_ASSIGNED",
  "COMPLAINT_STATUS_CHANGED",
  "RESOLUTION_EVIDENCE_UPLOADED",
  "AI_VERIFICATION_RUN",
  "RESOLUTION_APPROVED",
  "COMPLAINT_REOPENED",
  "CITIZEN_FEEDBACK",
  "DUPLICATE_REVIEWED",
  "OFFICER_CREATED",
  "OFFICER_UPDATED",
  "DEPARTMENT_CREATED",
  "DEPARTMENT_UPDATED",
  "PASSWORD_CHANGED",
];

export function AuditLogsPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [count, setCount] = useState(0);
  const [action, setAction] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async (targetPage = page) => {
    setLoading(true);
    setError("");
    try {
      const { data, meta } = await api.get<AuditEntry[]>("/api/audit-logs/", {
        params: { page: targetPage, page_size: 20, ...(action ? { action } : {}), ...(search ? { search } : {}) },
      });
      setEntries(data);
      const info = (meta?.pagination ?? {}) as { count?: number; total_pages?: number };
      setCount(info.count ?? data.length);
      setTotalPages(info.total_pages ?? 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load audit logs.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(1);
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [action]);

  return (
    <div>
      <PageHeader
        eyebrow="Super Admin"
        title="Audit trail"
        description="Append-only record of every security-sensitive action. Entries cannot be edited or deleted."
        actions={
          <button className="btn-ghost btn-sm" onClick={() => void load(page)}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        }
      />

      <div className="card mb-5 p-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <select
            className="input"
            value={action}
            onChange={(event) => setAction(event.target.value)}
            aria-label="Filter by action"
          >
            <option value="">All actions</option>
            {ACTIONS.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </select>
          <input
            className="input"
            placeholder="Search actor email, entity or ID"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void load(1);
            }}
            aria-label="Search audit logs"
          />
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={() => void load(page)} />}
      {loading && <LoadingBlock label="Loading audit entries…" rows={5} />}

      {!loading && !error && entries.length === 0 && (
        <EmptyState icon={<FileClock className="h-6 w-6" />} title="No audit entries" description="Actions will appear here as users interact with the platform." />
      )}

      {!loading && entries.length > 0 && (
        <div className="card overflow-hidden">
          <div className="table-wrap">
            <table className="table-base">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Metadata</th>
                  <th>IP</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="whitespace-nowrap text-xs text-ink-600">{formatDate(entry.created_at, true)}</td>
                    <td className="text-sm text-ink-700">
                      {entry.actor_email || "system"}
                      <span className="block text-[11px] text-ink-400">{entry.actor_role || "—"}</span>
                    </td>
                    <td>
                      <span className="rounded-md bg-ink-100 px-2 py-1 font-mono text-[11px] font-semibold text-ink-700">{entry.action}</span>
                    </td>
                    <td className="text-xs text-ink-600">
                      {entry.entity_type || "—"}
                      <span className="block font-mono text-[11px] text-ink-400">{entry.entity_id}</span>
                    </td>
                    <td className="max-w-[260px] truncate text-[11px] text-ink-500">
                      {Object.keys(entry.metadata ?? {}).length ? JSON.stringify(entry.metadata) : "—"}
                    </td>
                    <td className="text-[11px] text-ink-400">{entry.ip_address || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="px-4">
            <Pagination
              page={page}
              totalPages={totalPages}
              count={count}
              onChange={(next) => {
                setPage(next);
                void load(next);
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
