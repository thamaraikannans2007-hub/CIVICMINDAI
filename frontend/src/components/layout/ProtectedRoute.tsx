import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../../lib/auth";
import { Spinner } from "../ui/States";
import type { Role } from "../../lib/types";

export function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles: Role[];
}) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading && !user) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  if (!user) {
    const loginPath = location.pathname.startsWith("/admin") ? "/officer-login" : "/login";
    return <Navigate to={loginPath} replace state={{ from: location.pathname }} />;
  }

  if (!roles.includes(user.role)) {
    return <Navigate to={user.role === "CITIZEN" ? "/citizen" : "/admin"} replace />;
  }

  return <>{children}</>;
}
