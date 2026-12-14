import { Link } from "react-router-dom";
import { ArrowLeft, ShieldCheck } from "lucide-react";
import { Brand } from "./Brand";

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
  badge,
  accent = "civic",
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  badge?: string;
  accent?: "civic" | "teal";
}) {
  const accentBg = accent === "teal" ? "from-teal-700 via-teal-600 to-civic-700" : "from-civic-800 via-civic-700 to-teal-600";
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className={`relative hidden overflow-hidden bg-gradient-to-br ${accentBg} p-10 text-white lg:flex lg:flex-col lg:justify-between`}>
        <div className="pointer-events-none absolute -right-24 top-16 h-72 w-72 rounded-full bg-white/10 blur-2xl" aria-hidden />
        <div className="pointer-events-none absolute -left-16 bottom-10 h-64 w-64 rounded-full bg-teal-300/20 blur-2xl" aria-hidden />

        <Link to="/" className="relative inline-flex items-center gap-2 text-sm font-medium text-white/80 hover:text-white">
          <ArrowLeft className="h-4 w-4" /> Back to civicmind.ai
        </Link>

        <div className="relative max-w-md">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/10 px-3 py-1 text-[11px] font-bold uppercase tracking-wider">
            <ShieldCheck className="h-3.5 w-3.5" /> {badge ?? "Secure civic platform"}
          </span>
          <h2 className="mt-5 font-display text-3xl font-bold leading-tight">
            A complaint is a promise. We make sure it is kept.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-white/80">
            Civic Mind AI classifies, routes, prioritises and verifies every civic complaint — with a complete audit
            trail from submission to verified resolution.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-white/85">
            {[
              "AI routing to the correct department",
              "Live status tracking and notifications",
              "Before/after evidence with calibrated AI verification",
              "Officers keep final approval authority",
            ].map((item) => (
              <li key={item} className="flex items-center gap-2.5">
                <span className="h-1.5 w-1.5 rounded-full bg-teal-300" /> {item}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-white/60">
          Role-based access · JWT sessions · Every action audit-logged
        </p>
      </div>

      <div className="flex flex-col justify-center px-5 py-10 sm:px-10">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 flex items-center justify-between">
            <Brand />
            <Link to="/" className="text-xs font-medium text-ink-500 hover:text-ink-800 lg:hidden">
              Home
            </Link>
          </div>
          <h1 className="font-display text-2xl font-bold text-ink-900">{title}</h1>
          <p className="mt-1.5 text-sm text-ink-500">{subtitle}</p>
          <div className="mt-7">{children}</div>
          {footer && <div className="mt-6 text-sm text-ink-500">{footer}</div>}
        </div>
      </div>
    </div>
  );
}
