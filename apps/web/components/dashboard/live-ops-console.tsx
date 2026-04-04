"use client"

import { startTransition, useEffect, useMemo, useState } from "react"
import { HugeiconsIcon } from "@hugeicons/react"
import { Activity02Icon, AiChat02Icon, Alert02Icon } from "@hugeicons/core-free-icons"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { RouteHeader } from "@/components/dashboard/route-header"
import { SectionHelp } from "@/components/dashboard/section-help"
import { SessionWorkspace } from "@/components/dashboard/session-workspace"
import { dashboardStatusPillClassName } from "@/components/dashboard/pill-styles"
import { getSessionDetail } from "@/lib/api"
import type { SessionDetail, SessionSummary, SocketEvent } from "@/lib/types"

const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000"

export function LiveOpsConsole({
  initialSessions,
  initialDetail,
  initialQueueCount,
}: {
  initialSessions: SessionSummary[]
  initialDetail: SessionDetail | null
  initialQueueCount: number
}) {
  const [sessions, setSessions] = useState(initialSessions)
  const [detail, setDetail] = useState(initialDetail)
  const [streamTokens, setStreamTokens] = useState<string[]>([])
  const [emotionTrail, setEmotionTrail] = useState<number[]>(() => [50, 52, 51, 56, 54, 58])
  const [connectionState, setConnectionState] = useState<"LIVE" | "OFFLINE">("OFFLINE")
  const [queueCount] = useState(initialQueueCount)

  const selectedSessionId = detail?.session.id ?? sessions[0]?.id ?? null

  const routeActions = useMemo(
    () => (
      <div className="flex flex-wrap items-center justify-end gap-2">
        <SectionHelp section="liveWorkspace" />
        <Badge
          variant={connectionState === "LIVE" ? "default" : "outline"}
          className={dashboardStatusPillClassName(connectionState)}
        >
          <HugeiconsIcon icon={Activity02Icon} data-icon="inline-start" strokeWidth={1.8} />
          {connectionState === "LIVE" ? "Live" : "Offline"}
        </Badge>
        {selectedSessionId ? (
          <Badge variant="outline" className="h-10 rounded-full px-4 text-sm">
            <HugeiconsIcon icon={AiChat02Icon} data-icon="inline-start" strokeWidth={1.8} />
            {selectedSessionId.slice(0, 8)}
          </Badge>
        ) : null}
      </div>
    ),
    [connectionState, selectedSessionId]
  )

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws/live-session`)

    ws.onopen = () => setConnectionState("LIVE")
    ws.onclose = () => setConnectionState("OFFLINE")

    ws.onmessage = async (event) => {
      const incoming = JSON.parse(event.data) as SocketEvent

      if (incoming.type === "llm.token") {
        const token = String(incoming.payload.token ?? "")
        setStreamTokens((current) => [...current.slice(-40), token])
      }

      if (incoming.type === "emotion.update") {
        const nextScore = Number(incoming.payload.emotion_score ?? 50)
        setEmotionTrail((current) => [...current.slice(-29), nextScore])
      }

      if (
        ["session.state", "transcript.partial", "prefix.response", "judge.queued"].includes(incoming.type)
      ) {
        await selectSession(incoming.session_id)
      }

      if (incoming.type === "session.state") {
        const state = String(incoming.payload.state ?? "")
        setSessions((current) => {
          const existing = current.find((session) => session.id === incoming.session_id)
          if (!existing) {
            return [
              {
                id: incoming.session_id,
                state,
                emotion_score: 50,
                latest_emotion_delta: 0,
                handoff_reason: null,
                started_at: new Date().toISOString(),
              },
              ...current,
            ]
          }
          return current.map((session) =>
            session.id === incoming.session_id ? { ...session, state } : session
          )
        })
      }
    }

    return () => ws.close()
  }, [])

  async function selectSession(sessionId: string) {
    const nextDetail = await getSessionDetail(sessionId)
    if (!nextDetail) {
      return
    }
    startTransition(() => {
      setDetail(nextDetail)
      setSessions((current) =>
        current.map((session) => (session.id === sessionId ? nextDetail.session : session))
      )
    })
  }

  async function refreshSessionList() {
    try {
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}/api/sessions/live`, {
        cache: "no-store",
      })
      if (!response.ok) {
        return
      }
      const nextSessions = (await response.json()) as SessionSummary[]
      setSessions(nextSessions)
      if (!detail && nextSessions[0]) {
        await selectSession(nextSessions[0].id)
      }
    } catch {
      return
    }
  }

  return (
    <div className="grid min-h-[calc(100svh-7rem)] gap-4 xl:grid-cols-[clamp(22rem,29vw,30rem)_minmax(0,1fr)]">
        <AppSidebar
          connectionState={connectionState}
          onRefresh={refreshSessionList}
          onSelectSession={selectSession}
          queueCount={queueCount}
          selectedSessionId={selectedSessionId}
          sessions={sessions}
        />
      <div className="min-w-0 space-y-4">
        <RouteHeader
          eyebrow="Live Ops"
          title="Monitor live sessions without leaving the operating surface."
          description="Track real-time transcript flow, streamed model output, emotional drift, and active call pressure from one route."
          actions={routeActions}
        />
        {connectionState === "OFFLINE" ? (
          <Alert className="border-border/80 bg-card/80 px-4 py-3">
            <HugeiconsIcon icon={Alert02Icon} strokeWidth={1.8} />
            <AlertTitle>WebSocket stream unavailable</AlertTitle>
            <AlertDescription>
              The live backend stream is offline. Transcript, token, and emotion telemetry will resume when the socket reconnects.
            </AlertDescription>
          </Alert>
        ) : null}
        <SessionWorkspace
          connectionState={connectionState}
          detail={detail}
          emotionTrail={emotionTrail}
          streamTokens={streamTokens}
        />
      </div>
    </div>
  )
}
