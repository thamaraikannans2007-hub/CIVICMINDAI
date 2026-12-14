import { Link } from "react-router-dom";
import { cn } from "../../lib/utils";

export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "relative inline-flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-civic-700 via-civic-600 to-teal-500 text-white shadow-sm",
        className,
      )}
      aria-hidden
    >
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.9">
        <path d="M12 3.2 4.6 6v5.4c0 4.2 3 7.6 7.4 9.4 4.4-1.8 7.4-5.2 7.4-9.4V6L12 3.2Z" strokeLinejoin="round" />
        <path d="M8.6 12.1l2.3 2.3 4.5-4.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}

export function Brand({ to = "/", compact = false }: { to?: string; compact?: boolean }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5" aria-label="Civic Mind AI home">
      <BrandMark />
      {!compact && (
        <span className="leading-tight">
          <span className="block font-display text-[15px] font-bold tracking-tight text-ink-900">Civic Mind AI</span>
          <span className="block text-[10px] font-semibold uppercase tracking-[0.16em] text-ink-400">
            Civic Intelligence
          </span>
        </span>
      )}
    </Link>
  );
}
