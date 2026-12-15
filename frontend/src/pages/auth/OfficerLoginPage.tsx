import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { AuthShell } from "../../components/layout/AuthShell";
import { Input } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError } from "../../lib/api";
import { homePathFor, useAuth } from "../../lib/auth";

export function OfficerLoginPage() {
  const { loginOfficer } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const user = await loginOfficer(form.email.trim(), form.password);
      const from = (location.state as { from?: string } | null)?.from;
      // Land on the government portal the authenticated role can actually use,
      // unless a deeper in-portal link was requested before sign-in.
      navigate(from && from.startsWith("/admin") ? from : homePathFor(user), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign in failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Government officer sign in"
      subtitle="Department officers and administrators only. Citizen accounts cannot access this portal."
      badge="Government access"
      footer={
        <div className="space-y-2">
          <p>
            Citizen?{" "}
            <Link to="/login" className="link">
              Use the citizen portal
            </Link>
          </p>
          <p>
            New to the portal?{" "}
            <Link to="/officer-register" className="link">
              Create a government profile
            </Link>
          </p>
          <p className="flex items-start gap-2 rounded-lg bg-ink-50 p-3 text-xs text-ink-500">
            <ShieldCheck className="mt-0.5 h-4 w-4 flex-shrink-0 text-ink-400" />
            Create your own officer account for your department, or ask the Super Admin to add you. If your account is
            inactive, contact your department administrator.
          </p>
        </div>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Input
          label="Official email address"
          type="email"
          required
          autoComplete="email"
          value={form.email}
          onChange={(event) => setForm({ ...form, email: event.target.value })}
          placeholder="officer@civicmind.gov"
        />
        <div className="relative">
          <Input
            label="Password"
            type={showPassword ? "text" : "password"}
            required
            autoComplete="current-password"
            value={form.password}
            onChange={(event) => setForm({ ...form, password: event.target.value })}
            placeholder="Your password"
          />
          <button
            type="button"
            onClick={() => setShowPassword((value) => !value)}
            className="absolute right-3 top-[38px] text-ink-400 hover:text-ink-700"
            aria-label={showPassword ? "Hide password" : "Show password"}
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>

        <Link to="/forgot-password" className="inline-block text-xs font-medium text-civic-700 hover:underline">
          Forgot your password?
        </Link>

        {error && (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-700">
            {error}
          </p>
        )}

        <button type="submit" className="btn-primary w-full" disabled={submitting}>
          {submitting ? <Spinner className="h-4 w-4 text-white" /> : <ArrowRight className="h-4 w-4" />}
          {submitting ? "Signing in…" : "Sign in to government portal"}
        </button>
      </form>
    </AuthShell>
  );
}
