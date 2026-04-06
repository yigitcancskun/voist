export type SessionSummary = {
  id: string;
  state: string;
  started_at: string;
};

export type Turn = {
  role: string;
  content: string;
  route: string | null;
  created_at: string;
};

export type LiveWorkspaceTurn = Turn & {
  id: string;
  status?: "partial" | "streaming" | "final";
  latency_ms?: number | null;
  phase_label?: string | null;
};

export type SessionDetail = {
  session: SessionSummary;
  turns: Turn[];
  audio_assets?: unknown[];
};

export type SocketEvent = {
  type: string;
  session_id: string;
  payload: Record<string, unknown>;
};

export type RTCSessionDescriptionPayload = {
  sdp: string;
  type: string;
};

export type RTCIceCandidatePayload = {
  candidate: string | null;
  sdpMid: string | null;
  sdpMLineIndex: number | null;
};
