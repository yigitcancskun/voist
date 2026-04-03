import {
  DpoCandidate,
  DpoApproveResponse,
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
