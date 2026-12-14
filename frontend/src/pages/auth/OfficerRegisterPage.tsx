import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { AuthShell } from "../../components/layout/AuthShell";
import { Input } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { cn } from "../../lib/utils";

interface RegisterOptions {
  self_registration_enabled: boolean;
  departments: { id: number; code: string; name: string }[];
}

const initial = {
  full_name: "",
  email: "",
  mobile: "",
  designation: "",
  password: "",
  password_confirm: "",
};

export function OfficerRegisterPage() {
  const { registerOfficer } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(initial);
  const [selectedDepartments, setSelectedDepartments] = useState<number[]>([]);
  const [options, setOptions] = useState<RegisterOptions | null>(null);
  const [optionsError, setOptionsError] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api
      .get<RegisterOptions>("/api/auth/officer/register-options/")
      .then(({ data }) => setOptions(data))
      .catch((err) => setOptionsError(err instanceof ApiError ? err.message : "Could not load the department list."));
  }, []);

  const update =
    (key: keyof typeof initial) =>
    (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm((current) => ({ ...current, [key]: event.target.value }));

  const toggleDepartment = (id: number) =>
    setSelectedDepartments((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setErrors({});
    if (form.password !== form.password_confirm) {
      setErrors({ password_confirm: "Passwords do not match." });
      return;
    }
    if (!selectedDepartments.length) {
      setErrors({ department: "Choose at least one department." });
      return;
    }
    setSubmitting(true);
    try {
      await registerOfficer({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        mobile: form.mobile.trim(),
        department: selectedDepartments[0],
        departments: selectedDepartments,
        designation: form.designation.trim(),
        password: form.password,
        password_confirm: form.password_confirm,
      });
      navigate("/admin", { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.details && typeof err.details === "object") {
        const flat: Record<string, string> = {};
        Object.entries(err.details as Record<string, unknown>).forEach(([key, value]) => {
          flat[key] = Array.isArray(value) ? String(value[0]) : String(value);
        });
        setErrors(flat);
        if (!Object.keys(flat).length) setError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : "Could not create your government profile.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const closed = options ? !options.self_registration_enabled : false;

  return (
    <AuthShell
      title="Create your government profile"
      subtitle="Register your department account once, then sign in to the government portal to work on civic cases."
      badge="Government access"
      footer={
        <div className="space-y-2">
          <p>
            Already registered?{" "}
            <Link to="/officer-login" className="link">
              Sign in to the government portal
            </Link>
          </p>
          <p>
            Citizen?{" "}
            <Link to="/register" className="link">
              Create a citizen account
            </Link>
          </p>
          <p className="flex items-start gap-2 rounded-lg bg-ink-50 p-3 text-xs text-ink-500">
            <ShieldCheck className="mt-0.5 h-4 w-4 flex-shrink-0 text-ink-400" />
            New profiles are created with officer access only. Department admin and Super Admin roles are granted by an
            existing administrator, and every account action is audit-logged.
          </p>
        </div>
      }
    >
      {closed ? (
        <div className="space-y-4">
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm font-medium text-amber-800">
            Self-registration is currently closed. Ask your Super Admin to create your government account.
          </p>
          <Link to="/officer-login" className="btn-primary w-full">
            <ArrowRight className="h-4 w-4" /> Back to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Input
            label="Full name"
            required
            value={form.full_name}
            onChange={update("full_name")}
            error={errors.full_name}
            placeholder="Ravi Kumar"
            autoComplete="name"
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Official email address"
              type="email"
              required
              value={form.email}
              onChange={update("email")}
              error={errors.email}
              placeholder="officer@civicmind.gov"
              autoComplete="email"
            />
            <Input
              label="Mobile number"
              value={form.mobile}
              onChange={update("mobile")}
              error={errors.mobile}
              placeholder="+91 98765 43210"
              autoComplete="tel"
            />
          </div>
          <div>
            <p className="label">
              Departments you work for<span className="ml-0.5 text-rose-500">*</span>
            </p>
            <p className="hint">
              Pick every department this one login should handle. The first one you tick becomes your primary department.
            </p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {(options?.departments ?? []).map((department) => {
                const checked = selectedDepartments.includes(department.id);
                return (
                  <label
                    key={department.id}
                    className={cn(
                      "flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-sm transition",
                      checked
                        ? "border-civic-400 bg-civic-50 text-civic-900"
                        : "border-ink-200 bg-white text-ink-700 hover:border-ink-300",
                    )}
                  >
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded border-ink-300 text-civic-700 focus:ring-civic-500"
                      checked={checked}
                      onChange={() => toggleDepartment(department.id)}
                    />
                    <span className="font-medium">{department.name}</span>
                    {selectedDepartments[0] === department.id && (
                      <span className="ml-auto rounded-full bg-civic-700 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                        Primary
                      </span>
                    )}
                  </label>
                );
              })}
            </div>
            {!options && !optionsError && <p className="hint">Loading departments…</p>}
            {optionsError && <p className="error-text">{optionsError}</p>}
            {errors.department && <p className="error-text">{errors.department}</p>}
          </div>
          <Input
            label="Designation"
            required
            value={form.designation}
            onChange={update("designation")}
            error={errors.designation}
            placeholder="Field Officer"
          />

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

          {error && (
            <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm font-medium text-rose-700">
              {error}
            </p>
          )}

          <button type="submit" className="btn-primary w-full" disabled={submitting}>
            {submitting ? <Spinner className="h-4 w-4 text-white" /> : <ArrowRight className="h-4 w-4" />}
            {submitting ? "Creating profile…" : "Create government profile"}
          </button>
          <p className="text-center text-[11px] leading-relaxed text-ink-500">
            You will be signed in straight away and can open the case queues for your department.
          </p>
        </form>
      )}
    </AuthShell>
  );
}
