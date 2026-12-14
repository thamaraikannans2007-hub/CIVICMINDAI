import { cn, PRIORITY_STYLES, STATUS_STYLES, VERIFICATION_STYLES } from "../../lib/utils";
import type { Priority } from "../../lib/types";

export function Badge({
  children,
  className,
  dot,
}: {
  children: React.ReactNode;
  className?: string;
  dot?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset",
        className,
      )}
    >
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", dot)} />}
      {children}
    </span>
  );
}

export function PriorityBadge({ priority, label }: { priority: Priority; label?: string }) {
  return (
    <Badge className={PRIORITY_STYLES[priority] ?? PRIORITY_STYLES.MEDIUM}>
      {label ?? priority.charAt(0) + priority.slice(1).toLowerCase()}
    </Badge>
  );
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <Badge className={STATUS_STYLES[status] ?? "bg-ink-100 text-ink-700 ring-ink-200"}>
      {label ?? status.replaceAll("_", " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase())}
    </Badge>
  );
}

export function VerificationBadge({ status, label }: { status: string; label?: string }) {
  return (
    <Badge className={VERIFICATION_STYLES[status] ?? "bg-ink-100 text-ink-700 ring-ink-200"}>
      {label ?? status.replaceAll("_", " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase())}
    </Badge>
  );
}

export function ConfidencePill({ value, label = "confidence" }: { value: number | null; label?: string }) {
  if (value === null || value === undefined) return null;
  const pct = Math.round(value * 100);
  const tone = pct >= 80 ? "text-emerald-700" : pct >= 55 ? "text-amber-700" : "text-rose-700";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-500">
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-ink-200">
        <span
          className={cn("block h-full rounded-full", pct >= 80 ? "bg-emerald-500" : pct >= 55 ? "bg-amber-500" : "bg-rose-500")}
          style={{ width: `${pct}%` }}
        />
      </span>
      <span className={tone}>{pct}%</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}
