/**
 * API client for the AI Secretary dashboard backend.
 *
 * All requests use HTTP Basic auth with credentials stored in sessionStorage.
 */

const BASE = "/api";

function authHeaders(): HeadersInit {
  const user = sessionStorage.getItem("auth_user") || "admin";
  const pass = sessionStorage.getItem("auth_pass") || "admin";
  return {
    Authorization: "Basic " + btoa(user + ":" + pass),
    "Content-Type": "application/json",
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    headers: { ...authHeaders(), ...init?.headers },
  });
  if (res.status === 401) {
    sessionStorage.removeItem("auth_user");
    sessionStorage.removeItem("auth_pass");
    window.location.reload();
    throw new Error("Unauthorized");
  }
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

// --- Emails ---

export interface EmailSummary {
  id: number;
  message_id: string;
  from_email: string;
  from_name: string;
  company: string;
  subject: string;
  received_at: string | null;
  processed_at: string | null;
  template_code: string | null;
  template_name: string | null;
  escalation_level: number | null;
  confidence: number | null;
  status: string;
  response_sent: boolean;
  manager_notified: boolean;
  bitrix_lead_id: number | null;
}

export interface EmailDetail extends EmailSummary {
  extracted_data: Record<string, unknown> | null;
  raw_body: string;
  filter_reason: string | null;
  error_message: string;
  processing_logs: {
    step: string;
    status: string;
    detail: string;
    error: string;
    duration_ms: number | null;
    created_at: string | null;
  }[];
}

export interface EmailListResponse {
  items: EmailSummary[];
  total: number;
  page: number;
  page_size: number;
}

export function fetchEmails(params: Record<string, string | number>): Promise<EmailListResponse> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  return request(`/emails?${qs}`);
}

export function fetchEmail(id: number): Promise<EmailDetail> {
  return request(`/emails/${id}`);
}

// --- Templates ---

export interface Template {
  id: number;
  code: string;
  name: string;
  description: string;
  escalation_level: number;
  subject_template: string;
  body_template: string;
  variables: string[];
  is_active: boolean;
  updated_at: string | null;
}

export function fetchTemplates(): Promise<Template[]> {
  return request("/templates");
}

export function updateTemplate(id: number, data: Partial<Template>): Promise<Template> {
  return request(`/templates/${id}`, { method: "PUT", body: JSON.stringify(data) });
}

export function createTemplate(data: Omit<Template, "id" | "updated_at">): Promise<Template> {
  return request("/templates", { method: "POST", body: JSON.stringify(data) });
}

// --- Stats ---

export interface OverviewStats {
  total_processed: number;
  total_skipped: number;
  total_errors: number;
  auto_response_rate: number;
  avg_confidence: number | null;
  escalation_breakdown: Record<string, number>;
  top_templates: { code: string; name: string; count: number }[];
  avg_processing_time_ms: number | null;
}

export interface DailyPoint {
  date: string;
  total: number;
  processed: number;
  skipped: number;
  errors: number;
}

export function fetchStats(days?: number): Promise<OverviewStats> {
  return request(`/stats?days=${days || 30}`);
}

export function fetchDailyStats(days?: number): Promise<DailyPoint[]> {
  return request(`/stats/daily?days=${days || 30}`);
}

// --- Settings ---

export interface AppSettings {
  manager_email: string;
  notify_manager_email: boolean;
  poll_interval_seconds: number;
  pilot_mode: boolean;
  confidence_threshold: number;
}

export function fetchSettings(): Promise<AppSettings> {
  return request("/settings");
}

export function updateSettings(data: Partial<AppSettings>): Promise<AppSettings> {
  return request("/settings", { method: "PUT", body: JSON.stringify(data) });
}
