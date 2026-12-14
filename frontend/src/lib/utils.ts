import type { Priority } from "./types";

export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function timeAgo(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value).getTime();
  const seconds = Math.floor((Date.now() - date) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(value);
}

export function initials(name: string): string {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function titleCase(value: string): string {
  return value
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function percent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function hoursLabel(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (value < 24) return `${value.toFixed(1)} h`;
  return `${(value / 24).toFixed(1)} days`;
}

export const PRIORITY_STYLES: Record<Priority, string> = {
  LOW: "bg-ink-100 text-ink-600 ring-ink-200",
  MEDIUM: "bg-sky-50 text-sky-700 ring-sky-200",
  HIGH: "bg-amber-50 text-amber-700 ring-amber-200",
  CRITICAL: "bg-rose-50 text-rose-700 ring-rose-200",
};

export const STATUS_STYLES: Record<string, string> = {
  SUBMITTED: "bg-ink-100 text-ink-700 ring-ink-200",
  AI_PROCESSED: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  DEPARTMENT_ASSIGNED: "bg-sky-50 text-sky-700 ring-sky-200",
  OFFICER_ASSIGNED: "bg-cyan-50 text-cyan-700 ring-cyan-200",
  ACCEPTED: "bg-teal-50 text-teal-700 ring-teal-200",
  INVESTIGATION: "bg-violet-50 text-violet-700 ring-violet-200",
  RESOLUTION_SUBMITTED: "bg-amber-50 text-amber-700 ring-amber-200",
  AI_VERIFIED: "bg-blue-50 text-blue-700 ring-blue-200",
  ADDITIONAL_WORK_REQUESTED: "bg-orange-50 text-orange-700 ring-orange-200",
  COMPLETED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  REOPENED: "bg-rose-50 text-rose-700 ring-rose-200",
  REJECTED: "bg-rose-50 text-rose-700 ring-rose-200",
};

export const VERIFICATION_STYLES: Record<string, string> = {
  VERIFIED_RESOLVED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  LIKELY_RESOLVED: "bg-teal-50 text-teal-700 ring-teal-200",
  NOT_RESOLVED: "bg-rose-50 text-rose-700 ring-rose-200",
  INCONCLUSIVE: "bg-amber-50 text-amber-700 ring-amber-200",
  REQUIRES_REVIEW: "bg-orange-50 text-orange-700 ring-orange-200",
};

export const CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: "ROAD_AND_POTHOLE", label: "Road and pothole problems" },
  { value: "GARBAGE_MANAGEMENT", label: "Garbage management" },
  { value: "WATER_SUPPLY", label: "Water supply" },
  { value: "DRAINAGE_AND_SEWAGE", label: "Drainage and sewage" },
  { value: "STREETLIGHT", label: "Streetlight problems" },
  { value: "PUBLIC_SANITATION", label: "Public sanitation" },
  { value: "ELECTRICITY_INFRASTRUCTURE", label: "Electricity-related civic infrastructure" },
  { value: "PUBLIC_PROPERTY_DAMAGE", label: "Public property damage" },
  { value: "ILLEGAL_DUMPING", label: "Illegal dumping" },
  { value: "OTHER_CIVIC", label: "Other civic problems" },
];

export const PRIORITY_OPTIONS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"] as const;

export const STATUS_OPTIONS = [
  "SUBMITTED",
  "AI_PROCESSED",
  "DEPARTMENT_ASSIGNED",
  "OFFICER_ASSIGNED",
  "ACCEPTED",
  "INVESTIGATION",
  "RESOLUTION_SUBMITTED",
  "AI_VERIFIED",
  "ADDITIONAL_WORK_REQUESTED",
  "COMPLETED",
  "REOPENED",
  "REJECTED",
] as const;
