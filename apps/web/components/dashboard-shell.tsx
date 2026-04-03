"use client";

import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Activity, AlertTriangle, BrainCircuit, Gauge, Radio } from "lucide-react";

import type {
  DpoCandidate,
  MetricsStats,
  SessionDetail,
  SessionSummary,
  SocketEvent,
} from "@/lib/types";

type DashboardShellProps = {
  initialMetrics: MetricsStats;
  initialSessions: SessionSummary[];
  initialDetail: SessionDetail | null;
  initialCandidates: DpoCandidate[];
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000";

export function DashboardShell({
  initialMetrics,
  initialSessions,
  initialDetail,
  initialCandidates,
}: DashboardShellProps) {
  const [metrics, setMetrics] = useState(initialMetrics);
  const [sessions, setSessions] = useState(initialSessions);
  const [detail, setDetail] = useState(initialDetail);
  const [candidates, setCandidates] = useState(initialCandidates);
  const [streamTokens, setStreamTokens] = useState<string[]>([]);
  const [emotionTrail, setEmotionTrail] = useState<number[]>(() => [50, 52, 51, 56, 54, 58]);
  const [connectionState, setConnectionState] = useState<"LIVE" | "OFFLINE">("OFFLINE");

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws/live-session`);

    ws.onopen = () => {
      setConnectionState("LIVE");
    };

    ws.onclose = () => {
      setConnectionState("OFFLINE");
    };

    ws.onmessage = async (event) => {
      const incoming = JSON.parse(event.data) as SocketEvent;

      if (incoming.type === "llm.token") {
        const token = String(incoming.payload.token ?? "");
        setStreamTokens((current) => [...current.slice(-18), token]);
      }

      if (incoming.type === "emotion.update") {
        const nextScore = Number(incoming.payload.emotion_score ?? 50);
        setEmotionTrail((current) => [...current.slice(-23), nextScore]);
      }

      if (incoming.type === "session.state") {
        const state = String(incoming.payload.state ?? "");
        setSessions((current) =>
          current.map((session) =>
            session.id === incoming.session_id ? { ...session, state } : session,
          ),
        );

        const response = await fetch(`${API_BASE}/api/sessions/${incoming.session_id}`, {
          cache: "no-store",
        });
        if (response.ok) {
          const nextDetail = (await response.json()) as SessionDetail;
          setDetail(nextDetail);
        }
      }
    };

    return () => ws.close();
  }, []);

  const kpiItems = useMemo(
    () => [
      {
        label: "Balanced accuracy",
        value:
          metrics.balanced_accuracy === null ? "n/a" : metrics.balanced_accuracy.toFixed(2),
        icon: BrainCircuit,
      },
      {
        label: "Avg latency",
        value:
          metrics.average_latency_ms === null
            ? "n/a"
            : `${Math.round(metrics.average_latency_ms)} ms`,
        icon: Gauge,
      },
      {
        label: "Handoff rate",
        value: `${(metrics.handoff_rate * 100).toFixed(1)}%`,
        icon: AlertTriangle,
      },
      {
        label: "Live sessions",
        value: String(metrics.active_sessions),
        icon: Activity,
      },
    ],
    [metrics],
  );

  return (
    <main className="min-h-screen px-4 py-4 md:px-8">
      <div className="mx-auto grid min-h-[calc(100vh-2rem)] max-w-[1600px] grid-cols-1 gap-4 border border-grid/60 bg-ink/80 p-4 shadow-panel backdrop-blur md:grid-cols-[300px_minmax(0,1fr)_360px]">
        <aside className="flex flex-col gap-4 border border-grid/70 bg-steel/40 p-4">
          <div className="border-b border-grid/70 pb-4">
            <div className="flex items-center justify-between">
              <p className="font-mono text-xs uppercase tracking-[0.32em] text-mist">
                voist
              </p>
              <div className="flex items-center gap-2 text-xs text-signal">
                <Radio className="h-4 w-4" />
                {connectionState}
              </div>
            </div>
            <h1 className="mt-3 max-w-[12ch] font-display text-4xl leading-none text-white">
              Live session control
            </h1>
            <p className="mt-3 max-w-[28ch] text-sm leading-6 text-mist">
              Session state, token flow and approval queue in one operating surface.
            </p>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-grid/60 pb-2">
              <h2 className="font-mono text-xs uppercase tracking-[0.3em] text-mist">
                Active sessions
              </h2>
              <span className="text-xs text-mist">{sessions.length}</span>
            </div>
            {sessions.length === 0 ? (
              <p className="text-sm text-mist">No live sessions.</p>
            ) : (
              sessions.map((session) => (
                <button
                  key={session.id}
                  type="button"
                  onClick={async () => {
                    const response = await fetch(`${API_BASE}/api/sessions/${session.id}`, {
                      cache: "no-store",
                    });
                    if (response.ok) {
                      const nextDetail = (await response.json()) as SessionDetail;
                      setDetail(nextDetail);
                    }
                  }}
                  className="w-full border border-grid/70 px-3 py-3 text-left transition hover:border-signal/60 hover:bg-signal/5"
                >
                  <p className="truncate font-mono text-xs text-mist">{session.id}</p>
                  <div className="mt-2 flex items-center justify-between">
                    <span className="text-sm text-white">{session.state}</span>
                    <span
                      className={`font-mono text-xs ${
                        session.latest_emotion_delta >= 0 ? "text-signal" : "text-ember"
                      }`}
                    >
                      {session.latest_emotion_delta >= 0 ? "+" : ""}
                      {session.latest_emotion_delta}
                    </span>
                  </div>
                </button>
              ))
            )}
          </div>
        </aside>

        <section className="flex flex-col gap-4 border border-grid/70 bg-steel/25 p-4">
          <div className="grid gap-3 border-b border-grid/60 pb-4 md:grid-cols-4">
            {kpiItems.map((item, index) => (
              <motion.div
                key={item.label}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.06 * index, duration: 0.35 }}
                className="border border-grid/70 px-3 py-4"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                    {item.label}
                  </span>
                  <item.icon className="h-4 w-4 text-signal" />
                </div>
                <p className="mt-4 font-display text-3xl text-white">{item.value}</p>
              </motion.div>
            ))}
          </div>

          <div className="grid flex-1 gap-4 md:grid-cols-[minmax(0,1fr)_280px]">
            <div className="flex min-h-[420px] flex-col border border-grid/70 p-4">
              <div className="flex items-center justify-between border-b border-grid/60 pb-3">
                <div>
                  <h2 className="font-mono text-xs uppercase tracking-[0.3em] text-mist">
                    Transcript and state
                  </h2>
                  <p className="mt-2 text-sm text-mist">
                    Selected session, token stream and handoff trace.
                  </p>
                </div>
                <span className="text-sm text-white">
                  {detail?.session.state ?? "No session selected"}
                </span>
              </div>

              <div className="grid flex-1 gap-4 pt-4 md:grid-cols-[minmax(0,1fr)_240px]">
                <div className="space-y-3 overflow-auto pr-2">
                  {detail?.turns.length ? (
                    detail.turns.map((turn) => (
                      <div key={`${turn.created_at}-${turn.content}`} className="border-l border-grid pl-4">
                        <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                          {turn.role}
                        </p>
                        <p className="mt-2 text-sm leading-7 text-white/90">{turn.content}</p>
                      </div>
                    ))
                  ) : (
                    <p className="text-sm text-mist">Transcript waiting for a live session.</p>
                  )}
                </div>

                <div className="border border-grid/70 bg-ink/50 p-4">
                  <div className="flex items-center justify-between">
                    <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                      Token stream
                    </p>
                    <span className="h-px w-16 animate-pulseLine bg-signal" />
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2 text-sm leading-7 text-white/90">
                    {streamTokens.length ? (
                      streamTokens.map((token, index) => (
                        <motion.span
                          key={`${token}-${index}`}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.2 }}
                          className="border border-grid/60 px-2 py-1"
                        >
                          {token}
                        </motion.span>
                      ))
                    ) : (
                      <span className="text-mist">No streamed tokens yet.</span>
                    )}
                  </div>
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <div className="border border-grid/70 p-4">
                <div className="border-b border-grid/60 pb-3">
                  <h2 className="font-mono text-xs uppercase tracking-[0.3em] text-mist">
                    Emotion trend
                  </h2>
                  <p className="mt-2 text-sm text-mist">
                    Session score trace from incoming audio.
                  </p>
                </div>
                <div className="mt-6 flex h-40 items-end gap-2">
                  {emotionTrail.map((value, index) => (
                    <motion.div
                      key={`${value}-${index}`}
                      initial={{ height: 0 }}
                      animate={{ height: `${Math.max(16, value)}%` }}
                      transition={{ duration: 0.4, delay: index * 0.015 }}
                      className={`flex-1 ${
                        value >= 50 ? "bg-signal/90" : "bg-ember/90"
                      }`}
                    />
                  ))}
                </div>
              </div>

              <div className="border border-grid/70 p-4">
                <div className="border-b border-grid/60 pb-3">
                  <h2 className="font-mono text-xs uppercase tracking-[0.3em] text-mist">
                    Approval queue
                  </h2>
                  <p className="mt-2 text-sm text-mist">
                    Pending DPO pairs waiting for operator approval.
                  </p>
                </div>
                <div className="mt-4 space-y-4">
                  {candidates.length === 0 ? (
                    <p className="text-sm text-mist">No pending candidates.</p>
                  ) : (
                    candidates.map((candidate) => (
                      <motion.div
                        key={candidate.id}
                        initial={{ opacity: 0, x: 16 }}
                        animate={{ opacity: 1, x: 0 }}
                        className="border border-grid/60 p-3"
                      >
                        <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                          Session {candidate.session_id.slice(0, 8)}
                        </p>
                        <p className="mt-3 text-sm text-white">{candidate.prompt}</p>
                        <div className="mt-3 grid gap-2 text-xs text-mist">
                          <p>Chosen: {candidate.chosen}</p>
                          <p>Rejected: {candidate.rejected}</p>
                        </div>
                        <button
                          type="button"
                          className="mt-4 border border-signal/60 px-3 py-2 text-xs uppercase tracking-[0.28em] text-signal transition hover:bg-signal hover:text-ink"
                          onClick={async () => {
                            const response = await fetch(
                              `${API_BASE}/api/dataset/${candidate.id}/approve`,
                              {
                                method: "POST",
                              },
                            );
                            if (response.ok) {
                              setCandidates((current) =>
                                current.filter((entry) => entry.id !== candidate.id),
                              );
                            }
                          }}
                        >
                          Approve
                        </button>
                      </motion.div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>

        <aside className="flex flex-col gap-4 border border-grid/70 bg-steel/35 p-4">
          <div className="border-b border-grid/60 pb-3">
            <p className="font-mono text-xs uppercase tracking-[0.3em] text-mist">
              Operator rail
            </p>
            <h2 className="mt-3 font-display text-3xl leading-none text-white">
              Decision context
            </h2>
          </div>

          <div className="space-y-4 text-sm text-mist">
            <div className="border border-grid/60 p-4">
              <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                Handoff status
              </p>
              <p className="mt-3 text-lg text-white">{detail?.session.handoff_reason ?? "No handoff"}</p>
            </div>
            <div className="border border-grid/60 p-4">
              <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                Judge mean
              </p>
              <p className="mt-3 text-lg text-white">
                {metrics.judge_score_mean === null ? "n/a" : metrics.judge_score_mean.toFixed(1)}
              </p>
            </div>
            <div className="border border-grid/60 p-4">
              <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-mist">
                Queue pressure
              </p>
              <p className="mt-3 text-lg text-white">{candidates.length} approvals pending</p>
            </div>
          </div>
        </aside>
      </div>
    </main>
  );
}

