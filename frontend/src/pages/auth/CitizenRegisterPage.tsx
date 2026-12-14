import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { AuthShell } from "../../components/layout/AuthShell";
import { Input } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError } from "../../lib/api";
import { useAuth } from "../../lib/auth";

const initial = {
  full_name: "",
  email: "",
  mobile: "",
  password: "",
  password_confirm: "",
  address: "",
  city: "",
  ward: "",
};

export function CitizenRegisterPage() {
  const { registerCitizen } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const update = (key: keyof typeof initial) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: event.target.value });

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setErrors({});
    if (form.password !== form.password_confirm) {
      setErrors({ password_confirm: "Passwords do not match." });
      return;
    }
    setSubmitting(true);
    try {
      await registerCitizen({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        mobile: form.mobile.trim(),
        password: form.password,
        password_confirm: form.password_confirm,
        address: form.address.trim(),
        city: form.city.trim(),
        ward: form.ward.trim(),
      });
      navigate("/citizen", { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.details && typeof err.details === "object") {
        const flat: Record<string, string> = {};
        Object.entries(err.details as Record<string, unknown>).forEach(([key, value]) => {
          flat[key] = Array.isArray(value) ? String(value[0]) : String(value);
        });
        setErrors(flat);
        if (!Object.keys(flat).length) setError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : "Registration failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Create your citizen account"
      subtitle="Register once to submit complaints, track progress and verify resolutions."
      accent="teal"
      footer={
        <p>
          Already registered?{" "}
          <Link to="/login" className="link">
            Sign in instead
          </Link>
        </p>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Input label="Full name" required value={form.full_name} onChange={update("full_name")} error={errors.full_name} placeholder="Ananya Sharma" autoComplete="name" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Email address" type="email" required value={form.email} onChange={update("email")} error={errors.email} placeholder="you@example.com" autoComplete="email" />
          <Input label="Mobile number" value={form.mobile} onChange={update("mobile")} error={errors.mobile} placeholder="+91 98765 43210" autoComplete="tel" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="relative">
            <Input
              label="Password"
              type={showPassword ? "text" : "password"}
              required
              value={form.password}
              onChange={update("password")}
              error={errors.password}
              hint="At least 8 characters."
              autoComplete="new-password"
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
          <Input
            label="Confirm password"
            type={showPassword ? "text" : "password"}
            required
            value={form.password_confirm}
            onChange={update("password_confirm")}
            error={errors.password_confirm}
            autoComplete="new-password"
          />
        </div>
        <Input label="Address" value={form.address} onChange={update("address")} error={errors.address} placeholder="12 Gandhi Street" autoComplete="street-address" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="City" value={form.city} onChange={update("city")} error={errors.city} placeholder="Chennai" autoComplete="address-level2" />
          <Input label="Ward / locality" value={form.ward} onChange={update("ward")} error={errors.ward} placeholder="Ward 12" />
        </div>

        {error && (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-700">
            {error}
          </p>
        )}

        <button type="submit" className="btn-accent w-full" disabled={submitting}>
          {submitting ? <Spinner className="h-4 w-4 text-white" /> : <ArrowRight className="h-4 w-4" />}
          {submitting ? "Creating account…" : "Create account"}
        </button>
        <p className="text-center text-[11px] leading-relaxed text-ink-500">
          Your details are stored securely and used only to manage your civic complaints. Officer accounts are created
          by the Super Admin.
        </p>
      </form>
    </AuthShell>
  );
}
