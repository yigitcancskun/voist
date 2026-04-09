export type SessionSummary = {
  id: string;
  state: string;
  started_at: string;
};

export type DecisionAssessment = {
  decision: string;
  summary_reason: string;
  quality_risk: string | null;
  policy_risk: string | null;
  uncertainty_risk: string | null;
  risk_labels: string[];
  raw_payload: Record<string, unknown>;
  created_at: string;
};

export type DecisionCase = {
  id: number;
  session_id: string;
  user_turn_id: number;
  response_turn_id: number | null;
  source: string;
  topic: string;
  prompt: string;
  response: string;
  expected_response: string;
  decision: string;
  approved: string;
  label: string[];
  reviewer: string;
  notes: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string | null;
  assessments: DecisionAssessment[];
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
  decision_cases?: DecisionCase[];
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

export type ReviewCaseUpdatePayload = {
  approved?: string;
  label?: string[];
  expected_response?: string;
  response?: string;
  reviewer?: string;
  notes?: string;
  topic?: string;
};

export type ExportBatchItem = {
  id: number;
  case_id: number;
  created_at: string;
};

export type ExportBatch = {
  id: number;
  format: string;
  status: string;
  created_by: string;
  filters_json: Record<string, unknown>;
  record_count: number;
  payload_json: Array<Record<string, unknown>>;
  created_at: string;
  items: ExportBatchItem[];
};

export type SftExportCreatePayload = {
  created_by?: string;
  approved?: string;
  topics?: string[] | null;
};

export type EvaluationRunItem = {
  id: number;
  case_id: number;
  expected_decision: string;
  predicted_decision: string;
  expected_topic: string;
  predicted_topic: string;
  matched: boolean;
  details_json: Record<string, unknown>;
  created_at: string;
};

export type EvaluationRun = {
  id: number;
  kind: string;
  created_by: string;
  filters_json: Record<string, unknown>;
  case_count: number;
  match_count: number;
  accuracy: number;
  summary_json: Record<string, unknown>;
  created_at: string;
  items: EvaluationRunItem[];
};

export type ReplayEvaluationCreatePayload = {
  created_by?: string;
  approved?: string | null;
  topics?: string[] | null;
  limit?: number;
};
