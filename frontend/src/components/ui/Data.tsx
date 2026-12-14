import { ArrowDownRight, ArrowUpRight, Check, ChevronLeft, ChevronRight, Clock } from "lucide-react";
import { cn, formatDate } from "../../lib/utils";
import type { TrackingStage } from "../../lib/types";

export function StatCard({
  label,
  value,
  hint,
  icon,
  trend,
  tone = "civic",
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  icon?: React.ReactNode;
  trend?: number;
  tone?: "civic" | "teal" | "amber" | "rose" | "ink";
}) {
  const tones: Record<string, string> = {
    civic: "bg-civic-50 text-civic-700",
    teal: "bg-teal-50 text-teal-700",
    amber: "bg-amber-50 text-amber-700",
    rose: "bg-rose-50 text-rose-700",
    ink: "bg-ink-100 text-ink-600",
  };
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</p>
          <p className="mt-2 font-display text-3xl font-bold leading-none text-ink-900">{value}</p>
          {hint && <p className="mt-2 text-xs text-ink-500">{hint}</p>}
          {trend !== undefined && (
            <p
              className={cn(
                "mt-2 inline-flex items-center gap-1 text-xs font-semibold",
                trend >= 0 ? "text-emerald-600" : "text-rose-600",
              )}
            >
              {trend >= 0 ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
              {Math.abs(trend).toFixed(0)}% vs previous period
            </p>
          )}
        </div>
        {icon && <span className={cn("rounded-xl p-2.5", tones[tone])}>{icon}</span>}
      </div>
    </div>
  );
}

export function Pagination({
  page,
  totalPages,
  count,
  onChange,
}: {
  page: number;
  totalPages: number;
  count: number;
  onChange: (page: number) => void;
}) {
  if (totalPages <= 1) {
    return <p className="px-1 py-3 text-xs text-ink-500">{count} record{count === 1 ? "" : "s"}</p>;
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-1 py-3">
      <p className="text-xs text-ink-500">
        Page {page} of {totalPages} · {count} record{count === 1 ? "" : "s"}
      </p>
      <div className="flex items-center gap-2">
        <button className="btn-ghost btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          <ChevronLeft className="h-3.5 w-3.5" /> Previous
        </button>
        <button className="btn-ghost btn-sm" disabled={page >= totalPages} onClick={() => onChange(page + 1)}>
          Next <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}

export function TrackingTimeline({ stages }: { stages: TrackingStage[] }) {
  return (
    <ol className="relative space-y-0">
      {stages.map((stage, index) => {
        const isLast = index === stages.length - 1;
        return (
          <li key={stage.key} className="relative flex gap-4 pb-6 last:pb-0">
            {!isLast && (
              <span
                aria-hidden
                className={cn(
                  "absolute left-[13px] top-7 h-full w-0.5",
                  stage.state === "completed" ? "bg-teal-500" : "bg-ink-200",
                )}
              />
            )}
            <span
              className={cn(
                "relative z-10 mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full ring-4",
                stage.state === "completed"
                  ? "bg-teal-600 text-white ring-teal-50"
                  : stage.state === "current"
                    ? "bg-civic-700 text-white ring-civic-100 animate-pulse-ring"
                    : "bg-white text-ink-400 ring-ink-100 border border-ink-200",
              )}
            >
              {stage.state === "completed" ? <Check className="h-3.5 w-3.5" /> : <span className="text-[10px] font-bold">{index + 1}</span>}
            </span>
            <div className="min-w-0 flex-1 pt-0.5">
              <p
                className={cn(
                  "text-sm font-semibold",
                  stage.state === "pending" ? "text-ink-400" : "text-ink-900",
                )}
              >
                {stage.label}
              </p>
              <p className="mt-0.5 text-xs text-ink-500">
                {stage.state === "completed" && stage.reached_at
                  ? formatDate(stage.reached_at, true)
                  : stage.state === "current"
                    ? "In progress"
                    : "Pending"}
              </p>
              {stage.note && <p className="mt-1 text-xs text-ink-500">{stage.note}</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function ActivityFeed({
  items,
}: {
  items: { title: string; status_label: string; note: string; at: string; complaint_id?: string }[];
}) {
  if (!items.length) {
    return <p className="py-6 text-center text-sm text-ink-500">No activity yet.</p>;
  }
  return (
    <ul className="divide-y divide-ink-100">
      {items.map((item, index) => (
        <li key={`${item.at}-${index}`} className="flex gap-3 py-3">
          <span className="mt-1 h-2 w-2 flex-shrink-0 rounded-full bg-civic-500" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-ink-800">
              {item.complaint_id ? `${item.complaint_id} · ` : ""}
              {item.status_label}
            </p>
            <p className="truncate text-xs text-ink-500">{item.title}</p>
            {item.note && <p className="mt-0.5 text-xs text-ink-400">{item.note}</p>}
          </div>
          <span className="flex-shrink-0 text-xs text-ink-400">
            <Clock className="mr-1 inline h-3 w-3" />
            {formatDate(item.at, true)}
          </span>
        </li>
      ))}
    </ul>
  );
}
