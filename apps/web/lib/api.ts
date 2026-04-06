import {
  RTCIceCandidatePayload,
  RTCSessionDescriptionPayload,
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

export async function createRtcAnswer(
  sessionId: string,
  offer: RTCSessionDescriptionPayload
): Promise<RTCSessionDescriptionPayload> {
  const response = await fetch(`${API_BASE}/api/rtc/sessions/${sessionId}/offer`, {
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
  const response = await fetch(`${API_BASE}/api/rtc/sessions/${sessionId}/ice-candidate`, {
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
  await fetch(`${API_BASE}/api/rtc/sessions/${sessionId}`, {
    method: "DELETE",
  });
}
