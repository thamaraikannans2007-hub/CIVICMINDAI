import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { api, apiBaseURL, tokenStore } from "./api";
import { useAuth } from "./auth";
import type { NotificationItem } from "./types";

type Tone = "success" | "info" | "error";

interface Toast {
  id: number;
  title: string;
  message?: string;
  tone: Tone;
}

interface NotificationContextValue {
  items: NotificationItem[];
  unread: number;
  loading: boolean;
  connected: boolean;
  refresh: () => Promise<void>;
  markRead: (id: number) => Promise<void>;
  markAllRead: () => Promise<void>;
  pushToast: (title: string, message?: string, tone?: Tone) => void;
}

const NotificationContext = createContext<NotificationContextValue | undefined>(undefined);

function wsUrl(token: string): string {
  const explicit = (import.meta.env.VITE_WS_BASE_URL as string | undefined)?.trim();
  const endpoint = new URL(explicit || apiBaseURL || window.location.origin, window.location.origin);
  endpoint.protocol = endpoint.protocol === "https:" || endpoint.protocol === "wss:" ? "wss:" : "ws:";
  endpoint.pathname = `${endpoint.pathname.replace(/\/+$/, "")}/ws/notifications/`;
  endpoint.searchParams.set("token", token);
  return endpoint.toString();
}

export function NotificationProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(false);
  const [connected, setConnected] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const retryRef = useRef(0);
  const toastId = useRef(0);

  const pushToast = useCallback((title: string, message?: string, tone: Tone = "info") => {
    toastId.current += 1;
    const id = toastId.current;
    setToasts((current) => [...current, { id, title, message, tone }]);
    window.setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), 6000);
  }, []);

  const dismiss = (id: number) => setToasts((current) => current.filter((toast) => toast.id !== id));

  const refresh = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const { data, meta } = await api.get<NotificationItem[]>("/api/notifications/", {
        params: { page_size: 20 },
      });
      setItems(data);
      const metaUnread = (meta?.unread as number | undefined) ?? data.filter((item) => !item.is_read).length;
      setUnread(metaUnread);
    } catch {
      /* silent: notifications should never block the UI */
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (!user) {
      setItems([]);
      setUnread(0);
      return;
    }
    void refresh();
    const timer = window.setInterval(() => {
      void api
        .get<{ unread: number }>("/api/notifications/unread-count/")
        .then(({ data }) => setUnread(data.unread))
        .catch(() => undefined);
    }, 45000);
    return () => window.clearInterval(timer);
  }, [user, refresh]);

  useEffect(() => {
    const token = tokenStore.access;
    if (!user || !token) return;
    let closedByUs = false;
    retryRef.current = 0;

    const scheduleReconnect = () => {
      if (closedByUs || retryRef.current >= 5) return;
      retryRef.current += 1;
      reconnectTimerRef.current = window.setTimeout(connect, 2000 * retryRef.current);
    };

    const connect = () => {
      if (closedByUs) return;
      try {
        const latestToken = tokenStore.access;
        if (!latestToken) return;
        const socket = new WebSocket(wsUrl(latestToken));
        socketRef.current = socket;
        socket.onopen = () => {
          if (socketRef.current === socket) {
            retryRef.current = 0;
            setConnected(true);
          }
        };
        socket.onclose = () => {
          if (socketRef.current === socket) setConnected(false);
          scheduleReconnect();
        };
        socket.onerror = () => socket.close();
        socket.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data);
            if (payload.type === "notification" && payload.payload) {
              const incoming = payload.payload as Record<string, unknown>;
              setUnread((count) => count + 1);
              setItems((current) => [
                {
                  id: incoming.id as number,
                  notification_type: incoming.type as string,
                  type_label: String(incoming.type ?? "").replaceAll("_", " "),
                  title: incoming.title as string,
                  message: incoming.message as string,
                  complaint: (incoming.complaint_id as number) ?? null,
                  complaint_code: (incoming.complaint_code as string) ?? null,
                  action_url: (incoming.action_url as string) ?? "",
                  is_read: false,
                  read_at: null,
                  created_at: (incoming.created_at as string) ?? new Date().toISOString(),
                },
                ...current,
              ]);
              pushToast(incoming.title as string, incoming.message as string, "info");
            }
          } catch {
            /* ignore malformed frames */
          }
        };
      } catch {
        setConnected(false);
        scheduleReconnect();
      }
    };

    connect();
    return () => {
      closedByUs = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [user, pushToast]);

  const markRead = useCallback(async (id: number) => {
    setItems((current) => current.map((item) => (item.id === id ? { ...item, is_read: true } : item)));
    setUnread((count) => Math.max(0, count - 1));
    try {
      await api.post(`/api/notifications/${id}/read/`);
    } catch {
      /* the optimistic update is reverted on the next refresh */
    }
  }, []);

  const markAllRead = useCallback(async () => {
    setItems((current) => current.map((item) => ({ ...item, is_read: true })));
    setUnread(0);
    try {
      await api.post("/api/notifications/read-all/");
    } catch {
      /* noop */
    }
  }, []);

  const value = useMemo(
    () => ({ items, unread, loading, connected, refresh, markRead, markAllRead, pushToast }),
    [items, unread, loading, connected, refresh, markRead, markAllRead, pushToast],
  );

  return (
    <NotificationContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[100] flex w-full max-w-sm flex-col gap-3">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="status"
            className="pointer-events-auto animate-slide-in rounded-xl border border-ink-200 bg-white p-4 shadow-lift"
          >
            <div className="flex items-start gap-3">
              <span
                className={
                  toast.tone === "success"
                    ? "text-emerald-600"
                    : toast.tone === "error"
                      ? "text-rose-600"
                      : "text-civic-600"
                }
              >
                {toast.tone === "success" ? (
                  <CheckCircle2 className="h-5 w-5" />
                ) : toast.tone === "error" ? (
                  <TriangleAlert className="h-5 w-5" />
                ) : (
                  <Info className="h-5 w-5" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-ink-900">{toast.title}</p>
                {toast.message && <p className="mt-1 text-xs leading-relaxed text-ink-500">{toast.message}</p>}
              </div>
              <button
                onClick={() => dismiss(toast.id)}
                className="rounded-md p-1 text-ink-400 hover:bg-ink-100 hover:text-ink-700"
                aria-label="Dismiss notification"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </NotificationContext.Provider>
  );
}

export function useNotifications(): NotificationContextValue {
  const context = useContext(NotificationContext);
  if (!context) throw new Error("useNotifications must be used inside <NotificationProvider>");
  return context;
}
