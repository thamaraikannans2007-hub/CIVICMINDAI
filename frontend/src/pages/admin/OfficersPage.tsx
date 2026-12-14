import { useEffect, useState } from "react";
import { Search, UserPlus, Users } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/States";
import { Modal } from "../../components/ui/Modal";
import { Input, Select } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useNotifications } from "../../lib/notifications";
import type { Department, User } from "../../lib/types";
import { formatDate } from "../../lib/utils";

interface OfficerRow extends User {
  open_cases?: number;
}

const emptyForm = {
  full_name: "",
  email: "",
  password: "",
  role: "OFFICER",
  department: "",
  designation: "",
  contact_phone: "",
  officer_id: "",
};

export function OfficersPage() {
  const { isSuperAdmin } = useAuth();
  const { pushToast } = useNotifications();
  const [officers, setOfficers] = useState<OfficerRow[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [deptTarget, setDeptTarget] = useState<OfficerRow | null>(null);
  const [deptSelection, setDeptSelection] = useState<number[]>([]);
  const [deptSaving, setDeptSaving] = useState(false);

  const load = () => {
    setLoading(true);
    setError("");
    api
      .get<OfficerRow[]>("/api/officers/", { params: { page_size: 100, ...(search ? { search } : {}) } })
      .then(({ data }) => setOfficers(data))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load officer accounts."))
      .finally(() => setLoading(false));
  };

  useEffect(load, [search]);
  useEffect(() => {
    api.get<Department[]>("/api/departments/", { params: { page_size: 50, active_only: "true" } }).then(({ data }) => setDepartments(data)).catch(() => undefined);
  }, []);

  const createOfficer = async () => {
    setSaving(true);
    try {
      const payload: Record<string, string | number | boolean> = {
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        role: form.role,
        designation: form.designation.trim(),
        contact_phone: form.contact_phone.trim(),
      };
      if (form.officer_id.trim()) payload.officer_id = form.officer_id.trim();
      if (form.department) payload.department = Number(form.department);
      await api.post("/api/officers/", payload);
      pushToast("Officer account created", `${form.full_name} can now sign in to the government portal.`, "success");
      setModalOpen(false);
      setForm(emptyForm);
      load();
    } catch (err) {
      pushToast("Could not create account", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (officer: OfficerRow) => {
    try {
      await api.post(`/api/officers/${officer.id}/status/`, { is_active: !officer.is_active });
      pushToast("Account updated", `${officer.full_name} is now ${!officer.is_active ? "active" : "inactive"}.`, "success");
      load();
    } catch (err) {
      pushToast("Could not update account", err instanceof ApiError ? err.message : "Try again.", "error");
    }
  };

  const openDepartments = (officer: OfficerRow) => {
    setDeptTarget(officer);
    setDeptSelection(
      officer.departments?.length ? officer.departments : officer.department ? [officer.department] : [],
    );
  };

  const saveDepartments = async () => {
    if (!deptTarget) return;
    setDeptSaving(true);
    try {
      await api.patch(`/api/officers/${deptTarget.id}/`, { departments: deptSelection });
      pushToast(
        "Department access updated",
        `${deptTarget.full_name} can now work on ${deptSelection.length || 1} department(s) with one login.`,
        "success",
      );
      setDeptTarget(null);
      load();
    } catch (err) {
      pushToast("Could not update departments", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setDeptSaving(false);
    }
  };

  const changeRole = async (officer: OfficerRow, role: string) => {
    try {
      await api.patch(`/api/officers/${officer.id}/`, { role });
      pushToast("Role updated", `${officer.full_name} is now ${role.replaceAll("_", " ").toLowerCase()}.`, "success");
      load();
    } catch (err) {
      pushToast("Could not change role", err instanceof ApiError ? err.message : "Try again.", "error");
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Super Admin"
        title="Officer accounts"
        description="Register officers, assign departments and control account status. Citizens can never be created here."
        actions={
          isSuperAdmin && (
            <button className="btn-primary" onClick={() => setModalOpen(true)}>
              <UserPlus className="h-4 w-4" /> Register officer
            </button>
          )
        }
      />

      <div className="card mb-5 p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
          <input
            className="input pl-9"
            placeholder="Search by name, email or officer ID"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search officers"
          />
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={load} />}
      {loading && <LoadingBlock label="Loading officer accounts…" rows={4} />}

      {!loading && !error && officers.length === 0 && (
        <EmptyState icon={<Users className="h-6 w-6" />} title="No officer accounts" description="Register the first officer to start assigning complaints." />
      )}

      {!loading && officers.length > 0 && (
        <div className="card overflow-hidden">
          <div className="table-wrap">
            <table className="table-base">
              <thead>
                <tr>
                  <th>Officer</th>
                  <th>Department</th>
                  <th>Role</th>
                  <th>Open cases</th>
                  <th>Status</th>
                  <th>Joined</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {officers.map((officer) => (
                  <tr key={officer.id}>
                    <td>
                      <p className="font-semibold text-ink-900">{officer.full_name}</p>
                      <p className="text-xs text-ink-500">{officer.email}</p>
                      <p className="text-[11px] text-ink-400">
                        {officer.officer_id || "No officer ID"} {officer.designation ? `· ${officer.designation}` : ""}
                      </p>
                    </td>
                    <td className="text-sm text-ink-700">{officer.department_names?.length ? officer.department_names.join(", ") : officer.department_name ?? "—"}</td>
                    <td>
                      {isSuperAdmin ? (
                        <select
                          className="rounded-md border border-ink-200 bg-white px-2 py-1 text-xs font-medium text-ink-700"
                          value={officer.role}
                          onChange={(event) => void changeRole(officer, event.target.value)}
                          aria-label={`Role for ${officer.full_name}`}
                        >
                          <option value="OFFICER">Officer</option>
                          <option value="DEPARTMENT_ADMIN">Department admin</option>
                          <option value="SUPER_ADMIN">Super admin</option>
                        </select>
                      ) : (
                        <span className="text-xs text-ink-600">{officer.role_label}</span>
                      )}
                    </td>
                    <td className="text-sm text-ink-700">{officer.open_cases ?? "—"}</td>
                    <td>
                      <span
                        className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase ring-1 ring-inset ${
                          officer.is_active ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-rose-50 text-rose-700 ring-rose-200"
                        }`}
                      >
                        {officer.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap text-sm text-ink-600">{formatDate(officer.date_joined)}</td>
                    <td>
                      <div className="flex flex-col items-start gap-1">
                        <button className="btn-ghost btn-sm" onClick={() => void toggleStatus(officer)}>
                          {officer.is_active ? "Deactivate" : "Activate"}
                        </button>
                        {isSuperAdmin && (
                          <button className="btn-ghost btn-sm" onClick={() => openDepartments(officer)}>
                            Departments
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal
        open={modalOpen}
        title="Register a government officer"
        description="The officer signs in through the government portal with this email and password."
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModalOpen(false)}>Cancel</button>
            <button
              className="btn-primary"
              onClick={() => void createOfficer()}
              disabled={saving || !form.full_name.trim() || !form.email.trim() || form.password.length < 8 || (form.role !== "SUPER_ADMIN" && !form.department)}
            >
              {saving && <Spinner className="h-4 w-4 text-white" />} Create account
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <Input label="Full name" required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} />
          <Input label="Official email" type="email" required value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
          <Input
            label="Temporary password"
            type="password"
            required
            value={form.password}
            onChange={(event) => setForm({ ...form, password: event.target.value })}
            hint="Minimum 8 characters. Ask the officer to change it after signing in."
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Select label="Role" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value })}>
              <option value="OFFICER">Government officer</option>
              <option value="DEPARTMENT_ADMIN">Department admin</option>
              <option value="SUPER_ADMIN">Super admin</option>
            </Select>
            <Select
              label="Department"
              value={form.department}
              onChange={(event) => setForm({ ...form, department: event.target.value })}
              disabled={form.role === "SUPER_ADMIN"}
              hint={form.role === "SUPER_ADMIN" ? "Super admins work across departments." : undefined}
            >
              <option value="">Select department</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Designation" value={form.designation} onChange={(event) => setForm({ ...form, designation: event.target.value })} placeholder="Assistant Engineer" />
            <Input label="Contact number" value={form.contact_phone} onChange={(event) => setForm({ ...form, contact_phone: event.target.value })} />
          </div>
          <Input
            label="Officer ID (optional)"
            value={form.officer_id}
            onChange={(event) => setForm({ ...form, officer_id: event.target.value })}
            hint="Leave blank to generate automatically (e.g. OFC-0006)."
          />
        </div>
      </Modal>

      <Modal
        open={Boolean(deptTarget)}
        title="Departments this login can handle"
        description="One email and password can cover several departments. Tick every queue this account should work on; the primary department always stays included."
        onClose={() => setDeptTarget(null)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setDeptTarget(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => void saveDepartments()} disabled={deptSaving}>
              {deptSaving && <Spinner className="h-4 w-4 text-white" />} Save departments
            </button>
          </>
        }
      >
        <div className="grid gap-2 sm:grid-cols-2">
          {departments.map((department) => {
            const checked = deptSelection.includes(department.id);
            return (
              <label
                key={department.id}
                className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-sm transition ${
                  checked
                    ? "border-civic-400 bg-civic-50 text-civic-900"
                    : "border-ink-200 bg-white text-ink-700 hover:border-ink-300"
                }`}
              >
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-ink-300 text-civic-700 focus:ring-civic-500"
                  checked={checked}
                  onChange={() =>
                    setDeptSelection((current) =>
                      current.includes(department.id)
                        ? current.filter((id) => id !== department.id)
                        : [...current, department.id],
                    )
                  }
                />
                <span className="font-medium">{department.name}</span>
              </label>
            );
          })}
        </div>
      </Modal>
    </div>
  );
}
