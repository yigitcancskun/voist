import {
  DecisionCase,
  DpoExportCreatePayload,
  ExportBatch,
  RTCIceCandidatePayload,
  RTCSessionDescriptionPayload,
  SftExportCreatePayload,
  ReviewCaseUpdatePayload,
  ReviewCaseCreatePayload,
  SessionDetail,
  SessionSummary,
} from "@/lib/types";

const API_FETCH_TIMEOUT_MS = 2500;

function getApiBase(): string {
  if (typeof window === "undefined") {
    return process.env.INTERNAL_API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  }
  if (process.env.NEXT_PUBLIC_API_BASE_URL) {
    return process.env.NEXT_PUBLIC_API_BASE_URL;
  }
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

function createTimeoutSignal(timeoutMs: number): AbortSignal | undefined {
  if (typeof AbortSignal !== "undefined" && "timeout" in AbortSignal) {
    return AbortSignal.timeout(timeoutMs);
  }
  return undefined;
}

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${getApiBase()}${path}`, {
    next: { revalidate: 0 },
    cache: "no-store",
    signal: createTimeoutSignal(API_FETCH_TIMEOUT_MS),
  });

  if (!response.ok) {
    throw new Error(`API request failed for ${path}`);
  }

  return response.json() as Promise<T>;
}

export async function getRecentSessions(): Promise<SessionSummary[]> {
  return fetchJson<SessionSummary[]>("/api/sessions?limit=25");
}

export async function getSessionDetail(sessionId: string): Promise<SessionDetail | null> {
  try {
    return await fetchJson<SessionDetail>(`/api/sessions/${sessionId}`);
  } catch {
    return null;
  }
}

export async function getReviewCases(params?: {
  limit?: number;
  approved?: string;
  decision?: string;
  sessionId?: string;
}): Promise<DecisionCase[]> {
  const search = new URLSearchParams();
  if (params?.limit) {
    search.set("limit", String(params.limit));
  }
  if (params?.approved) {
    search.set("approved", params.approved);
  }
  if (params?.decision) {
    search.set("decision", params.decision);
  }
  if (params?.sessionId) {
    search.set("session_id", params.sessionId);
  }
  const query = search.toString();
  return fetchJson<DecisionCase[]>(`/api/review-cases${query ? `?${query}` : ""}`);
}

export async function updateReviewCase(
  caseId: number,
  payload: ReviewCaseUpdatePayload
): Promise<DecisionCase> {
  const response = await fetch(`${getApiBase()}/api/review-cases/${caseId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || "Review case update failed");
  }
  return response.json() as Promise<DecisionCase>;
}

export async function createReviewCase(payload: ReviewCaseCreatePayload): Promise<DecisionCase> {
  const response = await fetch(`${getApiBase()}/api/review-cases`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || "Review case creation failed");
  }
  return response.json() as Promise<DecisionCase>;
}

export async function getExportBatches(limit = 20): Promise<ExportBatch[]> {
  return fetchJson<ExportBatch[]>(`/api/export-batches?limit=${limit}`);
}

export async function createSftExport(payload: SftExportCreatePayload): Promise<ExportBatch> {
  const response = await fetch(`${getApiBase()}/api/exports/sft`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || "SFT export failed");
  }
  return response.json() as Promise<ExportBatch>;
}

export async function createDpoExport(payload: DpoExportCreatePayload): Promise<ExportBatch> {
  const response = await fetch(`${getApiBase()}/api/exports/dpo`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || "DPO export failed");
  }
  return response.json() as Promise<ExportBatch>;
}

export async function createRtcAnswer(
  sessionId: string,
  offer: RTCSessionDescriptionPayload
): Promise<RTCSessionDescriptionPayload> {
  const response = await fetch(`${getApiBase()}/api/rtc/sessions/${sessionId}/offer`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(offer),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || "RTC offer failed");
  }
  return response.json() as Promise<RTCSessionDescriptionPayload>;
}

export async function sendRtcIceCandidate(
  sessionId: string,
  candidate: RTCIceCandidatePayload
): Promise<void> {
  const response = await fetch(`${getApiBase()}/api/rtc/sessions/${sessionId}/ice-candidate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(candidate),
  });
  if (!response.ok) {
    throw new Error("RTC ICE candidate failed");
  }
}

export async function closeRtcSession(sessionId: string): Promise<void> {
  await fetch(`${getApiBase()}/api/rtc/sessions/${sessionId}`, {
    method: "DELETE",
  });
}
