import {
  DpoCandidate,
  DpoApproveResponse,
  DpoCandidateUpdate,
  HandoffSettings,
  MetricsStats,
  SessionDetail,
  SessionSummary,
} from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    next: { revalidate: 0 },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`API request failed for ${path}`);
  }

  return response.json() as Promise<T>;
}

export async function getMetrics(): Promise<MetricsStats> {
  return fetchJson<MetricsStats>("/api/metrics/stats");
}

export async function getLiveSessions(): Promise<SessionSummary[]> {
  return fetchJson<SessionSummary[]>("/api/sessions/live");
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

export async function getPendingCandidates(): Promise<DpoCandidate[]> {
  return fetchJson<DpoCandidate[]>("/api/dataset/pending");
}

export async function approveCandidate(candidateId: number): Promise<DpoApproveResponse | null> {
  try {
    const response = await fetch(`${API_BASE}/api/dataset/${candidateId}/approve`, {
      method: "POST",
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as DpoApproveResponse;
  } catch {
    return null;
  }
}

export async function updateCandidate(
  candidateId: number,
  payload: DpoCandidateUpdate,
): Promise<DpoCandidate | null> {
  try {
    const response = await fetch(`${API_BASE}/api/dataset/${candidateId}`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as DpoCandidate;
  } catch {
    return null;
  }
}

export async function deleteCandidate(candidateId: number): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE}/api/dataset/${candidateId}`, {
      method: "DELETE",
    });

    return response.ok;
  } catch {
    return false;
  }
}

export async function getHandoffSettings(): Promise<HandoffSettings | null> {
  try {
    return await fetchJson<HandoffSettings>("/api/settings/handoff");
  } catch {
    return null;
  }
}

export async function updateHandoffSettings(
  payload: Partial<HandoffSettings>,
): Promise<HandoffSettings | null> {
  try {
    const response = await fetch(`${API_BASE}/api/settings/handoff`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as HandoffSettings;
  } catch {
    return null;
  }
}

export function getDatasetExportUrl(startDate?: string, endDate?: string): string {
  const url = new URL(`${API_BASE}/api/dataset/export`);
  if (startDate) {
    url.searchParams.set("start_date", startDate);
  }
  if (endDate) {
    url.searchParams.set("end_date", endDate);
  }
  return url.toString();
}
