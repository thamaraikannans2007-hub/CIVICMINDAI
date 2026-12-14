import { useState } from "react";
import { KeyRound, Save, ShieldCheck } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { Input } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useNotifications } from "../../lib/notifications";
import { formatDate } from "../../lib/utils";

export function ProfilePage({ variant }: { variant: "citizen" | "admin" }) {
  const { user, updateProfile } = useAuth();
  const { pushToast } = useNotifications();
  const [form, setForm] = useState({
    full_name: user?.full_name ?? "",
    mobile: user?.mobile ?? "",
    address: user?.address ?? "",
    city: user?.city ?? "",
    ward: user?.ward ?? "",
    designation: user?.designation ?? "",
    contact_phone: user?.contact_phone ?? "",
  });
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "", confirm: "" });
  const [saving, setSaving] = useState(false);
  const [changing, setChanging] = useState(false);

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: event.target.value });

  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await updateProfile(form);
      pushToast("Profile updated", "Your details were saved.", "success");
    } catch (err) {
      pushToast("Could not save profile", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setSaving(false);
    }
  };

  const changePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    if (passwords.new_password !== passwords.confirm) {
      pushToast("Passwords do not match", "Re-enter the new password.", "error");
      return;
    }
    setChanging(true);
    try {
      await api.post("/api/auth/password/change/", {
        current_password: passwords.current_password,
        new_password: passwords.new_password,
      });
      setPasswords({ current_password: "", new_password: "", confirm: "" });
      pushToast("Password updated", "Use the new password next time you sign in.", "success");
    } catch (err) {
      pushToast("Could not change password", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setChanging(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title={variant === "citizen" ? "My profile" : "Officer profile"}
        description="Keep your contact details current so the platform can reach you about your cases."
      />

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <form onSubmit={saveProfile} className="card-pad space-y-4">
          <h2 className="h3">Profile details</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Full name" required value={form.full_name} onChange={update("full_name")} />
            <Input label="Email address" value={user?.email ?? ""} disabled hint="Email changes require administrator support." />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Mobile number" value={form.mobile} onChange={update("mobile")} />
            {variant === "citizen" ? (
              <Input label="Ward / locality" value={form.ward} onChange={update("ward")} />
            ) : (
              <Input label="Contact number" value={form.contact_phone} onChange={update("contact_phone")} />
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Address" value={form.address} onChange={update("address")} />
            <Input label="City" value={form.city} onChange={update("city")} />
          </div>
          {variant === "admin" && <Input label="Designation" value={form.designation} onChange={update("designation")} />}
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? <Spinner className="h-4 w-4 text-white" /> : <Save className="h-4 w-4" />}
            {saving ? "Saving…" : "Save changes"}
          </button>
        </form>

        <div className="space-y-6">
          <section className="card-pad">
            <h2 className="h3">Account</h2>
            <dl className="mt-3 space-y-2.5 text-sm">
              {[
                ["Role", user?.role_label ?? "—"],
                ["Account status", user?.is_active ? "Active" : "Inactive"],
                ["Officer ID", user?.officer_id || "—"],
                ["Departments", user?.department_names?.length ? user.department_names.join(", ") : user?.department_name ?? "—"],
                ["Member since", formatDate(user?.date_joined)],
                ["Last sign in", user?.last_login ? formatDate(user.last_login, true) : "—"],
              ].map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-3">
                  <dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">{label}</dt>
                  <dd className="text-right text-ink-800">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 flex items-start gap-2 rounded-lg bg-ink-50 p-3 text-[11px] leading-relaxed text-ink-500">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-teal-600" />
              Your session uses a JWT access token that refreshes automatically and is cleared on sign out.
            </p>
          </section>

          <form onSubmit={changePassword} className="card-pad space-y-4">
            <h2 className="h3 flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-civic-700" /> Change password
            </h2>
            <Input
              label="Current password"
              type="password"
              required
              value={passwords.current_password}
              onChange={(event) => setPasswords({ ...passwords, current_password: event.target.value })}
              autoComplete="current-password"
            />
            <Input
              label="New password"
              type="password"
              required
              value={passwords.new_password}
              onChange={(event) => setPasswords({ ...passwords, new_password: event.target.value })}
              hint="At least 8 characters."
              autoComplete="new-password"
            />
            <Input
              label="Confirm new password"
              type="password"
              required
              value={passwords.confirm}
              onChange={(event) => setPasswords({ ...passwords, confirm: event.target.value })}
              autoComplete="new-password"
            />
            <button type="submit" className="btn-ghost" disabled={changing}>
              {changing ? <Spinner className="h-4 w-4" /> : <KeyRound className="h-4 w-4" />}
              {changing ? "Updating…" : "Update password"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
