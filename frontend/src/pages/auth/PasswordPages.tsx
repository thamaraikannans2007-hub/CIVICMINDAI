import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { KeyRound, MailCheck } from "lucide-react";
import { AuthShell } from "../../components/layout/AuthShell";
import { Input } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const { data } = await api.post<{ detail: string }>("/api/auth/password/forgot/", { email: email.trim() });
      setSent(data.detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send the reset link.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter the email address on your account and we will send a secure reset link."
      footer={
        <p>
          Remembered it?{" "}
          <Link to="/login" className="link">
            Back to sign in
          </Link>
        </p>
      }
    >
      {sent ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5">
          <MailCheck className="h-6 w-6 text-emerald-700" />
          <p className="mt-3 text-sm font-semibold text-emerald-900">Check your inbox</p>
          <p className="mt-1 text-sm text-emerald-800">{sent}</p>
          <p className="mt-3 text-xs text-emerald-700">
            In development the reset link is printed in the backend console (email backend = console).
          </p>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Input
            label="Email address"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@example.com"
          />
          {error && (
            <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-700">
              {error}
            </p>
          )}
          <button type="submit" className="btn-primary w-full" disabled={submitting}>
            {submitting ? <Spinner className="h-4 w-4 text-white" /> : <KeyRound className="h-4 w-4" />}
            {submitting ? "Sending…" : "Send reset link"}
          </button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [form, setForm] = useState({ token: params.get("token") ?? "", password: "", confirm: "" });
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (form.password !== form.confirm) {
      setError("The two passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await api.post("/api/auth/password/reset/", { token: form.token, new_password: form.password });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reset the password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="Paste the token from your reset email and set a new password."
      footer={
        <p>
          <Link to="/login" className="link">
            Back to sign in
          </Link>
        </p>
      }
    >
      {done ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5">
          <p className="text-sm font-semibold text-emerald-900">Password updated</p>
          <p className="mt-1 text-sm text-emerald-800">You can now sign in with your new password.</p>
          <Link to="/login" className="btn-primary mt-4">
            Go to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Input
            label="Reset token"
            required
            value={form.token}
            onChange={(event) => setForm({ ...form, token: event.target.value })}
            hint="The token is included in the reset link."
          />
          <Input
            label="New password"
            type="password"
            required
            value={form.password}
            onChange={(event) => setForm({ ...form, password: event.target.value })}
            autoComplete="new-password"
          />
          <Input
            label="Confirm new password"
            type="password"
            required
            value={form.confirm}
            onChange={(event) => setForm({ ...form, confirm: event.target.value })}
            autoComplete="new-password"
          />
          {error && (
            <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-700">
              {error}
            </p>
          )}
          <button type="submit" className="btn-primary w-full" disabled={submitting}>
            {submitting ? <Spinner className="h-4 w-4 text-white" /> : <KeyRound className="h-4 w-4" />}
            {submitting ? "Updating…" : "Update password"}
          </button>
        </form>
      )}
    </AuthShell>
  );
}
