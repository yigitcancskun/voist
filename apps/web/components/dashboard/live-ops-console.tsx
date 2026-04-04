"use client"

import { startTransition, useEffect, useMemo, useRef, useState } from "react"
import { HugeiconsIcon } from "@hugeicons/react"
import { Activity02Icon, AiChat02Icon, Alert02Icon } from "@hugeicons/core-free-icons"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { RouteHeader } from "@/components/dashboard/route-header"
import { SectionHelp } from "@/components/dashboard/section-help"
import { SessionWorkspace } from "@/components/dashboard/session-workspace"
import { dashboardStatusPillClassName } from "@/components/dashboard/pill-styles"
import { AGENT_BANK_NAME, AGENT_DISPLAY_NAME } from "@/lib/agent"
import { getSessionDetail } from "@/lib/api"
import type { LiveWorkspaceTurn, SessionDetail, SessionSummary, SocketEvent } from "@/lib/types"

const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000"
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
const SESSION_CACHE_KEY = "voist.live-ops.cache"

type SessionWorkspaceState = {
  turns: LiveWorkspaceTurn[]
  partialTranscript: string | null
  tokenStream: string
  emotionTrail: number[]
}

type PersistedLiveOpsState = {
  selectedSessionId: string | null
  workspaces: Record<string, SessionWorkspaceState>
}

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
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(
    initialDetail?.session.id ?? initialSessions[0]?.id ?? null
  )
  const [workspaces, setWorkspaces] = useState<Record<string, SessionWorkspaceState>>(() =>
    initialDetail ? { [initialDetail.session.id]: buildWorkspaceFromDetail(initialDetail) } : {}
  )
  const [connectionState, setConnectionState] = useState<"LIVE" | "OFFLINE">("OFFLINE")
  const [queueCount] = useState(initialQueueCount)
  const [composerValue, setComposerValue] = useState("")
  const socketRef = useRef<WebSocket | null>(null)

  const selectedSession = sessions.find((session) => session.id === selectedSessionId) ?? null
  const selectedWorkspace =
    (selectedSessionId ? workspaces[selectedSessionId] : null) ?? emptyWorkspace(selectedSession?.emotion_score ?? 50)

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
        <Badge variant="outline" className="h-10 rounded-full px-4 text-sm">
          {AGENT_DISPLAY_NAME}
        </Badge>
      </div>
    ),
    [connectionState, selectedSessionId]
  )

  useEffect(() => {
    if (typeof window === "undefined") {
      return
    }

    const raw = window.sessionStorage.getItem(SESSION_CACHE_KEY)
    if (!raw) {
      return
    }

    try {
      const cached = JSON.parse(raw) as PersistedLiveOpsState
      if (cached.selectedSessionId) {
        setSelectedSessionId(cached.selectedSessionId)
      }
      if (cached.workspaces) {
        setWorkspaces((current) => ({ ...current, ...cached.workspaces }))
      }
    } catch {
      return
    }
  }, [])

  useEffect(() => {
    if (typeof window === "undefined") {
      return
    }
    const payload: PersistedLiveOpsState = {
      selectedSessionId,
      workspaces,
    }
    window.sessionStorage.setItem(SESSION_CACHE_KEY, JSON.stringify(payload))
  }, [selectedSessionId, workspaces])

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws/live-session`)
    socketRef.current = ws

    ws.onopen = () => setConnectionState("LIVE")
    ws.onclose = () => {
      socketRef.current = null
      setConnectionState("OFFLINE")
    }

    ws.onmessage = (event) => {
      const incoming = JSON.parse(event.data) as SocketEvent

      if (incoming.type === "session.state") {
        const state = String(incoming.payload.state ?? "")
        setSessions((current) => upsertSession(current, incoming.session_id, { state }))
        setWorkspaces((current) => ensureWorkspace(current, incoming.session_id))
        setSelectedSessionId((current) => current ?? incoming.session_id)
        return
      }

      if (incoming.type === "emotion.update") {
        const nextScore = Number(incoming.payload.emotion_score ?? 50)
        const nextDelta = Number(incoming.payload.emotion_delta ?? 0)
        setSessions((current) =>
          upsertSession(current, incoming.session_id, {
            emotion_score: nextScore,
            latest_emotion_delta: nextDelta,
          })
        )
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace(nextScore)
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              emotionTrail: [...workspace.emotionTrail.slice(-29), nextScore],
            },
          }
        })
        return
      }

      if (incoming.type === "transcript.partial") {
        const text = String(incoming.payload.text ?? "")
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              partialTranscript: text,
            },
          }
        })
        return
      }

      if (incoming.type === "transcript.final") {
        const text = String(incoming.payload.text ?? "")
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              partialTranscript: null,
              turns: appendFinalTurn(workspace.turns, {
                id: `user-${Date.now()}`,
                role: "USER",
                route: "stt",
                content: text,
                created_at: new Date().toISOString(),
                status: "final",
              }),
            },
          }
        })
        return
      }

      if (incoming.type === "prefix.response") {
        const text = String(incoming.payload.text ?? "")
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              turns: appendFinalTurn(workspace.turns, {
                id: `prefix-${Date.now()}`,
                role: "PREFIX",
                route: "prefix",
                content: text,
                created_at: new Date().toISOString(),
                status: "final",
              }),
            },
          }
        })
        return
      }

      if (incoming.type === "llm.token") {
        const chunk = String(incoming.payload.text ?? incoming.payload.token ?? "")
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          const assistantTurn = findLastTurn(
            workspace.turns,
            (turn) => turn.role === "ASSISTANT" && turn.status === "streaming"
          )
          const turns = assistantTurn
            ? workspace.turns.map((turn) =>
                turn.id === assistantTurn.id ? { ...turn, content: `${turn.content}${chunk}` } : turn
              )
            : [
                ...workspace.turns,
                {
                  id: `assistant-stream-${Date.now()}`,
                  role: "ASSISTANT",
                  route: "main",
                  content: chunk,
                  created_at: new Date().toISOString(),
                  status: "streaming" as const,
                },
              ]
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              tokenStream: `${workspace.tokenStream}${chunk}`,
              turns,
            },
          }
        })
        return
      }

      if (incoming.type === "main.response") {
        const text = String(incoming.payload.text ?? "")
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          const streamingTurn = findLastTurn(
            workspace.turns,
            (turn) => turn.role === "ASSISTANT" && turn.status === "streaming"
          )
          const turns = streamingTurn
            ? workspace.turns.map((turn) =>
                turn.id === streamingTurn.id ? { ...turn, content: text, status: "final" as const } : turn
              )
            : appendFinalTurn(workspace.turns, {
                id: `assistant-${Date.now()}`,
                role: "ASSISTANT",
                route: "main",
                content: text,
                created_at: new Date().toISOString(),
                status: "final",
              })
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              turns,
            },
          }
        })
        return
      }

      if (incoming.type === "handoff.triggered") {
        const reason = String(incoming.payload.reason ?? "")
        const text = String(incoming.payload.text ?? "Canlı temsilciye aktarım başlatıldı.")
        setSessions((current) =>
          upsertSession(current, incoming.session_id, {
            state: "HANDOFF_TRIGGERED",
            handoff_reason: reason,
          })
        )
        setWorkspaces((current) => {
          const workspace = current[incoming.session_id] ?? emptyWorkspace()
          return {
            ...current,
            [incoming.session_id]: {
              ...workspace,
              turns: appendFinalTurn(
                workspace.turns.filter((turn) => turn.status !== "streaming"),
                {
                  id: `handoff-${Date.now()}`,
                  role: "HANDOFF",
                  route: "handoff",
                  content: text,
                  created_at: new Date().toISOString(),
                  status: "final",
                }
              ),
            },
          }
        })
      }
    }

    return () => {
      socketRef.current = null
      ws.close()
    }
  }, [])

  async function selectSession(sessionId: string) {
    setSelectedSessionId(sessionId)
    const nextDetail = await getSessionDetail(sessionId)
    if (!nextDetail) {
      return
    }

    startTransition(() => {
      setSessions((current) => upsertSession(current, sessionId, nextDetail.session))
      setWorkspaces((current) => ({
        ...current,
        [sessionId]: mergeWorkspaceWithDetail(current[sessionId], nextDetail),
      }))
    })
  }

  async function refreshSessionList() {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/live`, {
        cache: "no-store",
      })
      if (!response.ok) {
        return
      }
      const nextSessions = (await response.json()) as SessionSummary[]
      setSessions(nextSessions)
      if (!selectedSessionId && nextSessions[0]) {
        await selectSession(nextSessions[0].id)
      }
    } catch {
      return
    }
  }

  function handleNewSession() {
    const socket = socketRef.current
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      return
    }

    const sessionId =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? `sim_${crypto.randomUUID().slice(0, 8)}`
        : `sim_${Math.random().toString(16).slice(2, 10)}`

    setSelectedSessionId(sessionId)
    setComposerValue("")
    setSessions((current) =>
      upsertSession(current, sessionId, {
        state: "LIVE",
        emotion_score: 50,
        latest_emotion_delta: 0,
        handoff_reason: null,
        started_at: new Date().toISOString(),
      })
    )
    setWorkspaces((current) => ({
      ...current,
      [sessionId]: emptyWorkspace(),
    }))
    socket.send(
      JSON.stringify({
        event: "session.start",
        metadata: {
          call_id: sessionId,
        },
      })
    )
  }

  function handleSendMessage() {
    const socket = socketRef.current
    if (!socket || socket.readyState !== WebSocket.OPEN || !selectedSessionId) {
      return
    }

    const text = composerValue.trim()
    if (!text) {
      return
    }

    socket.send(
      JSON.stringify({
        event: "transcript.final",
        payload: {
          text,
        },
      })
    )
    setComposerValue("")
  }

  return (
    <div className="grid min-h-[calc(100svh-7rem)] gap-4 xl:grid-cols-[clamp(22rem,29vw,30rem)_minmax(0,1fr)]">
      <AppSidebar
        connectionState={connectionState}
        onNewSession={handleNewSession}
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
          description={`Track real-time transcript flow, streamed model output, emotional drift, and active call pressure for ${AGENT_BANK_NAME} call flows from one route.`}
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
          canSendMessage={Boolean(selectedSessionId) && connectionState === "LIVE" && composerValue.trim().length > 0}
          composerValue={composerValue}
          connectionState={connectionState}
          onComposerChange={setComposerValue}
          onSendMessage={handleSendMessage}
          session={selectedSession}
          turns={selectedWorkspace.turns}
          partialTranscript={selectedWorkspace.partialTranscript}
          tokenStream={selectedWorkspace.tokenStream}
          emotionTrail={selectedWorkspace.emotionTrail}
        />
      </div>
    </div>
  )
}

function buildWorkspaceFromDetail(detail: SessionDetail): SessionWorkspaceState {
  return {
    turns: detail.turns.map((turn, index) => ({
      ...turn,
      id: `seed-${detail.session.id}-${index}`,
      status: "final",
    })),
    partialTranscript: null,
    tokenStream: "",
    emotionTrail: [detail.session.emotion_score || 50],
  }
}

function emptyWorkspace(seedScore = 50): SessionWorkspaceState {
  return {
    turns: [],
    partialTranscript: null,
    tokenStream: "",
    emotionTrail: [seedScore],
  }
}

function mergeWorkspaceWithDetail(
  current: SessionWorkspaceState | undefined,
  detail: SessionDetail
): SessionWorkspaceState {
  if (!current || current.turns.length === 0) {
    return buildWorkspaceFromDetail(detail)
  }
  return {
    ...current,
    turns: detail.turns.map((turn, index) => ({
      ...turn,
      id: `${detail.session.id}-${index}-${turn.created_at}`,
      status: "final",
    })),
    emotionTrail:
      current.emotionTrail.length > 1 ? current.emotionTrail : [detail.session.emotion_score || 50],
  }
}

function appendFinalTurn(turns: LiveWorkspaceTurn[], nextTurn: LiveWorkspaceTurn) {
  const lastTurn = turns.length > 0 ? turns[turns.length - 1] : undefined
  if (
    lastTurn &&
    lastTurn.role === nextTurn.role &&
    lastTurn.route === nextTurn.route &&
    lastTurn.content === nextTurn.content &&
    lastTurn.status === "final"
  ) {
    return turns
  }
  return [...turns, nextTurn]
}

function findLastTurn(
  turns: LiveWorkspaceTurn[],
  predicate: (turn: LiveWorkspaceTurn) => boolean
) {
  for (let index = turns.length - 1; index >= 0; index -= 1) {
    const turn = turns[index]
    if (predicate(turn)) {
      return turn
    }
  }
  return undefined
}

function ensureWorkspace(
  current: Record<string, SessionWorkspaceState>,
  sessionId: string
): Record<string, SessionWorkspaceState> {
  if (current[sessionId]) {
    return current
  }
  return {
    ...current,
    [sessionId]: emptyWorkspace(),
  }
}

function upsertSession(
  current: SessionSummary[],
  sessionId: string,
  partial: Partial<SessionSummary> | SessionSummary
): SessionSummary[] {
  const existing = current.find((session) => session.id === sessionId)
  if (!existing) {
    return [
      {
        id: sessionId,
        state: "LIVE",
        emotion_score: 50,
        latest_emotion_delta: 0,
        handoff_reason: null,
        started_at: new Date().toISOString(),
        ...partial,
      },
      ...current,
    ]
  }
  return current.map((session) =>
    session.id === sessionId ? { ...session, ...partial, id: sessionId } : session
  )
}
