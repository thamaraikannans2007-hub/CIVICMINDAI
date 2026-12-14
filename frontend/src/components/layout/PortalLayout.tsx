import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  Building2,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  FileClock,
  Gauge,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  Search,
  ShieldCheck,
  User,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../../lib/auth";
import { cn, initials } from "../../lib/utils";
import { Brand } from "./Brand";
import { NotificationBell } from "./NotificationBell";

type NavItem = { to: string; label: string; icon: React.ReactNode; end?: boolean; roles?: string[] };

const CITIZEN_NAV: NavItem[] = [
  { to: "/citizen", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" />, end: true },
  { to: "/citizen/complaints", label: "My complaints", icon: <ClipboardList className="h-4 w-4" /> },
  { to: "/citizen/new", label: "Submit complaint", icon: <PlusCircle className="h-4 w-4" /> },
  { to: "/citizen/notifications", label: "Notifications", icon: <Bell className="h-4 w-4" /> },
  { to: "/citizen/profile", label: "My profile", icon: <User className="h-4 w-4" /> },
];

const ADMIN_NAV: NavItem[] = [
  { to: "/admin", label: "Dashboard", icon: <Gauge className="h-4 w-4" />, end: true },
  { to: "/admin/complaints", label: "All complaints", icon: <ClipboardList className="h-4 w-4" /> },
  { to: "/admin/complaints?scope=pending", label: "Pending", icon: <FileClock className="h-4 w-4" /> },
  { to: "/admin/complaints?scope=assigned", label: "Assigned", icon: <Users className="h-4 w-4" /> },
  { to: "/admin/complaints?high_priority=true", label: "High priority", icon: <ShieldCheck className="h-4 w-4" /> },
  { to: "/admin/complaints?scope=investigation", label: "Investigation", icon: <Search className="h-4 w-4" /> },
  { to: "/admin/complaints?scope=verification", label: "Resolution verification", icon: <CheckCircle2 className="h-4 w-4" /> },
  { to: "/admin/complaints?scope=completed", label: "Completed", icon: <CheckCircle2 className="h-4 w-4" /> },
  { to: "/admin/analytics", label: "Analytics", icon: <BarChart3 className="h-4 w-4" /> },
  { to: "/admin/notifications", label: "Notifications", icon: <Bell className="h-4 w-4" /> },
  { to: "/admin/profile", label: "Officer profile", icon: <User className="h-4 w-4" /> },
];

const SUPER_ADMIN_NAV: NavItem[] = [
  { to: "/admin/super/departments", label: "Departments", icon: <Building2 className="h-4 w-4" /> },
  { to: "/admin/super/officers", label: "Officer accounts", icon: <Users className="h-4 w-4" /> },
  { to: "/admin/super/audit", label: "Audit logs", icon: <FileClock className="h-4 w-4" /> },
];

export function PortalLayout({ variant }: { variant: "citizen" | "admin" }) {
  const { user, logout, isSuperAdmin } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
    setMenuOpen(false);
  }, [location.pathname, location.search]);

  const basePath = variant === "citizen" ? "/citizen" : "/admin";
  const nav = variant === "citizen" ? CITIZEN_NAV : ADMIN_NAV;

  const handleLogout = async () => {
    await logout();
    navigate(variant === "citizen" ? "/login" : "/officer-login");
  };

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-ink-100 px-4">
        <Brand to={basePath} />
        <button className="lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation">
          <X className="h-5 w-5 text-ink-500" />
        </button>
      </div>

      <div className="px-4 pt-4">
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider",
            variant === "citizen" ? "bg-teal-50 text-teal-700" : "bg-civic-50 text-civic-800",
          )}
        >
          {variant === "citizen" ? "Citizen portal" : "Government portal"}
        </span>
      </div>

      <nav className="thin-scroll mt-3 flex-1 overflow-y-auto px-3 pb-4" aria-label="Main navigation">
        <ul className="space-y-1">
          {nav.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                    isActive && item.to === location.pathname + location.search
                      ? "bg-civic-700 text-white shadow-sm"
                      : isActive && !item.to.includes("?")
                        ? "bg-civic-700 text-white shadow-sm"
                        : "text-ink-600 hover:bg-ink-100 hover:text-ink-900",
                  )
                }
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </NavLink>
            </li>
          ))}
        </ul>

        {variant === "admin" && isSuperAdmin && (
          <>
            <p className="mt-5 px-3 text-[10px] font-bold uppercase tracking-wider text-ink-400">Super Admin</p>
            <ul className="mt-1 space-y-1">
              {SUPER_ADMIN_NAV.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                        isActive ? "bg-ink-900 text-white" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900",
                      )
                    }
                  >
                    {item.icon}
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </>
        )}
      </nav>

      <div className="border-t border-ink-100 p-3">
        <Link to="/" className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink-500 hover:bg-ink-100">
          <Building2 className="h-3.5 w-3.5" /> Public site
        </Link>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-ink-100">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-ink-200 bg-white lg:block">{sidebar}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 animate-fade-in bg-white shadow-lift">{sidebar}</aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-ink-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
              <Menu className="h-5 w-5 text-ink-600" />
            </button>
            <div className="hidden sm:block">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-400">
                {variant === "citizen" ? "Citizen dashboard" : "Government admin panel"}
              </p>
              <p className="text-sm font-semibold text-ink-900">
                {user?.full_name}
                {user?.officer_id ? ` · ${user.officer_id}` : ""}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <NotificationBell basePath={basePath} />
            <div className="relative">
              <button
                onClick={() => setMenuOpen((value) => !value)}
                className="flex items-center gap-2 rounded-lg border border-ink-200 bg-white py-1.5 pl-1.5 pr-2.5 transition hover:border-ink-300"
                aria-expanded={menuOpen}
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-md bg-civic-700 text-[11px] font-bold text-white">
                  {initials(user?.full_name ?? "C")}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-ink-400" />
              </button>
              {menuOpen && (
                <div className="absolute right-0 z-30 mt-2 w-60 overflow-hidden rounded-xl border border-ink-200 bg-white shadow-lift">
                  <div className="border-b border-ink-100 px-4 py-3">
                    <p className="truncate text-sm font-semibold text-ink-900">{user?.full_name}</p>
                    <p className="truncate text-xs text-ink-500">{user?.email}</p>
                    <p className="mt-1 inline-flex rounded-full bg-ink-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-ink-600">
                      {user?.role_label}
                    </p>
                  </div>
                  <Link to={`${basePath}/profile`} className="flex items-center gap-2 px-4 py-2.5 text-sm text-ink-700 hover:bg-ink-50">
                    <User className="h-4 w-4" /> Profile
                  </Link>
                  <button
                    onClick={() => void handleLogout()}
                    className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-rose-600 hover:bg-rose-50"
                  >
                    <LogOut className="h-4 w-4" /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
