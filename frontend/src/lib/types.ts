/** Shared API types (mirrors the DRF serializers). */

export type Role = "CITIZEN" | "OFFICER" | "DEPARTMENT_ADMIN" | "SUPER_ADMIN";

export interface User {
  id: number;
  email: string;
  full_name: string;
  mobile: string;
  role: Role;
  role_label: string;
  address: string;
  city: string;
  ward: string;
  department: number | null;
  department_name: string | null;
  department_code: string | null;
  /** Every department this government account can work on (primary included). */
  departments: number[];
  department_names: string[];
  officer_id: string;
  designation: string;
  contact_phone: string;
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
}

export interface Department {
  id: number;
  code: string;
  name: string;
  description: string;
  contact_email: string;
  contact_phone: string;
  head_name: string;
  is_active: boolean;
  officer_count: number;
  open_complaints: number;
  categories: string[];
}

export type Priority = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface ComplaintImage {
  id: number;
  kind: "CITIZEN" | "RESOLUTION" | "DOCUMENT";
  kind_label: string;
  url: string | null;
  content_url: string | null;
  caption: string;
  uploaded_by_name: string | null;
  sha256: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
  created_at: string;
}

export interface ComplaintListItem {
  id: number;
  complaint_id: string;
  title: string;
  category: string;
  category_label: string;
  priority: Priority;
  priority_label: string;
  status: string;
  status_label: string;
  department: number | null;
  department_name: string | null;
  assigned_officer: number | null;
  officer_name: string | null;
  citizen_name: string;
  ward: string;
  location_text: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  thumbnail: string | null;
  thumbnail_content_url: string | null;
  is_overdue: boolean;
  resolution_hours: number | null;
  reopened_count: number;
}

export interface StatusHistory {
  id: number;
  from_status: string;
  to_status: string;
  status_label: string;
  actor_name: string | null;
  actor_role: string;
  note: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface VerificationRun {
  id: number;
  status: string;
  status_label: string;
  confidence: number;
  resolution_probability: number;
  issue_before: string;
  issue_after: string;
  visual_comparison: string;
  explanation: string;
  metrics: Record<string, number | string | string[]>;
  quality_flags: string[];
  requires_human_review: boolean;
  model_version: string;
  decision: string;
  decision_label: string;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  review_note: string;
  before_image_url: string | null;
  after_image_url: string | null;
  before_image_content_url: string | null;
  after_image_content_url: string | null;
  created_at: string;
}

export interface ResolutionSubmission {
  id: number;
  description: string;
  officer_name: string | null;
  officer_id_code: string | null;
  images: ComplaintImage[];
  submitted_at: string;
}

export interface DuplicateSuggestion {
  id: number;
  candidate_pk: number;
  candidate_code: string;
  candidate_title: string;
  candidate_status: string;
  similarity: number;
  combined_score: number;
  category_match: boolean;
  distance_m: number | null;
  status: string;
  reviewed_at: string | null;
  note: string;
}

export interface ComplaintDetail extends Omit<ComplaintListItem, "assigned_officer"> {
  description: string;
  category_source: string;
  citizen: {
    id?: number;
    display_name: string;
    email?: string;
    mobile?: string;
    address?: string;
    city?: string;
    ward?: string;
  };
  location_text: string;
  address: string;
  landmark: string;
  latitude: number | null;
  longitude: number | null;
  incident_at: string;
  ai_summary: string;
  ai_category: string;
  ai_category_confidence: number | null;
  ai_priority: Priority | "";
  ai_priority_confidence: number | null;
  ai_priority_explanation: {
    explanation?: {
      top_drivers?: { feature: string; weight: number }[];
      signals?: Record<string, unknown>;
      method?: string;
    };
    probabilities?: Record<string, number>;
    signals?: Record<string, unknown>;
    model_version?: string;
  };
  ai_processed_at: string | null;
  ai_model_versions: Record<string, string>;
  ai_error: string;
  recommended_department: number | null;
  recommended_department_name: string | null;
  routing_confidence: number | null;
  routing_source: string;
  resolution_description: string;
  resolution_submitted_at: string | null;
  approved_by: string | null;
  resolution_approved_at: string | null;

  assigned_officer: {
    id: number;
    display_name: string;
    officer_id: string;
    designation: string;
    department: string | null;
    email: string;
    contact_phone: string;
  } | null;
  images: ComplaintImage[];
  history: StatusHistory[];
  remarks: { id: number; body: string; is_internal: boolean; officer_name: string | null; created_at: string }[];
  feedbacks: { id: number; satisfied: boolean; message: string; reopened: boolean; citizen_name: string; created_at: string }[];
  verification_runs: VerificationRun[];
  resolution_submissions: ResolutionSubmission[];
  duplicate_suggestions: DuplicateSuggestion[];
  assignments: {
    id: number;
    department: string;
    department_code: string;
    officer: string | null;
    assigned_by: string;
    source: string;
    reason: string;
    is_active: boolean;
    created_at: string;
  }[];
  evidence_required: boolean;
  sla_due_at: string;
}

export interface TrackingStage {
  key: string;
  label: string;
  state: "completed" | "current" | "pending";
  reached_at: string | null;
  note: string;
}

export interface Tracking {
  complaint_id: string;
  status: string;
  status_label: string;
  stages: TrackingStage[];
  history: StatusHistory[];
}

export interface NotificationItem {
  id: number;
  notification_type: string;
  type_label: string;
  title: string;
  message: string;
  complaint: number | null;
  complaint_code: string | null;
  action_url: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface Paginated<T> {
  items: T[];
  pagination: {
    count: number;
    page: number;
    page_size: number;
    total_pages: number;
    next: string | null;
    previous: string | null;
  };
}

export interface CitizenDashboardData {
  total: number;
  pending: number;
  in_progress: number;
  resolved: number;
  reopened: number;
  unread_notifications: number;
  recent_complaints: ComplaintListItem[];
  recent_activity: {
    complaint_pk: number;
    complaint_id: string;
    title: string;
    status: string;
    status_label: string;
    note: string;
    at: string;
  }[];
}

export interface AnalyticsOverview {
  total: number;
  open: number;
  pending: number;
  in_progress: number;
  completed: number;
  rejected: number;
  high_priority: number;
  critical: number;
  reopened: number;
  average_resolution_hours: number | null;
  resolution_rate: number;
  high_priority_rate: number;
}

export interface DepartmentStat {
  department: string;
  code: string;
  department_id: number | null;
  total: number;
  completed: number;
  open: number;
  high_priority: number;
  reopened: number;
  completion_rate: number;
  average_resolution_hours: number | null;
  sla_breaches?: number;
}

export interface TrendPoint {
  date?: string;
  month?: string;
  created: number;
  completed: number;
  high_priority?: number;
  reopened?: number;
}
