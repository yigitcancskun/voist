export type MetricsStats = {
  balanced_accuracy: number | null;
  average_latency_ms: number | null;
  handoff_rate: number;
  judge_score_mean: number | null;
  active_sessions: number;
};

export type SessionSummary = {
  id: string;
  state: string;
  emotion_score: number;
  latest_emotion_delta: number;
  handoff_reason: string | null;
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
};

export type DpoCandidate = {
  id: number;
  session_id: string;
  prompt: string;
  chosen: string;
  rejected: string;
  metadata: Record<string, unknown>;
  status: string;
  created_at: string;
};

export type DpoApproveResponse = {
  candidate_id: number;
  status: string;
  approved_at: string;
};

export type DpoCandidateUpdate = {
  prompt?: string;
  chosen?: string;
  rejected?: string;
};

export type HandoffSettings = {
  stt_confidence_weight: number;
  emotion_delta_threshold: number;
  max_sequential_errors: number;
};

export type SocketEvent = {
  type: string;
  session_id: string;
  payload: Record<string, unknown>;
};

export type RiskBreakdown = {
  risk_score: number;
  emotion_risk: number;
  stt_risk: number;
  error_risk: number;
  intent_severity: number;
  triggered: boolean;
  reason: string;
};
