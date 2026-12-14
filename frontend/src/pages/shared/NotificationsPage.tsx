import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, CheckCheck, Circle, RefreshCw } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { Pagination } from "../../components/ui/Data";
import { ApiError, api } from "../../lib/api";
import { useNotifications } from "../../lib/notifications";
import type { NotificationItem } from "../../lib/types";
import { cn, timeAgo, titleCase } from "../../lib/utils";

export function NotificationsPage({ basePath }: { basePath: string }) {
  const { items: liveItems, markRead, markAllRead, unread, refresh: refreshLive } = useNotifications();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [count, setCount] = useState(0);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async (targetPage = page) => {
    setLoading(true);
    setError("");
    try {
      const { data, meta } = await api.get<NotificationItem[]>("/api/notifications/", {
        params: { page: targetPage, page_size: 15, ...(filter === "unread" ? { unread: "true" } : {}) },
      });
      setItems(data);
      const info = (meta?.pagination ?? {}) as { count?: number; total_pages?: number };
      setCount(info.count ?? data.length);
      setTotalPages(info.total_pages ?? 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(1);
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  useEffect(() => {
    if (liveItems.length) void load(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveItems.length]);

  return (
    <div>
      <PageHeader
        eyebrow="Notifications"
        title="Your notification history"
        description="Every status change, assignment, verification result and citizen action is stored here."
        actions={
          <>
            <button className="btn-ghost btn-sm" onClick={() => { void load(page); void refreshLive(); }}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
            {unread > 0 && (
              <button className="btn-primary btn-sm" onClick={() => { void markAllRead(); void load(page); }}>
                <CheckCheck className="h-3.5 w-3.5" /> Mark all read ({unread})
              </button>
            )}
          </>
        }
      />

      <div className="mb-4 inline-flex overflow-hidden rounded-lg border border-ink-200 bg-white">
        {(["all", "unread"] as const).map((option) => (
          <button
            key={option}
            onClick={() => setFilter(option)}
            className={cn(
              "px-4 py-2 text-xs font-semibold capitalize transition",
              filter === option ? "bg-civic-700 text-white" : "text-ink-600 hover:bg-ink-50",
            )}
          >
            {option}
          </button>
        ))}
      </div>

      {error && <ErrorState message={error} onRetry={() => void load(page)} />}
      {loading && <LoadingBlock label="Loading notifications…" rows={4} />}

      {!loading && !error && items.length === 0 && (
        <EmptyState
          icon={<Bell className="h-6 w-6" />}
          title={filter === "unread" ? "No unread notifications" : "No notifications yet"}
          description="You will be notified here whenever something changes on your complaints."
        />
      )}

      {!loading && items.length > 0 && (
        <div className="card overflow-hidden">
          <ul className="divide-y divide-ink-100">
            {items.map((item) => {
              const target = item.action_url?.startsWith("/admin")
                ? item.action_url
                : item.complaint
                  ? `${basePath}/complaints/${item.complaint}`
                  : `${basePath}/notifications`;
              return (
                <li key={item.id} className={cn("flex gap-3 px-5 py-4", !item.is_read && "bg-civic-50/40")}>
                  <Circle className={cn("mt-1.5 h-2.5 w-2.5 flex-shrink-0", item.is_read ? "fill-ink-300 text-ink-300" : "fill-civic-600 text-civic-600")} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-ink-900">{item.title}</p>
                      <span className="rounded-full bg-ink-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-ink-600">
                        {titleCase(item.notification_type)}
                      </span>
                    </div>
                    <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-ink-600">{item.message}</p>
                    <p className="mt-1 text-[11px] text-ink-400">{timeAgo(item.created_at)}</p>
                  </div>
                  <div className="flex flex-shrink-0 flex-col items-end gap-1.5">
                    {item.complaint && (
                      <Link to={target} className="text-xs font-semibold text-civic-700 hover:underline">
                        View
                      </Link>
                    )}
                    {!item.is_read && (
                      <button onClick={() => void markRead(item.id)} className="text-[11px] font-medium text-ink-500 hover:text-ink-800">
                        Mark read
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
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
