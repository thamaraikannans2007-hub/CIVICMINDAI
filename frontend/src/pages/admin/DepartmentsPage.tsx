import { useEffect, useState } from "react";
import { Building2, Pencil, Plus } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { ErrorState, LoadingBlock } from "../../components/ui/States";
import { Modal } from "../../components/ui/Modal";
import { Input, Select, Textarea } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ApiError, api } from "../../lib/api";
import { useNotifications } from "../../lib/notifications";
import type { Department } from "../../lib/types";

const DEPARTMENT_CODES = [
  "MUNICIPAL_CORPORATION",
  "ROAD_MAINTENANCE",
  "WATER_SUPPLY",
  "SANITATION",
  "ELECTRICITY",
  "DRAINAGE",
  "PUBLIC_HEALTH",
];

const emptyForm = {
  code: "MUNICIPAL_CORPORATION",
  name: "",
  description: "",
  contact_email: "",
  contact_phone: "",
  head_name: "",
  is_active: true,
};

export function DepartmentsPage() {
  const { pushToast } = useNotifications();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Department | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);

  const load = () => {
    setLoading(true);
    setError("");
    api
      .get<Department[]>("/api/departments/", { params: { page_size: 50 } })
      .then(({ data }) => setDepartments(data))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load departments."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setModalOpen(true);
  };

  const openEdit = (department: Department) => {
    setEditing(department);
    setForm({
      code: department.code,
      name: department.name,
      description: department.description,
      contact_email: department.contact_email,
      contact_phone: department.contact_phone,
      head_name: department.head_name,
      is_active: department.is_active,
    });
    setModalOpen(true);
  };

  const save = async () => {
    setSaving(true);
    try {
      if (editing) {
        await api.patch(`/api/departments/${editing.id}/`, form);
        pushToast("Department updated", `${form.name} saved.`, "success");
      } else {
        await api.post("/api/departments/", form);
        pushToast("Department created", `${form.name} is now available for routing.`, "success");
      }
      setModalOpen(false);
      load();
    } catch (err) {
      pushToast("Could not save", err instanceof ApiError ? err.message : "Try again.", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Super Admin"
        title="Government departments"
        description="Departments are the routing targets for complaints. Deactivating one keeps its history intact."
        actions={
          <button className="btn-primary" onClick={openCreate}>
            <Plus className="h-4 w-4" /> New department
          </button>
        }
      />

      {error && <ErrorState message={error} onRetry={load} />}
      {loading && <LoadingBlock label="Loading departments…" rows={4} />}

      {!loading && !error && (
        <div className="card overflow-hidden">
          <div className="table-wrap">
            <table className="table-base">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>Code</th>
                  <th>Head</th>
                  <th>Officers</th>
                  <th>Open cases</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {departments.map((department) => (
                  <tr key={department.id}>
                    <td>
                      <p className="flex items-center gap-2 font-semibold text-ink-900">
                        <Building2 className="h-3.5 w-3.5 text-civic-600" /> {department.name}
                      </p>
                      <p className="mt-0.5 max-w-sm text-xs text-ink-500">{department.description || "No description"}</p>
                    </td>
                    <td className="font-mono text-xs text-ink-600">{department.code}</td>
                    <td className="text-sm text-ink-700">{department.head_name || "—"}</td>
                    <td className="text-sm text-ink-700">{department.officer_count}</td>
                    <td className="text-sm text-ink-700">{department.open_complaints}</td>
                    <td>
                      <span
                        className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase ring-1 ring-inset ${
                          department.is_active
                            ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                            : "bg-ink-100 text-ink-600 ring-ink-200"
                        }`}
                      >
                        {department.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td>
                      <button className="btn-ghost btn-sm" onClick={() => openEdit(department)}>
                        <Pencil className="h-3.5 w-3.5" /> Edit
                      </button>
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
        title={editing ? `Edit ${editing.name}` : "Create a government department"}
        description="Only the Super Admin can create or modify departments."
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModalOpen(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => void save()} disabled={saving || !form.name.trim()}>
              {saving && <Spinner className="h-4 w-4 text-white" />} {editing ? "Save changes" : "Create department"}
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <Select label="Department code" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} disabled={!!editing}>
            {DEPARTMENT_CODES.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </Select>
          <Input label="Name" required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <Textarea label="Description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Contact email" type="email" value={form.contact_email} onChange={(event) => setForm({ ...form, contact_email: event.target.value })} />
            <Input label="Contact phone" value={form.contact_phone} onChange={(event) => setForm({ ...form, contact_phone: event.target.value })} />
          </div>
          <Input label="Department head" value={form.head_name} onChange={(event) => setForm({ ...form, head_name: event.target.value })} />
          <label className="flex items-center gap-2 text-sm text-ink-700">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => setForm({ ...form, is_active: event.target.checked })}
              className="h-4 w-4 rounded border-ink-300 text-civic-700"
            />
            Active (available for new complaint routing)
          </label>
        </div>
      </Modal>
    </div>
  );
}
