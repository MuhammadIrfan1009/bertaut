import type { components } from "./schema";

export type ApiErrorEnvelope = {
  code: string;
  message: string;
  details?: unknown;
  request_id?: string | null;
};

export class ApiClientError extends Error {
  code: string;
  status: number;
  details?: unknown;
  requestId?: string | null;

  constructor(status: number, payload: ApiErrorEnvelope) {
    super(payload.message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = payload.code;
    this.details = payload.details;
    this.requestId = payload.request_id;
  }
}

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

export const API_ORIGIN = API_BASE_URL.replace(/\/api\/v1\/?$/, "");

const GUEST_TOKEN_KEY = "bertaut_guest_token";
const GUEST_EXPIRES_KEY = "bertaut_guest_expires_at";
const USER_TOKEN_KEY = "bertaut_user_token";

export function getStoredGuestToken(): string | null {
  if (typeof window === "undefined") return null;
  const token = window.localStorage.getItem(GUEST_TOKEN_KEY);
  const expiresAt = window.localStorage.getItem(GUEST_EXPIRES_KEY);
  if (!token) return null;
  if (expiresAt && new Date(expiresAt).getTime() <= Date.now()) {
    clearStoredGuestToken();
    return null;
  }
  return token;
}

export function setStoredGuestToken(token: string, expiresAt: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(GUEST_TOKEN_KEY, token);
  window.localStorage.setItem(GUEST_EXPIRES_KEY, expiresAt);
}

export function clearStoredGuestToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(GUEST_TOKEN_KEY);
  window.localStorage.removeItem(GUEST_EXPIRES_KEY);
}

export function getStoredUserToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(USER_TOKEN_KEY);
}

export function setStoredUserToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(USER_TOKEN_KEY, token);
}

export function clearStoredUserToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(USER_TOKEN_KEY);
}

// Schema aliases (generated from OpenAPI)
export type GuestSessionResponse = components["schemas"]["GuestSessionResponse"];
export type ResumeMetadataResponse = components["schemas"]["ResumeMetadataResponse"];
export type ResumeVersionResponse = components["schemas"]["ResumeVersionResponse"];
export type StructuredResumeContent = components["schemas"]["StructuredResumeContent"];
export type TaskAcceptedResponse = components["schemas"]["TaskAcceptedResponse"];
export type TaskStatusResponse = components["schemas"]["TaskStatusResponse"];
export type AnalysisCreateRequest = components["schemas"]["AnalysisCreateRequest"];
export type AnalysisAcceptedResponse = components["schemas"]["AnalysisAcceptedResponse"];
export type AnalysisResultResponse = components["schemas"]["AnalysisResultResponse"];
export type ReportAcceptedResponse = components["schemas"]["ReportAcceptedResponse"];
export type ReportDownloadResponse = components["schemas"]["ReportDownloadResponse"];

// B5 Jobs
export type JobSummaryOut = components["schemas"]["JobSummaryOut"];
export type JobDetailOut = components["schemas"]["JobDetailOut"];
export type JobListResponse = components["schemas"]["JobListResponse"];
export type JobMatchRequest = components["schemas"]["JobMatchRequest"];

// B6 Accounts, Workspace, Saved Jobs, Applications
export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type AuthResponse = components["schemas"]["AuthResponse"];
export type MeResponse = components["schemas"]["MeResponse"];
export type CareerProfileUpdateRequest = components["schemas"]["CareerProfileUpdateRequest"];
export type GuestTransferRequest = components["schemas"]["GuestTransferRequest"];
export type GuestTransferResponse = components["schemas"]["GuestTransferResponse"];
export type WorkspaceOverviewResponse = components["schemas"]["WorkspaceOverviewResponse"];
export type AccountDeleteResponse = components["schemas"]["AccountDeleteResponse"];
export type SavedJobOut = components["schemas"]["SavedJobOut"];
export type SavedJobListResponse = components["schemas"]["SavedJobListResponse"];
export type ApplicationStatus = components["schemas"]["ApplicationOut"]["status"];
export type ApplicationCreateRequest = components["schemas"]["ApplicationCreateRequest"];
export type ApplicationUpdateRequest = components["schemas"]["ApplicationUpdateRequest"];
export type ApplicationOut = components["schemas"]["ApplicationOut"];
export type ApplicationListResponse = components["schemas"]["ApplicationListResponse"];

// B7 CV Studio
export type CVTemplateOut = components["schemas"]["CVTemplateOut"];
export type CVTemplateListResponse = components["schemas"]["CVTemplateListResponse"];
export type CVStructuredContent = components["schemas"]["CVStructuredContent"];
export type CVDocumentCreateRequest = components["schemas"]["CVDocumentCreateRequest"];
export type CVDocumentUpdateRequest = components["schemas"]["CVDocumentUpdateRequest"];
export type CVDocumentOut = components["schemas"]["CVDocumentOut"];
export type CVDocumentListResponse = components["schemas"]["CVDocumentListResponse"];
export type CVTailorRequest = components["schemas"]["CVTailorRequest"];
export type CVOptimizeRequest = components["schemas"]["CVOptimizeRequest"];
export type CVOptimizeDiffItem = components["schemas"]["CVOptimizeDiffItem"];
export type CVOptimizeResponse = components["schemas"]["CVOptimizeResponse"];
export type CVExportAcceptedResponse = components["schemas"]["CVExportAcceptedResponse"];
export type CVExportDownloadResponse = components["schemas"]["CVExportDownloadResponse"];

async function requestJson<T>(
  path: string,
  options: RequestInit & { authToken?: string | null } = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (options.authToken) {
    headers.set("Authorization", `Bearer ${options.authToken}`);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let payload: ApiErrorEnvelope = {
      code: `HTTP_${res.status}`,
      message: "Permintaan gagal diproses.",
    };
    try {
      payload = (await res.json()) as ApiErrorEnvelope;
    } catch {
      // keep fallback payload
    }
    if (res.status === 401) {
      if (payload.code === "GUEST_SESSION_EXPIRED") clearStoredGuestToken();
      if (payload.code === "INVALID_ACCESS_TOKEN") clearStoredUserToken();
    }
    throw new ApiClientError(res.status, payload);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export async function ensureGuestSession(): Promise<string> {
  const existing = getStoredGuestToken();
  if (existing) return existing;

  const created = await requestJson<GuestSessionResponse>("/guest-sessions", {
    method: "POST",
    body: JSON.stringify({ consent_accepted: true, privacy_notice_version: "v1" }),
  });
  setStoredGuestToken(created.session_token, created.expires_at);
  return created.session_token;
}

export async function ensureActorToken(): Promise<string> {
  const userToken = getStoredUserToken();
  if (userToken) return userToken;
  return ensureGuestSession();
}

function requireUserToken(): string {
  const userToken = getStoredUserToken();
  if (!userToken) {
    throw new ApiClientError(401, {
      code: "USER_AUTH_REQUIRED",
      message: "Silakan masuk ke akun Anda terlebih dahulu.",
    });
  }
  return userToken;
}

// --- P0: Resumes, Analyses, Reports, Tasks ---

export async function uploadResumePdf(
  file: File,
  title?: string
): Promise<ResumeMetadataResponse> {
  const token = await ensureActorToken();
  const form = new FormData();
  form.append("file", file);
  if (title?.trim()) form.append("title", title.trim());

  return requestJson<ResumeMetadataResponse>("/resumes/upload", {
    method: "POST",
    body: form,
    authToken: token,
  });
}

export async function createManualResume(
  title: string,
  structuredContent: StructuredResumeContent
): Promise<ResumeMetadataResponse> {
  const token = await ensureActorToken();
  return requestJson<ResumeMetadataResponse>("/resumes/manual", {
    method: "POST",
    body: JSON.stringify({ title, structured_content: structuredContent }),
    authToken: token,
  });
}

export async function getResume(resumeId: string): Promise<ResumeMetadataResponse> {
  const token = await ensureActorToken();
  return requestJson<ResumeMetadataResponse>(`/resumes/${resumeId}`, {
    method: "GET",
    authToken: token,
  });
}

export async function startResumeParse(resumeId: string): Promise<TaskAcceptedResponse> {
  const token = await ensureActorToken();
  return requestJson<TaskAcceptedResponse>(`/resumes/${resumeId}/parse`, {
    method: "POST",
    authToken: token,
  });
}

export async function getTaskStatus(taskId: string): Promise<TaskStatusResponse> {
  const token = await ensureActorToken();
  return requestJson<TaskStatusResponse>(`/tasks/${taskId}`, {
    method: "GET",
    authToken: token,
  });
}

export async function pollTaskUntilDone(
  taskId: string,
  options: { intervalMs?: number; maxAttempts?: number; onTick?: (t: TaskStatusResponse) => void } = {}
): Promise<TaskStatusResponse> {
  const intervalMs = options.intervalMs ?? 800;
  const maxAttempts = options.maxAttempts ?? 40;
  for (let i = 0; i < maxAttempts; i++) {
    const status = await getTaskStatus(taskId);
    options.onTick?.(status);
    if (status.status === "completed" || status.status === "failed") {
      return status;
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
  throw new ApiClientError(408, {
    code: "TASK_TIMEOUT",
    message: "Proses membutuhkan waktu lebih lama dari perkiraan.",
  });
}

export async function updateResumeVersion(
  versionId: string,
  payload: { title?: string | null; structured_content: StructuredResumeContent }
): Promise<ResumeVersionResponse> {
  const token = await ensureActorToken();
  return requestJson<ResumeVersionResponse>(`/resume-versions/${versionId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function createAnalysis(
  payload: AnalysisCreateRequest,
  idempotencyKey?: string
): Promise<AnalysisAcceptedResponse> {
  const token = await ensureActorToken();
  return requestJson<AnalysisAcceptedResponse>("/analyses", {
    method: "POST",
    body: JSON.stringify(payload),
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
    authToken: token,
  });
}

export async function getAnalysis(analysisId: string): Promise<AnalysisResultResponse> {
  const token = await ensureActorToken();
  return requestJson<AnalysisResultResponse>(`/analyses/${analysisId}`, {
    method: "GET",
    authToken: token,
  });
}

export async function generateReport(analysisId: string): Promise<ReportAcceptedResponse> {
  const token = await ensureActorToken();
  return requestJson<ReportAcceptedResponse>(`/analyses/${analysisId}/report`, {
    method: "POST",
    authToken: token,
  });
}

export async function getReportDownloadLink(reportId: string): Promise<ReportDownloadResponse> {
  const token = await ensureActorToken();
  return requestJson<ReportDownloadResponse>(`/reports/${reportId}/download`, {
    method: "GET",
    authToken: token,
  });
}

// --- B5: Jobs ---

export async function listJobs(params: {
  q?: string;
  location?: string;
  work_mode?: string;
  employment_type?: string;
  include_stale?: boolean;
  page?: number;
  limit?: number;
} = {}): Promise<JobListResponse> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.location?.trim()) qs.set("location", params.location.trim());
  if (params.work_mode?.trim()) qs.set("work_mode", params.work_mode.trim());
  if (params.employment_type?.trim()) qs.set("employment_type", params.employment_type.trim());
  if (params.include_stale) qs.set("include_stale", "true");
  if (params.page) qs.set("page", String(params.page));
  if (params.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return requestJson<JobListResponse>(`/jobs${query ? `?${query}` : ""}`, { method: "GET" });
}

export async function getJobDetail(jobId: string): Promise<JobDetailOut> {
  return requestJson<JobDetailOut>(`/jobs/${jobId}`, { method: "GET" });
}

export async function matchJobWithResume(
  jobId: string,
  payload: Partial<JobMatchRequest> = {}
): Promise<AnalysisAcceptedResponse> {
  const token = await ensureActorToken();
  return requestJson<AnalysisAcceptedResponse>(`/jobs/${jobId}/match`, {
    method: "POST",
    body: JSON.stringify({ locale: "id-ID", ...payload }),
    authToken: token,
  });
}

// --- B6: Accounts, Workspace, Saved Jobs, Applications ---

export async function registerAccount(payload: RegisterRequest): Promise<AuthResponse> {
  const res = await requestJson<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setStoredUserToken(res.access_token);
  return res;
}

export async function loginAccount(payload: LoginRequest): Promise<AuthResponse> {
  const res = await requestJson<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setStoredUserToken(res.access_token);
  return res;
}

export function logoutAccount(): void {
  clearStoredUserToken();
}

export async function getMe(): Promise<MeResponse> {
  const token = requireUserToken();
  return requestJson<MeResponse>("/auth/me", { method: "GET", authToken: token });
}

export async function updateCareerProfile(
  payload: CareerProfileUpdateRequest
): Promise<MeResponse> {
  const token = requireUserToken();
  return requestJson<MeResponse>("/account/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function transferGuestData(
  payload: GuestTransferRequest
): Promise<GuestTransferResponse> {
  const token = requireUserToken();
  return requestJson<GuestTransferResponse>("/account/transfer-guest-data", {
    method: "POST",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function getWorkspaceOverview(): Promise<WorkspaceOverviewResponse> {
  const token = requireUserToken();
  return requestJson<WorkspaceOverviewResponse>("/workspace", {
    method: "GET",
    authToken: token,
  });
}

export async function deleteAccountData(): Promise<AccountDeleteResponse> {
  const token = requireUserToken();
  const res = await requestJson<AccountDeleteResponse>("/account/data", {
    method: "DELETE",
    authToken: token,
  });
  clearStoredUserToken();
  return res;
}

export async function saveJob(jobId: string): Promise<SavedJobOut> {
  const token = requireUserToken();
  return requestJson<SavedJobOut>(`/jobs/${jobId}/save`, { method: "POST", authToken: token });
}

export async function unsaveJob(jobId: string): Promise<void> {
  const token = requireUserToken();
  return requestJson<void>(`/jobs/${jobId}/save`, { method: "DELETE", authToken: token });
}

export async function listSavedJobs(): Promise<SavedJobListResponse> {
  const token = requireUserToken();
  return requestJson<SavedJobListResponse>("/saved-jobs", { method: "GET", authToken: token });
}

export async function listApplications(statusFilter?: string): Promise<ApplicationListResponse> {
  const token = requireUserToken();
  const q = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
  return requestJson<ApplicationListResponse>(`/applications${q}`, {
    method: "GET",
    authToken: token,
  });
}

export async function createApplication(
  payload: ApplicationCreateRequest
): Promise<ApplicationOut> {
  const token = requireUserToken();
  return requestJson<ApplicationOut>("/applications", {
    method: "POST",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function updateApplication(
  applicationId: string,
  payload: ApplicationUpdateRequest
): Promise<ApplicationOut> {
  const token = requireUserToken();
  return requestJson<ApplicationOut>(`/applications/${applicationId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function deleteApplication(applicationId: string): Promise<void> {
  const token = requireUserToken();
  return requestJson<void>(`/applications/${applicationId}`, {
    method: "DELETE",
    authToken: token,
  });
}

// --- B7: CV Studio ---

export async function listCvTemplates(): Promise<CVTemplateListResponse> {
  return requestJson<CVTemplateListResponse>("/cv-templates", { method: "GET" });
}

export async function listCvDocuments(): Promise<CVDocumentListResponse> {
  const token = await ensureActorToken();
  return requestJson<CVDocumentListResponse>("/cv-documents", {
    method: "GET",
    authToken: token,
  });
}

export async function createCvDocument(
  payload: CVDocumentCreateRequest
): Promise<CVDocumentOut> {
  const token = await ensureActorToken();
  return requestJson<CVDocumentOut>("/cv-documents", {
    method: "POST",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function getCvDocument(docId: string): Promise<CVDocumentOut> {
  const token = await ensureActorToken();
  return requestJson<CVDocumentOut>(`/cv-documents/${docId}`, {
    method: "GET",
    authToken: token,
  });
}

export async function updateCvDocument(
  docId: string,
  payload: CVDocumentUpdateRequest
): Promise<CVDocumentOut> {
  const token = await ensureActorToken();
  return requestJson<CVDocumentOut>(`/cv-documents/${docId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function tailorCvDocument(
  docId: string,
  payload: CVTailorRequest
): Promise<CVDocumentOut> {
  const token = await ensureActorToken();
  return requestJson<CVDocumentOut>(`/cv-documents/${docId}/tailor`, {
    method: "POST",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function optimizeCvDocument(
  docId: string,
  payload: CVOptimizeRequest
): Promise<CVOptimizeResponse> {
  const token = await ensureActorToken();
  return requestJson<CVOptimizeResponse>(`/cv-documents/${docId}/optimize`, {
    method: "POST",
    body: JSON.stringify(payload),
    authToken: token,
  });
}

export async function exportCvDocument(docId: string): Promise<CVExportAcceptedResponse> {
  const token = await ensureActorToken();
  return requestJson<CVExportAcceptedResponse>(`/cv-documents/${docId}/export`, {
    method: "POST",
    authToken: token,
  });
}

export async function getCvExportDownloadLink(
  docId: string
): Promise<CVExportDownloadResponse> {
  const token = await ensureActorToken();
  return requestJson<CVExportDownloadResponse>(`/cv-documents/${docId}/export/download`, {
    method: "GET",
    authToken: token,
  });
}
