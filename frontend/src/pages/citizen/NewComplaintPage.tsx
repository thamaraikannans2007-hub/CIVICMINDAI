import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BrainCircuit, Camera, CheckCircle2, MapPin, Sparkles, Trash2, Upload, Wand2 } from "lucide-react";
import { PageHeader } from "../../components/ui/States";
import { Input, Select, Textarea } from "../../components/ui/Form";
import { Spinner } from "../../components/ui/States";
import { ConfidencePill, PriorityBadge } from "../../components/ui/Badges";
import { ApiError, api } from "../../lib/api";
import { useNotifications } from "../../lib/notifications";
import type { ComplaintDetail } from "../../lib/types";
import { CATEGORY_OPTIONS, titleCase } from "../../lib/utils";

interface Classification {
  category: string;
  confidence: number;
  unknown: boolean;
  probabilities: Record<string, number>;
  algorithm: string;
}

interface PriorityResult {
  priority: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  confidence: number;
  explanation: { top_drivers?: { feature: string; weight: number }[] };
}

const MAX_IMAGES = 6;
const MAX_MB = 10;

export function NewComplaintPage() {
  const navigate = useNavigate();
  const { pushToast } = useNotifications();
  const [form, setForm] = useState({
    title: "",
    description: "",
    category: "ROAD_AND_POTHOLE",
    location_text: "",
    address: "",
    ward: "",
    landmark: "",
    latitude: "",
    longitude: "",
    incident_at: new Date().toISOString().slice(0, 16),
  });
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [classification, setClassification] = useState<Classification | null>(null);
  const [priority, setPriority] = useState<PriorityResult | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [summary, setSummary] = useState("");
  const idempotencyKey = useRef<string>(crypto.randomUUID());

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  // Debounced live AI preview using the real inference endpoints.
  useEffect(() => {
    const title = form.title.trim();
    const description = form.description.trim();
    if (title.length < 8 || description.length < 25) {
      setClassification(null);
      setPriority(null);
      setSummary("");
      return;
    }
    const timer = window.setTimeout(async () => {
      setAiLoading(true);
      try {
        const classify = await api.post<Classification>("/api/ai/classify/", { title, description });
        setClassification(classify.data);
        const [priorityResult, summaryResult] = await Promise.all([
          api.post<PriorityResult>("/api/ai/priority/", {
            title,
            description,
            category: classify.data.category,
          }),
          api.post<{ summary: string }>("/api/ai/summarize/", { title, description }),
        ]);
        setPriority(priorityResult.data);
        setSummary(summaryResult.data.summary);
      } catch {
        setClassification(null);
        setPriority(null);
      } finally {
        setAiLoading(false);
      }
    }, 900);
    return () => window.clearTimeout(timer);
  }, [form.title, form.description]);

  const onFiles = (event: React.ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files ?? []);
    const accepted: File[] = [];
    for (const file of selected) {
      if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
        setErrors((current) => ({ ...current, images: `${file.name}: only JPG, PNG or WEBP photographs are allowed.` }));
        continue;
      }
      if (file.size > MAX_MB * 1024 * 1024) {
        setErrors((current) => ({ ...current, images: `${file.name} is larger than ${MAX_MB} MB.` }));
        continue;
      }
      accepted.push(file);
    }
    const next = [...files, ...accepted].slice(0, MAX_IMAGES);
    setFiles(next);
    setPreviews(next.map((file) => URL.createObjectURL(file)));
    event.target.value = "";
  };

  const removeFile = (index: number) => {
    const next = files.filter((_, position) => position !== index);
    setFiles(next);
    setPreviews(next.map((file) => URL.createObjectURL(file)));
  };

  const useSuggestedCategory = useCallback(() => {
    if (!classification) return;
    setForm((current) => ({ ...current, category: classification.category }));
  }, [classification]);

  const detectedLocation = useMemo(() => {
    if (!navigator.geolocation) return;
    return undefined;
  }, []);

  const detectLocation = () => {
    if (!navigator.geolocation) {
      pushToast("Location unavailable", "Your browser does not support geolocation.", "error");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setForm((current) => ({
          ...current,
          latitude: position.coords.latitude.toFixed(6),
          longitude: position.coords.longitude.toFixed(6),
        }));
        pushToast("Location captured", "Coordinates attached to this complaint.", "success");
      },
      () => pushToast("Could not get location", "Enter the address manually instead.", "error"),
      { timeout: 8000 },
    );
  };

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setErrors({});
    setSubmitting(true);
    try {
      const payload = new FormData();
      payload.append("title", form.title.trim());
      payload.append("description", form.description.trim());
      payload.append("category", form.category);
      payload.append("location_text", form.location_text.trim());
      payload.append("address", form.address.trim());
      if (form.ward.trim()) payload.append("ward", form.ward.trim());
      if (form.landmark.trim()) payload.append("landmark", form.landmark.trim());
      if (form.latitude) payload.append("latitude", form.latitude);
      if (form.longitude) payload.append("longitude", form.longitude);
      if (form.incident_at) payload.append("incident_at", new Date(form.incident_at).toISOString());
      files.forEach((file) => payload.append("images", file));

      const { data } = await api.upload<ComplaintDetail>("/api/complaints/", payload, {
        "X-Idempotency-Key": idempotencyKey.current,
      });
      pushToast(
        `Complaint ${data.complaint_id} registered`,
        `AI routed it to ${data.department_name ?? data.recommended_department_name ?? "the correct department"}.`,
        "success",
      );
      navigate(`/citizen/complaints/${data.id}`, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.details && typeof err.details === "object") {
        const flat: Record<string, string> = {};
        Object.entries(err.details as Record<string, unknown>).forEach(([key, value]) => {
          flat[key] = Array.isArray(value) ? String(value[0]) : String(value);
        });
        setErrors(flat);
        if (!Object.keys(flat).length) setError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : "Could not submit the complaint.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="New complaint"
        title="Report a civic issue"
        description="Describe the problem in your own words. Our AI will classify it, summarise it, predict urgency and route it to the right department."
      />

      <form onSubmit={onSubmit} className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-5">
          <section className="card-pad space-y-4">
            <h2 className="h3">1. What is the problem?</h2>
            <Input
              label="Complaint title"
              required
              value={form.title}
              onChange={update("title")}
              error={errors.title}
              placeholder="Deep pothole near the school gate"
              maxLength={200}
            />
            <Textarea
              label="Detailed description"
              required
              value={form.description}
              onChange={update("description")}
              error={errors.description}
              hint="Include what is happening, who is affected and how long it has been like this."
              placeholder="There is a huge pothole in front of the primary school. Two children on a bicycle fell yesterday. Around 60 families use this road every morning."
              maxLength={5000}
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-500">
              <span>{form.description.trim().length} / 5000 characters</span>
              {form.description.trim().length > 0 && form.description.trim().length < 25 && (
                <span className="font-medium text-amber-700">Add a little more detail (minimum 25 characters)</span>
              )}
            </div>
            <Select label="Category (you can keep our AI suggestion)" value={form.category} onChange={update("category")} error={errors.category}>
              {CATEGORY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </section>

          <section className="card-pad space-y-4">
            <h2 className="h3">2. Where is it?</h2>
            <Input
              label="Location"
              required
              value={form.location_text}
              onChange={update("location_text")}
              error={errors.location_text}
              placeholder="School gate, Gandhi Street"
            />
            <Input label="Address" required value={form.address} onChange={update("address")} error={errors.address} placeholder="12 Gandhi Street" />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Ward number" value={form.ward} onChange={update("ward")} error={errors.ward} placeholder="Ward 12" />
              <Input label="Landmark" value={form.landmark} onChange={update("landmark")} error={errors.landmark} placeholder="Near the primary school" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Latitude (optional)" value={form.latitude} onChange={update("latitude")} placeholder="13.082700" />
              <Input label="Longitude (optional)" value={form.longitude} onChange={update("longitude")} placeholder="80.270700" />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="btn-ghost btn-sm" onClick={detectLocation}>
                <MapPin className="h-3.5 w-3.5" /> Use my current location
              </button>
              <span className="text-xs text-ink-500">
                {detectedLocation ?? "Coordinates improve duplicate detection between nearby reports."}
              </span>
            </div>
            <Input
              label="Date and time of the issue"
              type="datetime-local"
              value={form.incident_at}
              onChange={update("incident_at")}
              error={errors.incident_at}
            />
          </section>

          <section className="card-pad space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="h3">3. Photograph the issue</h2>
              <span className="text-xs text-ink-500">{files.length}/{MAX_IMAGES}</span>
            </div>
            <p className="text-sm text-ink-500">
              A clear photograph is required for most categories and is used for AI before/after verification later.
              JPG, PNG or WEBP up to {MAX_MB} MB each.
            </p>
            <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-ink-300 bg-ink-50/60 px-4 py-8 text-center transition hover:border-civic-400 hover:bg-civic-50/40">
              <Camera className="h-6 w-6 text-ink-400" />
              <span className="text-sm font-medium text-ink-700">Tap to add photographs</span>
              <span className="text-xs text-ink-500">Originals are preserved exactly as uploaded</span>
              <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" onChange={onFiles} />
            </label>
            {errors.images && <p className="error-text">{errors.images}</p>}
            {previews.length > 0 && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {previews.map((preview, index) => (
                  <div key={preview} className="group relative overflow-hidden rounded-lg border border-ink-200">
                    <img src={preview} alt={`Attachment ${index + 1}`} className="h-28 w-full object-cover" />
                    <button
                      type="button"
                      onClick={() => removeFile(index)}
                      className="absolute right-1.5 top-1.5 rounded-md bg-white/90 p-1 text-rose-600 shadow-sm hover:bg-white"
                      aria-label="Remove photograph"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          {error && (
            <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
              {error}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className="btn-primary" disabled={submitting}>
              {submitting ? <Spinner className="h-4 w-4 text-white" /> : <Upload className="h-4 w-4" />}
              {submitting ? "Submitting…" : "Submit complaint"}
            </button>
            <Link to="/citizen/complaints" className="btn-ghost">
              Cancel
            </Link>
            <p className="text-xs text-ink-500">A unique complaint ID is issued immediately.</p>
          </div>
        </div>

        <aside className="space-y-4">
          <section className="card-pad">
            <div className="flex items-center gap-2">
              <span className="rounded-lg bg-civic-50 p-2 text-civic-700">
                <BrainCircuit className="h-4 w-4" />
              </span>
              <div>
                <h2 className="text-sm font-semibold text-ink-900">Live AI preview</h2>
                <p className="text-[11px] text-ink-500">Real inference — the same models used on submission</p>
              </div>
              {aiLoading && <Spinner className="ml-auto h-4 w-4" />}
            </div>

            {!classification && !aiLoading && (
              <p className="mt-4 rounded-lg bg-ink-50 p-3 text-xs leading-relaxed text-ink-500">
                Start typing the title and description. Once there is enough text, the classifier, urgency model and
                summariser will run here.
              </p>
            )}

            {classification && (
              <div className="mt-4 space-y-4">
                <div>
                  <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Predicted category</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <span className="rounded-md bg-ink-900 px-2 py-1 font-mono text-[11px] font-semibold text-white">
                      {classification.category}
                    </span>
                    <ConfidencePill value={classification.confidence} />
                    {classification.unknown && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-700 ring-1 ring-inset ring-amber-200">
                        Low confidence
                      </span>
                    )}
                  </div>
                  <div className="mt-2 space-y-1">
                    {Object.entries(classification.probabilities)
                      .slice(0, 3)
                      .map(([label, value]) => (
                        <div key={label} className="flex items-center gap-2 text-[11px] text-ink-500">
                          <span className="w-40 truncate">{titleCase(label)}</span>
                          <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-200">
                            <span className="block h-full rounded-full bg-civic-600" style={{ width: `${Math.round(value * 100)}%` }} />
                          </span>
                          <span className="w-9 text-right font-medium text-ink-700">{Math.round(value * 100)}%</span>
                        </div>
                      ))}
                  </div>
                  <button type="button" onClick={useSuggestedCategory} className="mt-2 text-xs font-semibold text-civic-700 hover:underline">
                    <Wand2 className="mr-1 inline h-3 w-3" /> Use this category
                  </button>
                </div>

                {priority && (
                  <div className="border-t border-ink-100 pt-3">
                    <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Predicted urgency</p>
                    <div className="mt-1 flex items-center gap-2">
                      <PriorityBadge priority={priority.priority} />
                      <ConfidencePill value={priority.confidence} />
                    </div>
                    {priority.explanation?.top_drivers?.length ? (
                      <p className="mt-2 text-[11px] leading-relaxed text-ink-500">
                        Driven by{" "}
                        {priority.explanation.top_drivers
                          .slice(0, 3)
                          .map((driver) => driver.feature.replace("signal:", "").replaceAll("_", " "))
                          .join(", ")}
                        .
                      </p>
                    ) : null}
                  </div>
                )}

                {summary && (
                  <div className="border-t border-ink-100 pt-3">
                    <p className="text-[11px] font-bold uppercase tracking-wide text-ink-400">Department summary</p>
                    <p className="mt-1 rounded-lg bg-teal-50 p-2.5 text-xs leading-relaxed text-teal-900">{summary}</p>
                    <p className="mt-1 flex items-center gap-1 text-[10px] text-ink-400">
                      <Sparkles className="h-3 w-3" /> Extractive summary — only your own words are used.
                    </p>
                  </div>
                )}
              </div>
            )}
          </section>

          <section className="card-pad">
            <h2 className="text-sm font-semibold text-ink-900">What happens next?</h2>
            <ol className="mt-3 space-y-3">
              {[
                "Your complaint is registered with a unique CIV ID.",
                "AI classifies, summarises, prioritises and routes it.",
                "The department assigns an officer to investigate.",
                "You are notified at every status change.",
                "Resolution evidence is verified by AI and approved by an officer.",
              ].map((step, index) => (
                <li key={step} className="flex gap-2.5 text-xs leading-relaxed text-ink-600">
                  <span className="mt-0.5 flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-civic-100 text-[10px] font-bold text-civic-800">
                    {index + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
            <p className="mt-3 flex items-start gap-1.5 rounded-lg bg-ink-50 p-2.5 text-[11px] text-ink-500">
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-teal-600" />
              Repeated taps cannot create duplicate complaints — each form submission carries a single idempotency key.
            </p>
          </section>
        </aside>
      </form>
    </div>
  );
}
