/**
 * Auth & Admin API client (tambahan). Tidak mengubah `api.ts` lama.
 *
 * `installAuthFetchInterceptor()` menyisipkan header Authorization ke setiap request
 * menuju backend (API_BASE) sehingga aktivitas user di halaman lama tercatat otomatis
 * oleh middleware backend — tanpa menyentuh kode pemanggil lama.
 */
export const API_BASE: string = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000';

const TOKEN_KEY = 'simulacra.auth.token';
const USER_KEY = 'simulacra.auth.user';

export type UserRole = 'user' | 'admin';

export interface AuthUser {
  id: number;
  email: string;
  name: string | null;
  avatar_url: string | null;
  role: UserRole;
}

export interface AuthConfig {
  google_client_id: string;
  allowed_domain: string;
  allow_subdomains: boolean;
}

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

// ------------------------------------------------------------------ storage
export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

function saveSession(token: string, user: AuthUser) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

// ------------------------------------------------------- fetch interceptor
let interceptorInstalled = false;

export function installAuthFetchInterceptor() {
  if (interceptorInstalled || typeof window === 'undefined') return;
  interceptorInstalled = true;
  const originalFetch = window.fetch.bind(window);

  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const token = getToken();
    if (!token || !url.startsWith(API_BASE)) return originalFetch(input, init);

    const headers = new Headers(init?.headers || (input instanceof Request ? input.headers : undefined));
    if (!headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);
    return originalFetch(input, { ...init, headers });
  };
}

// ------------------------------------------------------------------ helpers
async function parseError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => ({ detail: res.statusText }));
  const d = body?.detail;
  if (d && typeof d === 'object') return new ApiError(res.status, d.message || JSON.stringify(d), d.code);
  return new ApiError(res.status, typeof d === 'string' ? d : `HTTP ${res.status}`);
}

async function authedGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Bearer ${getToken() ?? ''}` },
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

// --------------------------------------------------------------------- auth
export async function getAuthConfig(): Promise<AuthConfig> {
  const res = await fetch(`${API_BASE}/api/auth/config`);
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function loginWithGoogle(payload: { credential?: string; access_token?: string }): Promise<{
  access_token: string;
  user: AuthUser;
  redirect_to: string;
}> {
  const res = await fetch(`${API_BASE}/api/auth/google`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw await parseError(res);
  const data = await res.json();
  saveSession(data.access_token, data.user);
  return data;
}

export async function fetchMe(): Promise<AuthUser> {
  const user = await authedGet<AuthUser>('/api/auth/me');
  localStorage.setItem(USER_KEY, JSON.stringify(user));
  return user;
}

export async function logout(): Promise<void> {
  const token = getToken();
  if (token) {
    await fetch(`${API_BASE}/api/auth/logout`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    }).catch(() => {});
  }
  clearSession();
}

// -------------------------------------------------------------- admin (GET)
export interface ActivityLog {
  id: number;
  activity_type: string;
  activity_label: string;
  detail: string | null;
  session_id: string | null;
  created_at: string;
}

export interface AssessmentSummary {
  id: number;
  session_id: string | null;
  scenario: string | null;
  overall_score: number | null;
  status: 'in_progress' | 'completed' | string;
  created_at: string;
  updated_at: string;
}

export type AssessmentStatus = 'completed' | 'in_progress' | 'none';

export interface AdminUserRow {
  id: number;
  name: string | null;
  email: string;
  avatar_url: string | null;
  role: UserRole;
  created_at: string;
  last_login_at: string | null;
  cv: { status: 'uploaded' | 'missing'; count: number; last_uploaded_at: string | null };
  assessment: {
    status: AssessmentStatus;
    count: number;
    latest: AssessmentSummary | null;
    latest_completed: AssessmentSummary | null;
  };
  last_activity: ActivityLog | null;
}

export interface AdminUsersResponse {
  stats: {
    total_users: number;
    users_with_cv: number;
    users_with_assessment: number;
    average_score: number | null;
  };
  count: number;
  users: AdminUserRow[];
}

export interface CvInfo {
  id: number;
  session_id: string | null;
  filename: string;
  file_size: number;
  content_type: string;
  uploaded_at: string;
  preview_url: string;
  download_url: string;
  file_available: boolean;
}

export interface AdminUserDetail {
  user: AuthUser & { created_at: string; last_login_at: string | null };
  cv: CvInfo | null;
  cv_preview_url: string | null;
  cv_history: CvInfo[];
  latest_assessment:
    | (AssessmentSummary & {
        report: any;
        session: {
          persona: string;
          language: string;
          status: string;
          created_at: string;
          turn_count: number;
        } | null;
      })
    | null;
  assessments: AssessmentSummary[];
  activity_logs: ActivityLog[];
}

export function adminListUsers(): Promise<AdminUsersResponse> {
  return authedGet('/api/admin/users');
}

export function adminGetUser(id: number): Promise<AdminUserDetail> {
  return authedGet(`/api/admin/users/${id}`);
}

/** Ambil file CV (butuh header Authorization) sebagai Blob untuk pratinjau/unduh. */
export async function adminFetchCvBlob(path: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Bearer ${getToken() ?? ''}` },
  });
  if (!res.ok) throw await parseError(res);
  return res.blob();
}
