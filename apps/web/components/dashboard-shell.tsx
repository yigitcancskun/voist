"use client";

import { startTransition, useEffect, useState, type CSSProperties } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { AiBrainIcon, Alert02Icon } from "@hugeicons/core-free-icons";
import { motion } from "framer-motion";

import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { AppSidebar } from "@/components/dashboard/app-sidebar";
import { ApprovalQueue } from "@/components/dashboard/approval-queue";
import { KpiStrip } from "@/components/dashboard/kpi-strip";
import { SessionInspector } from "@/components/dashboard/session-inspector";
import { SessionWorkspace } from "@/components/dashboard/session-workspace";
import type {
  DpoCandidate,
  MetricsStats,
  SessionDetail,
  SessionSummary,
  SocketEvent,
} from "@/lib/types";
import { approveCandidate, getMetrics, getSessionDetail } from "@/lib/api";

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
  const [streamTokens, setStreamTokens] = useState("");
  const [emotionTrail, setEmotionTrail] = useState<number[]>(() => [50, 52, 51, 56, 54, 58]);
  const [connectionState, setConnectionState] = useState<"LIVE" | "OFFLINE">("OFFLINE");

  const selectedSessionId = detail?.session.id ?? sessions[0]?.id ?? null;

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
        const token = String(incoming.payload.text ?? incoming.payload.token ?? "");
        setStreamTokens((current) => `${current}${token}`);
      }

      if (incoming.type === "emotion.update") {
        const nextScore = Number(incoming.payload.emotion_score ?? 50);
        setEmotionTrail((current) => [...current.slice(-29), nextScore]);
      }

      if (incoming.type === "session.state") {
        const state = String(incoming.payload.state ?? "");
        setSessions((current) => {
          const existing = current.find((session) => session.id === incoming.session_id);
          if (!existing) {
            return current;
          }
          return current.map((session) =>
            session.id === incoming.session_id ? { ...session, state } : session,
          );
        });

        await Promise.all([selectSession(incoming.session_id), refreshMetrics()]);
      }
    };

    return () => ws.close();
  }, []);

  async function selectSession(sessionId: string) {
    const nextDetail = await getSessionDetail(sessionId);
    if (!nextDetail) {
      return;
    }

    startTransition(() => {
      setDetail(nextDetail);
    });
  }

  async function refreshMetrics() {
    try {
      const nextMetrics = await getMetrics();
      setMetrics(nextMetrics);
    } catch {
      return;
    }
  }

  async function refreshSessionList() {
    const response = await fetch(`${API_BASE}/api/sessions/live`, { cache: "no-store" });
    if (!response.ok) {
      return;
    }

    const nextSessions = (await response.json()) as SessionSummary[];
    setSessions(nextSessions);
  }

  async function handleApprove(candidateId: number) {
    const approved = await approveCandidate(candidateId);
    if (!approved) {
      return;
    }

    setCandidates((current) => current.filter((candidate) => candidate.id !== candidateId));
    await refreshMetrics();
  }

  return (
    <div
      className="flex min-h-svh w-full"
      style={
        {
          "--sidebar-width": "clamp(22rem, 29vw, 30rem)",
        } as CSSProperties
      }
    >
      <AppSidebar
        connectionState={connectionState}
        onNewSession={() => {}}
        onRefresh={refreshSessionList}
        onSelectSession={selectSession}
        queueCount={candidates.length}
        selectedSessionId={selectedSessionId}
        sessions={sessions}
      />
      <main className="min-w-0 flex-1 bg-transparent">
        <div className="relative flex min-h-svh flex-col">
          <div className="absolute inset-x-0 top-0 h-40 bg-[radial-gradient(circle_at_top,_hsl(var(--primary)/0.10),_transparent_55%)]" />
          <div className="relative flex flex-1 flex-col gap-4 p-4 md:p-6">
            <motion.header
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
              className="rounded-[2rem] border border-border/80 bg-card/90 px-6 py-5 shadow-sm backdrop-blur"
            >
              <div className="flex flex-col gap-4">
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline" className="h-9 rounded-full px-4 text-sm font-semibold">
                      <HugeiconsIcon icon={AiBrainIcon} data-icon="inline-start" strokeWidth={1.8} />
                      voist
                    </Badge>
                  </div>
                  <div className="space-y-2">
                    <h1 className="max-w-3xl text-3xl font-semibold tracking-tight text-foreground md:text-4xl">
                      voist
                    </h1>
                    <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
                      
                    </p>
                  </div>
                </div>

                {connectionState === "OFFLINE" ? (
                  <Alert className="border-border/80 bg-background/70 px-4 py-3">
                    <HugeiconsIcon icon={Alert02Icon} strokeWidth={1.8} />
                    <AlertTitle>WebSocket stream unavailable</AlertTitle>
                    <AlertDescription>
                      The live backend stream is offline. Token output and emotion telemetry are paused.
                    </AlertDescription>
                  </Alert>
                ) : null}
              </div>
            </motion.header>

            <KpiStrip metrics={metrics} />

            <div className="grid flex-1 gap-4 xl:grid-cols-[minmax(0,1fr)_25rem]">
              <SessionWorkspace
                canSendMessage={false}
                composerValue=""
                connectionState={connectionState}
                onComposerChange={() => {}}
                onSendMessage={() => {}}
                session={detail?.session ?? null}
                turns={
                  detail?.turns.map((turn, index) => ({
                    ...turn,
                    id: `${turn.created_at}-${index}`,
                    status: "final" as const,
                  })) ?? []
                }
                partialTranscript={null}
                tokenStream={streamTokens}
                emotionTrail={emotionTrail}
              />
              <div className="grid gap-4">
                <SessionInspector detail={detail} metrics={metrics} />
                <ApprovalQueue candidates={candidates} onApprove={handleApprove} />
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
