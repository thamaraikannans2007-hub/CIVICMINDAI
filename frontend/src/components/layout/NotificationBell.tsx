import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, CheckCheck, Circle } from "lucide-react";
import { useNotifications } from "../../lib/notifications";
import { cn, timeAgo } from "../../lib/utils";

export function NotificationBell({ basePath }: { basePath: string }) {
  const { items, unread, markRead, markAllRead, connected } = useNotifications();
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  return (
    <div className="relative" ref={panelRef}>
      <button
        onClick={() => setOpen((value) => !value)}
        className="relative rounded-lg border border-ink-200 bg-white p-2 text-ink-600 transition hover:border-ink-300 hover:text-ink-900"
        aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}
        aria-expanded={open}
      >
        <Bell className="h-5 w-5" />
        {unread > 0 && (
          <span className="absolute -right-1.5 -top-1.5 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white ring-2 ring-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-40 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border border-ink-200 bg-white shadow-lift">
          <div className="flex items-center justify-between border-b border-ink-100 px-4 py-3">
            <div>
              <p className="text-sm font-semibold text-ink-900">Notifications</p>
              <p className="flex items-center gap-1.5 text-[11px] text-ink-400">
                <span
                  className={cn("h-1.5 w-1.5 rounded-full", connected ? "bg-emerald-500" : "bg-ink-300")}
                />
                {connected ? "Live" : "Polling"}
              </p>
            </div>
            {unread > 0 && (
              <button onClick={() => void markAllRead()} className="text-xs font-semibold text-civic-700 hover:underline">
                <CheckCheck className="mr-1 inline h-3.5 w-3.5" />
                Mark all read
              </button>
            )}
          </div>

          <div className="thin-scroll max-h-80 overflow-y-auto">
            {items.length === 0 && <p className="px-4 py-8 text-center text-sm text-ink-500">You have no notifications yet.</p>}
            {items.slice(0, 8).map((item) => (
              <button
                key={item.id}
                onClick={() => {
                  void markRead(item.id);
                  setOpen(false);
                }}
                className={cn(
                  "flex w-full items-start gap-3 border-b border-ink-100 px-4 py-3 text-left transition hover:bg-ink-50",
                  !item.is_read && "bg-civic-50/50",
                )}
              >
                <Circle className={cn("mt-1 h-2 w-2 flex-shrink-0", item.is_read ? "fill-ink-300 text-ink-300" : "fill-civic-600 text-civic-600")} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-semibold text-ink-900">{item.title}</span>
                  <span className="mt-0.5 line-clamp-2 block text-[11px] leading-relaxed text-ink-500">{item.message}</span>
                  <span className="mt-1 block text-[10px] uppercase tracking-wide text-ink-400">{timeAgo(item.created_at)}</span>
                </span>
              </button>
            ))}
          </div>

          <Link
            to={`${basePath}/notifications`}
            onClick={() => setOpen(false)}
            className="block border-t border-ink-100 px-4 py-2.5 text-center text-xs font-semibold text-civic-700 hover:bg-civic-50"
          >
            View all notifications
          </Link>
        </div>
      )}
    </div>
  );
}
