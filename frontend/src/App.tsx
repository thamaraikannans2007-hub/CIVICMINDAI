import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, homePathFor, useAuth } from "./lib/auth";
import { NotificationProvider } from "./lib/notifications";
import { ProtectedRoute } from "./components/layout/ProtectedRoute";
import { PortalLayout } from "./components/layout/PortalLayout";
import { LandingPage } from "./pages/LandingPage";
import { CitizenLoginPage } from "./pages/auth/CitizenLoginPage";
import { CitizenRegisterPage } from "./pages/auth/CitizenRegisterPage";
import { OfficerLoginPage } from "./pages/auth/OfficerLoginPage";
import { OfficerRegisterPage } from "./pages/auth/OfficerRegisterPage";
import { ForgotPasswordPage, ResetPasswordPage } from "./pages/auth/PasswordPages";
import { CitizenDashboardPage } from "./pages/citizen/CitizenDashboardPage";
import { MyComplaintsPage } from "./pages/citizen/MyComplaintsPage";
import { NewComplaintPage } from "./pages/citizen/NewComplaintPage";
import { CitizenComplaintDetailPage } from "./pages/citizen/CitizenComplaintDetailPage";
import { AdminDashboardPage } from "./pages/admin/AdminDashboardPage";
import { AdminComplaintsPage } from "./pages/admin/AdminComplaintsPage";
import { AdminComplaintDetailPage } from "./pages/admin/AdminComplaintDetailPage";
import { AnalyticsPage } from "./pages/admin/AnalyticsPage";
import { DepartmentsPage } from "./pages/admin/DepartmentsPage";
import { OfficersPage } from "./pages/admin/OfficersPage";
import { AuditLogsPage } from "./pages/admin/AuditLogsPage";
import { NotificationsPage } from "./pages/shared/NotificationsPage";
import { ProfilePage } from "./pages/shared/ProfilePage";

const CITIZEN_ROLES = ["CITIZEN"] as const;
const STAFF_ROLES = ["OFFICER", "DEPARTMENT_ADMIN", "SUPER_ADMIN"] as const;

function PortalRedirect() {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={homePathFor(user)} replace />;
}

function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 px-6 text-center">
      <p className="font-display text-5xl font-bold text-ink-300">404</p>
      <h1 className="font-display text-xl font-semibold text-ink-900">This page does not exist</h1>
      <a href="/" className="btn-primary mt-2">
        Back to Civic Mind AI
      </a>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <NotificationProvider>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<CitizenLoginPage />} />
          <Route path="/register" element={<CitizenRegisterPage />} />
          <Route path="/officer-login" element={<OfficerLoginPage />} />
          <Route path="/officer-register" element={<OfficerRegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/portal" element={<PortalRedirect />} />

          {/* Citizen portal */}
          <Route
            path="/citizen"
            element={
              <ProtectedRoute roles={[...CITIZEN_ROLES]}>
                <PortalLayout variant="citizen" />
              </ProtectedRoute>
            }
          >
            <Route index element={<CitizenDashboardPage />} />
            <Route path="complaints" element={<MyComplaintsPage />} />
            <Route path="complaints/:id" element={<CitizenComplaintDetailPage />} />
            <Route path="new" element={<NewComplaintPage />} />
            <Route path="notifications" element={<NotificationsPage basePath="/citizen" />} />
            <Route path="profile" element={<ProfilePage variant="citizen" />} />
          </Route>

          {/* Government portal */}
          <Route
            path="/admin"
            element={
              <ProtectedRoute roles={[...STAFF_ROLES]}>
                <PortalLayout variant="admin" />
              </ProtectedRoute>
            }
          >
            <Route index element={<AdminDashboardPage />} />
            <Route path="complaints" element={<AdminComplaintsPage />} />
            <Route path="complaints/:id" element={<AdminComplaintDetailPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="notifications" element={<NotificationsPage basePath="/admin" />} />
            <Route path="profile" element={<ProfilePage variant="admin" />} />
            <Route
              path="super/departments"
              element={
                <ProtectedRoute roles={["SUPER_ADMIN"]}>
                  <DepartmentsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="super/officers"
              element={
                <ProtectedRoute roles={["SUPER_ADMIN", "DEPARTMENT_ADMIN"]}>
                  <OfficersPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="super/audit"
              element={
                <ProtectedRoute roles={["SUPER_ADMIN"]}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </NotificationProvider>
    </AuthProvider>
  );
}
