"use client";

import { useEffect, useRef, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiChat02Icon,
  AiVoiceIcon,
  CheckmarkCircle02Icon,
  StopLossOrderIcon,
} from "@hugeicons/core-free-icons";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Textarea } from "@/components/ui/textarea";
import { closeRtcSession, createReviewCase, createRtcAnswer } from "@/lib/api";
import type { LiveWorkspaceTurn, SessionDetail, SessionSummary, SocketEvent } from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000";
const MAX_UTTERANCE_MS = 12000;
const INTERRUPT_IDLE_PROMPT_MS = 2800;
const INTERRUPT_IDLE_PROMPT_TEXT = "Evet, sizi dinliyorum.";
const HANDOFF_FASTLANE_TERMS = [
  "temsilci",
  "musteri temsilci",
  "müşteri temsilci",
  "canli temsilci",
  "canlı temsilci",
  "operator",
  "operatör",
  "yetkili",
  "amir",
  "yonetici",
  "yönetici",
  "insan",
  "canli destek",
  "canlı destek",
];

type PipelineState = {
  stage: string;
  endpointDecision: string;
  turnStartedAt: number | null;
  sttPartialMs: number | null;
  sttFinalMs: number | null;
  firstTokenMs: number | null;
  totalMs: number | null;
  backendFirstTokenMs: number | null;
  backendTotalMs: number | null;
  ttsProvider: string;
  ttsMode: string;
};

type BargeInTelemetry = {
  stage: string;
  lastVadScore: number | null;
  lastSpeechScore: number | null;
  candidateCount: number;
  rejectCount: number;
  interruptCount: number;
  lastUpdatedAt: number | null;
};

type AudioProcessingState = {
  echoCancellation: boolean | null;
  noiseSuppression: boolean | null;
  autoGainControl: boolean | null;
  echoCancellationMode: string | null;
  sampleRate: number | null;
  channelCount: number | null;
};

type QuickReviewDraft = {
  turnId: string;
  prompt: string;
  response: string;
  chosenAnswer: string;
  qualityScore: number;
  policyScore: number;
  uncertaintyScore: number;
  notes: string;
};

function buildSessionAliasMap(items: SessionSummary[]) {
  const orderedIds = [...items]
    .sort((left, right) => {
      const leftTime = new Date(left.started_at).getTime();
      const rightTime = new Date(right.started_at).getTime();
      return rightTime - leftTime;
    })
    .map((item) => item.id);

  return new Map(orderedIds.map((sessionId, index) => [sessionId, `Session ${index + 1}`]));
}

const DEFAULT_PIPELINE: PipelineState = {
  stage: "Idle",
  endpointDecision: "Waiting",
  turnStartedAt: null,
  sttPartialMs: null,
  sttFinalMs: null,
  firstTokenMs: null,
  totalMs: null,
  backendFirstTokenMs: null,
  backendTotalMs: null,
  ttsProvider: "-",
  ttsMode: "-",
};

const DEFAULT_BARGE_IN: BargeInTelemetry = {
  stage: "Idle",
  lastVadScore: null,
  lastSpeechScore: null,
  candidateCount: 0,
  rejectCount: 0,
  interruptCount: 0,
  lastUpdatedAt: null,
};

const DEFAULT_AUDIO_PROCESSING: AudioProcessingState = {
  echoCancellation: null,
  noiseSuppression: null,
  autoGainControl: null,
  echoCancellationMode: null,
  sampleRate: null,
  channelCount: null,
};

let playbackQueue: Promise<void> = Promise.resolve();

export function LiveMonitorConsole({
  initialSessions,
  initialDetail,
}: {
  initialSessions: SessionSummary[];
  initialDetail: SessionDetail | null;
}) {
  const [sessions, setSessions] = useState(initialSessions);
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(initialDetail?.session.id ?? initialSessions[0]?.id ?? null);
  const [turns, setTurns] = useState<LiveWorkspaceTurn[]>(
    initialDetail?.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, source_turn_id: turn.id, status: "final" })) ?? []
  );
  const [partialTranscript, setPartialTranscript] = useState("");
  const [pipeline, setPipeline] = useState<PipelineState>(DEFAULT_PIPELINE);
  const [bargeIn, setBargeIn] = useState<BargeInTelemetry>(DEFAULT_BARGE_IN);
  const [audioProcessing, setAudioProcessing] = useState<AudioProcessingState>(DEFAULT_AUDIO_PROCESSING);
  const [connectionState, setConnectionState] = useState<"Ready" | "Reconnecting...">("Reconnecting...");
  const [micState, setMicState] = useState<"idle" | "recording" | "error">("idle");
  const [micError, setMicError] = useState("");
  const [loadingSessionId, setLoadingSessionId] = useState<string | null>(null);
  const [quickReviewOpen, setQuickReviewOpen] = useState(false);
  const [quickReviewDraft, setQuickReviewDraft] = useState<QuickReviewDraft | null>(null);
  const [quickReviewError, setQuickReviewError] = useState("");
  const [quickReviewMessage, setQuickReviewMessage] = useState("");
  const [isSavingQuickReview, setIsSavingQuickReview] = useState(false);
  const [chatHasOverflow, setChatHasOverflow] = useState(false);
  const [chatHasMoreBelow, setChatHasMoreBelow] = useState(false);
  const [chatHasMoreAbove, setChatHasMoreAbove] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const connectPromiseRef = useRef<Promise<WebSocket> | null>(null);
  const chatScrollAreaRef = useRef<HTMLDivElement | null>(null);
  const previousSelectedSessionIdRef = useRef<string | null>(selectedSessionId);
  const shouldStickChatToBottomRef = useRef(true);
  const selectedSessionIdRef = useRef<string | null>(selectedSessionId);
  const partialTranscriptRef = useRef("");
  const turnStartedAtRef = useRef<number | null>(null);
  const endpointDecisionRef = useRef(DEFAULT_PIPELINE.endpointDecision);
  const responseStartedAtRef = useRef<number | null>(null);
  const lastTranscriptAtRef = useRef<number>(0);
  const lastStableTranscriptAtRef = useRef<number>(0);
  const lastPartialSignatureRef = useRef("");
  const lastWordGrowthAtRef = useRef<number>(0);
  const lastWordSnapshotRef = useRef("");
  const mountedRef = useRef(true);
  const audioContextRef = useRef<AudioContext | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const remoteAudioRef = useRef<HTMLAudioElement | null>(null);
  const peerConnectionRef = useRef<RTCPeerConnection | null>(null);
  const utterancePendingRef = useRef(false);
  const firstTokenSeenRef = useRef(false);
  const interactionModeRef = useRef<"listening" | "processing" | "speaking" | "interrupt_candidate">("listening");
  const activePlaybackTokenRef = useRef<string | null>(null);
  const invalidatedPlaybackTokensRef = useRef<Set<string>>(new Set());
  const activeBufferSourceRef = useRef<AudioBufferSourceNode | null>(null);
  const activeHtmlAudioRef = useRef<HTMLAudioElement | null>(null);
  const playbackFallbackTimersRef = useRef<Map<string, number>>(new Map());
  const localInterruptTriggeredRef = useRef(false);
  const interruptIdleTimerRef = useRef<number | null>(null);
  const finalizeSyncTimerRef = useRef<number | null>(null);

  const isOnline = connectionState === "Ready";
  const sessionAliasMap = buildSessionAliasMap(sessions);

  useEffect(() => {
    selectedSessionIdRef.current = selectedSessionId;
  }, [selectedSessionId]);

  useEffect(() => {
    endpointDecisionRef.current = pipeline.endpointDecision;
  }, [pipeline.endpointDecision]);

  useEffect(() => {
    const viewport = getChatViewport();
    if (!viewport) {
      return;
    }

    const update = () => syncChatScrollState();
    update();

    viewport.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);

    return () => {
      viewport.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  useEffect(() => {
    const sessionChanged = previousSelectedSessionIdRef.current !== selectedSessionId;
    const shouldAutoStick = shouldStickChatToBottomRef.current || sessionChanged;

    const frame = window.requestAnimationFrame(() => {
      if (shouldAutoStick) {
        scrollChatToBottom(sessionChanged ? "auto" : "smooth");
      }
      syncChatScrollState();
      previousSelectedSessionIdRef.current = selectedSessionId;
    });

    return () => window.cancelAnimationFrame(frame);
  }, [partialTranscript, selectedSessionId, turns]);

  function updatePartialTranscript(value: string) {
    partialTranscriptRef.current = value;
    setPartialTranscript(value);
  }

  function resetTurnTracking(clearPartial = true) {
    turnStartedAtRef.current = null;
    lastTranscriptAtRef.current = 0;
    lastStableTranscriptAtRef.current = 0;
    lastPartialSignatureRef.current = "";
    lastWordGrowthAtRef.current = 0;
    lastWordSnapshotRef.current = "";
    if (clearPartial) {
      updatePartialTranscript("");
    }
  }

  function getChatViewport() {
    return chatScrollAreaRef.current?.querySelector("[data-slot='scroll-area-viewport']") as HTMLDivElement | null;
  }

  function syncChatScrollState() {
    const viewport = getChatViewport();
    if (!viewport) {
      setChatHasOverflow(false);
      setChatHasMoreBelow(false);
      setChatHasMoreAbove(false);
      shouldStickChatToBottomRef.current = true;
      return;
    }

    const maxScrollTop = Math.max(0, viewport.scrollHeight - viewport.clientHeight);
    const hasOverflow = maxScrollTop > 24;
    const hasMoreBelow = hasOverflow && viewport.scrollTop < maxScrollTop - 16;
    const hasMoreAbove = viewport.scrollTop > 16;

    setChatHasOverflow(hasOverflow);
    setChatHasMoreBelow(hasMoreBelow);
    setChatHasMoreAbove(hasMoreAbove);
    shouldStickChatToBottomRef.current = !hasMoreBelow;
  }

  function scrollChatToBottom(behavior: ScrollBehavior = "smooth") {
    const viewport = getChatViewport();
    if (!viewport) {
      return;
    }
    viewport.scrollTo({ top: viewport.scrollHeight, behavior });
  }

  function sendPlaybackEvent(event: "playback.started" | "playback.finished", playbackToken: string) {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN || !selectedSessionIdRef.current || !playbackToken) {
      return;
    }
    socket.send(JSON.stringify({ event, payload: { playback_token: playbackToken } }));
  }

  function openQuickReview(turn: LiveWorkspaceTurn) {
    if (!selectedSessionIdRef.current) {
      return;
    }
    setQuickReviewDraft({
      turnId: turn.id,
      prompt: findNearestUserPrompt(turns, turn.id),
      response: turn.content,
      chosenAnswer: "",
      qualityScore: 2,
      policyScore: 2,
      uncertaintyScore: 2,
      notes: "",
    });
    setQuickReviewError("");
    setQuickReviewMessage("");
    setQuickReviewOpen(true);
  }

  function updateQuickReviewDraft<K extends keyof QuickReviewDraft>(key: K, value: QuickReviewDraft[K]) {
    setQuickReviewDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  async function saveQuickReview() {
    if (!selectedSessionIdRef.current || !quickReviewDraft) {
      return;
    }
    setIsSavingQuickReview(true);
    setQuickReviewError("");
    setQuickReviewMessage("");
    try {
      await createReviewCase({
        session_id: selectedSessionIdRef.current,
        prompt: quickReviewDraft.prompt,
        response: quickReviewDraft.response,
        expected_response: quickReviewDraft.chosenAnswer,
        notes: quickReviewDraft.notes,
        decision: "respond",
        approved: "pending",
        topic: "general",
        manual_quality_score: quickReviewDraft.qualityScore,
        manual_policy_score: quickReviewDraft.policyScore,
        manual_uncertainty_score: quickReviewDraft.uncertaintyScore,
      });
      setQuickReviewMessage("Review kaydi olusturuldu.");
      window.setTimeout(() => {
        setQuickReviewOpen(false);
        setQuickReviewDraft(null);
        setQuickReviewMessage("");
      }, 700);
    } catch (error) {
      setQuickReviewError(error instanceof Error ? error.message : "Quick review kaydedilemedi.");
    } finally {
      setIsSavingQuickReview(false);
    }
  }

  function clearPlaybackFallback(playbackToken?: string | null) {
    if (!playbackToken) {
      for (const timer of playbackFallbackTimersRef.current.values()) {
        window.clearTimeout(timer);
      }
      playbackFallbackTimersRef.current.clear();
      return;
    }
    const timer = playbackFallbackTimersRef.current.get(playbackToken);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      playbackFallbackTimersRef.current.delete(playbackToken);
    }
  }

  function schedulePlaybackFallback(
    playbackToken: string,
    payload: Record<string, unknown>,
    onFinishedState?: () => void
  ) {
    const audioB64 = typeof payload.audio_b64 === "string" ? payload.audio_b64 : "";
    if (!playbackToken || !audioB64) {
      return;
    }
    clearPlaybackFallback(playbackToken);
    const timer = window.setTimeout(() => {
      playbackFallbackTimersRef.current.delete(playbackToken);
      if (activePlaybackTokenRef.current !== playbackToken) {
        return;
      }
      void queueSpeechPlayback(payload, audioContextRef.current, {
        playbackToken,
        canPlay: () => activePlaybackTokenRef.current === playbackToken,
        onStart: () => sendPlaybackEvent("playback.started", playbackToken),
        onFinish: () => {
          sendPlaybackEvent("playback.finished", playbackToken);
          onFinishedState?.();
        },
        registerBufferSource: (source) => {
          activeBufferSourceRef.current = source;
        },
        registerHtmlAudio: (audio) => {
          activeHtmlAudioRef.current = audio;
        },
      });
    }, 900);
    playbackFallbackTimersRef.current.set(playbackToken, timer);
  }

  function stopActivePlayback() {
    try {
      activeBufferSourceRef.current?.stop(0);
    } catch {}
    activeBufferSourceRef.current?.disconnect();
    activeBufferSourceRef.current = null;
    try {
      activeHtmlAudioRef.current?.pause();
      if (activeHtmlAudioRef.current) {
        activeHtmlAudioRef.current.currentTime = 0;
      }
    } catch {}
    activeHtmlAudioRef.current = null;
    try {
      remoteAudioRef.current?.pause();
    } catch {}
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }

  async function closePeerConnection() {
    const connection = peerConnectionRef.current;
    peerConnectionRef.current = null;
    if (remoteAudioRef.current) {
      remoteAudioRef.current.srcObject = null;
    }
    if (connection) {
      connection.ontrack = null;
      connection.onicecandidate = null;
      connection.onconnectionstatechange = null;
      connection.close();
    }
  }

  async function waitForIceGatheringComplete(connection: RTCPeerConnection) {
    if (connection.iceGatheringState === "complete") {
      return;
    }
    await new Promise<void>((resolve) => {
      const handleStateChange = () => {
        if (connection.iceGatheringState === "complete") {
          connection.removeEventListener("icegatheringstatechange", handleStateChange);
          resolve();
        }
      };
      connection.addEventListener("icegatheringstatechange", handleStateChange);
    });
  }

  async function ensureAudioContextReady() {
    const AudioContextCtor =
      typeof window !== "undefined" ? window.AudioContext ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext : undefined;
    if (!AudioContextCtor) {
      return null;
    }
    if (!audioContextRef.current || audioContextRef.current.state === "closed") {
      audioContextRef.current = new AudioContextCtor();
    }
    if (audioContextRef.current.state === "suspended") {
      await audioContextRef.current.resume();
    }
    return audioContextRef.current;
  }

  function clearInterruptIdlePrompt() {
    if (interruptIdleTimerRef.current !== null) {
      window.clearTimeout(interruptIdleTimerRef.current);
      interruptIdleTimerRef.current = null;
    }
  }

  function clearFinalizeSyncTimer() {
    if (finalizeSyncTimerRef.current !== null) {
      window.clearTimeout(finalizeSyncTimerRef.current);
      finalizeSyncTimerRef.current = null;
    }
  }

  async function syncSessionDetail(sessionId: string) {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/${sessionId}`, { cache: "no-store" });
      if (!response.ok) {
        return;
      }
      const detail = (await response.json()) as SessionDetail;
      if (selectedSessionIdRef.current !== sessionId) {
        return;
      }
      setTurns(detail.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, source_turn_id: turn.id, status: "final" })));
      resetTurnTracking();
      utterancePendingRef.current = false;
      if (interactionModeRef.current === "processing") {
        interactionModeRef.current = "listening";
      }
      setPipeline((current) => ({
        ...current,
        stage: detail.session.state === "HANDOFF_TRIGGERED" ? "Handoff" : "Listening",
      }));
    } catch {
      return;
    }
  }

  function scheduleInterruptIdlePrompt() {
    clearInterruptIdlePrompt();
    interruptIdleTimerRef.current = window.setTimeout(() => {
      interruptIdleTimerRef.current = null;
      if (
        !mediaStreamRef.current ||
        interactionModeRef.current !== "listening" ||
        partialTranscriptRef.current.trim() ||
        utterancePendingRef.current
      ) {
        return;
      }
      setPipeline((current) => ({
        ...current,
        stage: "Your turn",
      }));
      void speakText(INTERRUPT_IDLE_PROMPT_TEXT);
    }, INTERRUPT_IDLE_PROMPT_MS);
  }

  function acceptPlaybackToken(playbackToken: string) {
    if (!playbackToken) {
      return true;
    }
    if (invalidatedPlaybackTokensRef.current.has(playbackToken)) {
      return false;
    }
    if (!activePlaybackTokenRef.current) {
      activePlaybackTokenRef.current = playbackToken;
      return true;
    }
    return activePlaybackTokenRef.current === playbackToken;
  }

  function resetPlaybackToken(playbackToken?: string | null) {
    if (!playbackToken || activePlaybackTokenRef.current === playbackToken) {
      activePlaybackTokenRef.current = null;
    }
  }

  function updateBargeInTelemetry(payload: Record<string, unknown>) {
    const stage = String(payload.stage ?? "Idle");
    const vadScore = payload.vad_score === null || payload.vad_score === undefined ? null : Number(payload.vad_score);
    const speechScore = payload.speech_score === null || payload.speech_score === undefined ? null : Number(payload.speech_score);
    setBargeIn((current) => ({
      stage,
      lastVadScore: vadScore ?? current.lastVadScore,
      lastSpeechScore: speechScore ?? current.lastSpeechScore,
      candidateCount: current.candidateCount + (stage === "gate1_candidate" ? 1 : 0),
      rejectCount: current.rejectCount + (stage === "rejected" ? 1 : 0),
      interruptCount: current.interruptCount + (stage === "interrupt_confirmed" ? 1 : 0),
      lastUpdatedAt: Date.now(),
    }));
  }

  function scheduleReconnect() {
    if (reconnectTimerRef.current !== null) {
      return;
    }
    reconnectTimerRef.current = window.setTimeout(() => {
      reconnectTimerRef.current = null;
      void ensureSocketOpen().catch(() => null);
    }, 1500);
  }

  function attachSocketListeners(ws: WebSocket) {
    ws.onopen = () => {
      const sessionId = selectedSessionIdRef.current;
      setConnectionState("Ready");
      setMicError("");
      if (sessionId) {
        ws.send(JSON.stringify({ event: "session.start", metadata: { call_id: sessionId } }));
      }
    };
    ws.onclose = () => {
      if (socketRef.current === ws) {
        socketRef.current = null;
      }
      connectPromiseRef.current = null;
      if (!mountedRef.current) {
        return;
      }
      setConnectionState("Reconnecting...");
      scheduleReconnect();
    };
    ws.onerror = () => {
      if (!mountedRef.current) {
        return;
      }
      setConnectionState("Reconnecting...");
    };
    ws.onmessage = (event) => {
      const incoming = JSON.parse(event.data) as SocketEvent;
      if (selectedSessionIdRef.current && incoming.session_id !== selectedSessionIdRef.current) {
        return;
      }

      if (incoming.type === "session.state") {
        clearFinalizeSyncTimer();
        const state = String(incoming.payload.state ?? "LIVE");
        setSessions((current) => upsertSession(current, incoming.session_id, { state }));
        setSelectedSessionId((current) => current ?? incoming.session_id);
        return;
      }

      if (incoming.type === "playback.started") {
        clearFinalizeSyncTimer();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        clearPlaybackFallback(playbackToken);
        if (!acceptPlaybackToken(playbackToken)) {
          return;
        }
        resetTurnTracking();
        interactionModeRef.current = "speaking";
        setPipeline((current) => ({
          ...current,
          stage: "Playing reply",
        }));
        return;
      }

      if (incoming.type === "playback.finished") {
        clearFinalizeSyncTimer();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        clearPlaybackFallback(playbackToken);
        const route = String(incoming.payload.route ?? "");
        if (activePlaybackTokenRef.current !== playbackToken) {
          return;
        }
        resetPlaybackToken(playbackToken);
        interactionModeRef.current = "listening";
        utterancePendingRef.current = false;
        responseStartedAtRef.current = null;
        resetTurnTracking();
        if (pipeline.endpointDecision === "Handoff") {
          void finishSessionAfterHandoff();
          return;
        }
        setPipeline((current) => ({
          ...current,
          stage: "Listening",
        }));
        return;
      }

      if (incoming.type === "transcript.partial") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        const text = String(incoming.payload.text ?? "");
        lastTranscriptAtRef.current = performance.now();
        const sttPartialMs = turnStartedAtRef.current ? Math.round(performance.now() - turnStartedAtRef.current) : null;
        setPipeline((current) => ({
          ...current,
          stage: "Voice transcribing",
          sttPartialMs,
        }));
        updatePartialTranscript(text);
        return;
      }

      if (incoming.type === "transcript.final") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        const text = chooseCommittedTranscript(
          String(incoming.payload.text ?? "").trim(),
          partialTranscriptRef.current.trim()
        );
        const sttFinalMs = turnStartedAtRef.current ? Math.round(performance.now() - turnStartedAtRef.current) : null;
        responseStartedAtRef.current = performance.now();
        firstTokenSeenRef.current = false;
        activePlaybackTokenRef.current = null;
        localInterruptTriggeredRef.current = false;
        interactionModeRef.current = "processing";
        resetTurnTracking();
        setBargeIn((current) => ({ ...current, stage: "STT finalizing" }));
        setPipeline((current) => ({
          ...current,
          stage: "LLM review",
          endpointDecision: current.endpointDecision,
          sttFinalMs,
          firstTokenMs: null,
          totalMs: null,
          backendFirstTokenMs: null,
          backendTotalMs: null,
          ttsProvider: "-",
          ttsMode: "-",
        }));
        if (text) {
          setTurns((current) => [
            ...current,
            makeTurn("USER", "stt", text, {
              latencyMs: sttFinalMs,
              phaseLabel: endpointDecisionRef.current === "Waiting" ? "STT final" : endpointDecisionRef.current,
            }),
          ]);
        }
        return;
      }

      if (incoming.type === "barge_in.telemetry") {
        updateBargeInTelemetry(incoming.payload);
        const stage = String(incoming.payload.stage ?? "");
        if (stage === "collecting_post_interrupt") {
          setPipeline((current) => ({ ...current, stage: "Voice transcribing" }));
        } else if (stage === "rejected") {
          setPipeline((current) => ({ ...current, stage: "Interrupt rejected" }));
        } else if (stage === "gate1_candidate") {
          setPipeline((current) => ({ ...current, stage: "Gate 1 candidate" }));
        }
        return;
      }

      if (incoming.type === "llm.token") {
        clearFinalizeSyncTimer();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        if (playbackToken && !acceptPlaybackToken(playbackToken)) {
          return;
        }
        const token = String(incoming.payload.text ?? incoming.payload.token ?? "");
        if (!firstTokenSeenRef.current) {
          firstTokenSeenRef.current = true;
          const firstTokenMs = responseStartedAtRef.current ? Math.round(performance.now() - responseStartedAtRef.current) : null;
          setPipeline((current) => ({
            ...current,
            stage: "Generating answer",
            firstTokenMs,
          }));
        }
        setTurns((current) => appendStreamingAssistant(current, token));
        return;
      }

      if (incoming.type === "main.response") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        if (!acceptPlaybackToken(playbackToken)) {
          return;
        }
        const text = String(incoming.payload.text ?? "");
        const hasInlineAudio = typeof incoming.payload.audio_b64 === "string" && incoming.payload.audio_b64.length > 0;
        const delivery = hasInlineAudio ? "inline" : typeof incoming.payload.delivery === "string" ? incoming.payload.delivery : "inline";
        localInterruptTriggeredRef.current = false;
        const totalMs = responseStartedAtRef.current ? Math.round(performance.now() - responseStartedAtRef.current) : null;
        interactionModeRef.current = "speaking";
        if (delivery !== "webrtc") {
          void queueSpeechPlayback(incoming.payload, audioContextRef.current, {
            playbackToken,
            canPlay: () => !playbackToken || !invalidatedPlaybackTokensRef.current.has(playbackToken),
            onStart: () => sendPlaybackEvent("playback.started", playbackToken),
            onFinish: () => {
              sendPlaybackEvent("playback.finished", playbackToken);
              if (activePlaybackTokenRef.current !== playbackToken) {
                return;
              }
              resetPlaybackToken(playbackToken);
              interactionModeRef.current = "listening";
              utterancePendingRef.current = false;
              responseStartedAtRef.current = null;
              resetTurnTracking();
              setPipeline((current) => ({
                ...current,
                stage: "Listening",
              }));
            },
            registerBufferSource: (source) => {
              activeBufferSourceRef.current = source;
            },
            registerHtmlAudio: (audio) => {
              activeHtmlAudioRef.current = audio;
            },
          });
        } else {
          schedulePlaybackFallback(playbackToken, incoming.payload, () => {
            if (activePlaybackTokenRef.current !== playbackToken) {
              return;
            }
            resetPlaybackToken(playbackToken);
            interactionModeRef.current = "listening";
            utterancePendingRef.current = false;
            responseStartedAtRef.current = null;
            resetTurnTracking();
            setPipeline((current) => ({
              ...current,
              stage: "Listening",
            }));
          });
        }
        setPipeline((current) => ({
          ...current,
          stage: "Playing reply",
          endpointDecision: "Waiting",
          totalMs,
          backendFirstTokenMs: Number(incoming.payload.latency_ms ?? current.backendFirstTokenMs ?? 0),
          backendTotalMs: Number(incoming.payload.total_latency_ms ?? current.backendTotalMs ?? 0),
          ttsProvider: String(incoming.payload.provider ?? current.ttsProvider),
          ttsMode: hasInlineAudio ? "Inline audio" : delivery === "webrtc" ? "WebRTC audio" : "Browser fallback",
        }));
        setTurns((current) => finalizeAssistant(current, text, { latencyMs: totalMs, phaseLabel: "LLM + TTS" }));
        return;
      }

      if (incoming.type === "system.interrupt_candidate") {
        if (interactionModeRef.current === "speaking") {
          interactionModeRef.current = "interrupt_candidate";
          setPipeline((current) => ({
            ...current,
            stage: "Gate 1 candidate",
          }));
        }
        return;
      }

      if (incoming.type === "system.interrupt") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        if (playbackToken) {
          invalidatedPlaybackTokensRef.current.add(playbackToken);
        }
        clearPlaybackFallback(playbackToken);
        stopActivePlayback();
        resetPlaybackToken(playbackToken);
        localInterruptTriggeredRef.current = true;
        interactionModeRef.current = "listening";
        utterancePendingRef.current = false;
        setPipeline((current) => ({
          ...current,
          stage: "Your turn",
        }));
        scheduleInterruptIdlePrompt();
        return;
      }

      if (incoming.type === "handoff.triggered") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        if (!acceptPlaybackToken(playbackToken)) {
          return;
        }
        const hasInlineAudio = typeof incoming.payload.audio_b64 === "string" && incoming.payload.audio_b64.length > 0;
        const delivery = hasInlineAudio ? "inline" : typeof incoming.payload.delivery === "string" ? incoming.payload.delivery : "inline";
        localInterruptTriggeredRef.current = false;
        interactionModeRef.current = "speaking";
        utterancePendingRef.current = false;
        if (delivery !== "webrtc") {
          void queueSpeechPlayback(incoming.payload, audioContextRef.current, {
            playbackToken,
            canPlay: () => !playbackToken || !invalidatedPlaybackTokensRef.current.has(playbackToken),
            onStart: () => sendPlaybackEvent("playback.started", playbackToken),
            onFinish: () => {
              sendPlaybackEvent("playback.finished", playbackToken);
              resetPlaybackToken(playbackToken);
              void finishSessionAfterHandoff();
            },
            registerBufferSource: (source) => {
              activeBufferSourceRef.current = source;
            },
            registerHtmlAudio: (audio) => {
              activeHtmlAudioRef.current = audio;
            },
          });
        } else {
          schedulePlaybackFallback(playbackToken, incoming.payload, () => {
            resetPlaybackToken(playbackToken);
            void finishSessionAfterHandoff();
          });
        }
        setPipeline((current) => ({
          ...current,
          stage: "Handoff",
          endpointDecision: "Handoff",
          ttsProvider: String(incoming.payload.provider ?? current.ttsProvider),
          ttsMode: hasInlineAudio ? "Inline audio" : delivery === "webrtc" ? "WebRTC audio" : "Browser fallback",
        }));
        setTurns((current) => [
          ...current,
          makeTurn("HANDOFF", "handoff", String(incoming.payload.text ?? "Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın."), {
            phaseLabel: "Handoff",
          }),
        ]);
        setSessions((current) =>
          upsertSession(current, incoming.session_id, {
            state: "HANDOFF_TRIGGERED",
          })
        );
        return;
      }
    };
  }

  async function ensureSocketOpen() {
    const current = socketRef.current;
    if (current?.readyState === WebSocket.OPEN) {
      return current;
    }
    if (connectPromiseRef.current) {
      return connectPromiseRef.current;
    }

    setConnectionState("Reconnecting...");
    connectPromiseRef.current = new Promise<WebSocket>((resolve, reject) => {
      const ws = new WebSocket(`${WS_BASE}/ws/live-session`);
      socketRef.current = ws;
      attachSocketListeners(ws);

      const timeout = window.setTimeout(() => {
        if (socketRef.current === ws) {
          socketRef.current = null;
        }
        connectPromiseRef.current = null;
        try {
          ws.close();
        } catch {
          return;
        }
        reject(new Error("WebSocket connection timeout"));
      }, 4000);

      ws.addEventListener(
        "open",
        () => {
          window.clearTimeout(timeout);
          connectPromiseRef.current = null;
          resolve(ws);
        },
        { once: true }
      );
      ws.addEventListener(
        "error",
        () => {
          window.clearTimeout(timeout);
          connectPromiseRef.current = null;
          reject(new Error("WebSocket connection failed"));
        },
        { once: true }
      );
    });

    return connectPromiseRef.current;
  }

  useEffect(() => {
    mountedRef.current = true;
    void ensureSocketOpen().catch(() => null);

    return () => {
      mountedRef.current = false;
      stopMicrophoneCapture(false, "unmount").catch(() => null);
      clearPlaybackFallback();
      clearFinalizeSyncTimer();
      clearInterruptIdlePrompt();
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      connectPromiseRef.current = null;
      const current = socketRef.current;
      socketRef.current = null;
      if (current && current.readyState === WebSocket.OPEN) {
        current.close();
      } else if (current && current.readyState === WebSocket.CONNECTING) {
        current.onopen = () => current.close();
        current.onmessage = null;
        current.onerror = null;
        current.onclose = null;
      }
    };
  }, []);

  async function startSession() {
    let socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      try {
        socket = await ensureSocketOpen();
      } catch {
        setMicError("The live stream connection is not ready. Wait for the backend websocket connection.");
        return;
      }
    }
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setMicError("The live stream connection is not ready. Wait for the backend websocket connection.");
      return;
    }

    if (mediaStreamRef.current || peerConnectionRef.current) {
      await stopMicrophoneCapture(true, "start-new-session");
    }

    const sessionId =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? `sim_${crypto.randomUUID().slice(0, 8)}`
        : `sim_${Math.random().toString(16).slice(2, 10)}`;

    setSelectedSessionId(sessionId);
    selectedSessionIdRef.current = sessionId;
    setTurns([]);
    updatePartialTranscript("");
    turnStartedAtRef.current = null;
    responseStartedAtRef.current = null;
    lastTranscriptAtRef.current = 0;
    lastStableTranscriptAtRef.current = 0;
    lastPartialSignatureRef.current = "";
    lastWordGrowthAtRef.current = 0;
    lastWordSnapshotRef.current = "";
    setPipeline({ ...DEFAULT_PIPELINE, stage: "Listening" });
    setBargeIn(DEFAULT_BARGE_IN);
    utterancePendingRef.current = false;
    firstTokenSeenRef.current = false;
    interactionModeRef.current = "listening";
    activePlaybackTokenRef.current = null;
    invalidatedPlaybackTokensRef.current.clear();
    clearInterruptIdlePrompt();
    setSessions((current) =>
      upsertSession(current, sessionId, {
        state: "LIVE",
        started_at: new Date().toISOString(),
      })
    );
    socket.send(JSON.stringify({ event: "session.start", metadata: { call_id: sessionId } }));
    await ensureAudioContextReady().catch(() => null);
    await startMicrophoneCapture();
  }

  async function openSession(sessionId: string) {
    if (sessionId === selectedSessionId || loadingSessionId || micState === "recording") {
      return;
    }

    setLoadingSessionId(sessionId);
    try {
      const response = await fetch(`${API_BASE}/api/sessions/${sessionId}`, { cache: "no-store" });
      if (!response.ok) {
        throw new Error("Session detail request failed");
      }
      const detail = (await response.json()) as SessionDetail;
      setSelectedSessionId(sessionId);
      selectedSessionIdRef.current = sessionId;
      setTurns(detail.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, source_turn_id: turn.id, status: "final" })));
      updatePartialTranscript("");
      setPipeline(DEFAULT_PIPELINE);
      setBargeIn(DEFAULT_BARGE_IN);
    } catch {
      setMicError("Failed to load session history.");
    } finally {
      setLoadingSessionId(null);
    }
  }

  function finalizeCurrentUtterance(stage: string) {
    finalizeCurrentUtteranceWithText(stage, "");
  }

  function finalizeCurrentUtteranceWithText(stage: string, text: string) {
    const currentSocket = socketRef.current;
    const activeSessionId = selectedSessionIdRef.current;
    if (!currentSocket || currentSocket.readyState !== WebSocket.OPEN || !activeSessionId || utterancePendingRef.current) {
      return;
    }
    clearInterruptIdlePrompt();
    utterancePendingRef.current = true;
    interactionModeRef.current = "processing";
    responseStartedAtRef.current = performance.now();
    setPipeline((current) => ({
      ...current,
      stage,
    }));
    currentSocket.send(JSON.stringify({ event: "transcript.final", payload: { text } }));
    clearFinalizeSyncTimer();
    finalizeSyncTimerRef.current = window.setTimeout(() => {
      finalizeSyncTimerRef.current = null;
      void syncSessionDetail(activeSessionId);
    }, 4500);
  }

  function sendSessionEnd() {
    const currentSocket = socketRef.current;
    const activeSessionId = selectedSessionIdRef.current;
    if (!currentSocket || currentSocket.readyState !== WebSocket.OPEN || !activeSessionId) {
      return;
    }
    currentSocket.send(JSON.stringify({ event: "session.end" }));
  }

  async function finishSessionAfterHandoff() {
    await stopMicrophoneCapture(false, "handoff-finish");
    sendSessionEnd();
    utterancePendingRef.current = false;
    interactionModeRef.current = "listening";
    setMicState("idle");
    setPipeline((current) => ({
      ...current,
      stage: "Handoff completed",
      endpointDecision: "Handoff",
    }));
    setSessions((current) =>
      selectedSessionIdRef.current
        ? upsertSession(current, selectedSessionIdRef.current, {
            state: "HANDOFF_TRIGGERED",
          })
        : current
    );
  }

  async function startMicrophoneCapture() {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN || !selectedSessionIdRef.current) {
      return;
    }

    try {
      await ensureAudioContextReady();
      const sessionId = selectedSessionIdRef.current;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
        },
      });
      const [track] = stream.getAudioTracks();
      if (!track) {
        throw new Error("No microphone track was created");
      }
      setAudioProcessing(readTrackAudioSettings(track));

      const peerConnection = new RTCPeerConnection();
      peerConnectionRef.current = peerConnection;
      peerConnection.ontrack = (event) => {
        const [remoteStream] = event.streams;
        if (!remoteAudioRef.current || !remoteStream) {
          return;
        }
        remoteAudioRef.current.srcObject = remoteStream;
        remoteAudioRef.current.muted = true;
        void remoteAudioRef.current.play().catch(() => null);
      };
      peerConnection.addTrack(track, stream);

      const offer = await peerConnection.createOffer();
      await peerConnection.setLocalDescription(offer);
      await waitForIceGatheringComplete(peerConnection);
      const localDescription = peerConnection.localDescription;
      if (!localDescription || !sessionId) {
        throw new Error("RTC offer creation failed");
      }
      const answer = await createRtcAnswer(sessionId, {
        sdp: localDescription.sdp,
        type: localDescription.type,
      });
      await peerConnection.setRemoteDescription(answer as RTCSessionDescriptionInit);

      mediaStreamRef.current = stream;
      setMicError("");
      setMicState("recording");
    } catch (error) {
      await closePeerConnection();
      mediaStreamRef.current?.getTracks().forEach((currentTrack) => currentTrack.stop());
      mediaStreamRef.current = null;
      setMicState("error");
      setMicError(error instanceof Error ? error.message : "Microphone access failed");
    }
  }

  async function stopMicrophoneCapture(sendFinalization = true, reason = "unknown") {
    const socket = socketRef.current;
    const activeSessionId = selectedSessionIdRef.current;
    const hadActiveCapture = Boolean(mediaStreamRef.current || peerConnectionRef.current);

    if (typeof window !== "undefined") {
      console.info("[rtc] stopMicrophoneCapture", {
        reason,
        sendFinalization,
        hadActiveCapture,
        activeSessionId,
      });
    }

    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    await closePeerConnection();

    if (micState !== "error") {
      setMicState("idle");
    }
    clearInterruptIdlePrompt();
    utterancePendingRef.current = false;
    interactionModeRef.current = "listening";
    activePlaybackTokenRef.current = null;
    invalidatedPlaybackTokensRef.current.clear();
    turnStartedAtRef.current = null;
    responseStartedAtRef.current = null;
    lastTranscriptAtRef.current = 0;
    lastStableTranscriptAtRef.current = 0;
    lastPartialSignatureRef.current = "";
    lastWordGrowthAtRef.current = 0;
    lastWordSnapshotRef.current = "";
    updatePartialTranscript("");
    stopActivePlayback();
    playbackQueue = Promise.resolve();

    if (hadActiveCapture && sendFinalization && socket && socket.readyState === WebSocket.OPEN && activeSessionId) {
      socket.send(JSON.stringify({ event: "session.end" }));
    }
    if (hadActiveCapture && activeSessionId) {
      await closeRtcSession(activeSessionId).catch(() => null);
    }
  }

  return (
    <div className="w-full min-w-0 rounded-[2.25rem] border border-slate-300 bg-slate-100/90 p-6 shadow-sm sm:p-7">
      <audio ref={remoteAudioRef} autoPlay playsInline className="hidden" />
      <div className="flex justify-end">
        <Button
          type="button"
          variant="outline"
          className={`rounded-full px-4 py-2 text-sm font-medium ${
            isOnline
              ? "border-emerald-300 bg-emerald-100 text-emerald-900"
              : "border-red-300 bg-red-100 text-red-900"
          }`}
        >
          <span
            className={`mr-2 inline-block h-2.5 w-2.5 rounded-full ${
              isOnline ? "bg-emerald-500" : "bg-destructive"
            }`}
          />
          {isOnline ? "Online" : "Offline"}
        </Button>
      </div>

      <div className="mt-4 rounded-[2rem] border border-slate-300 bg-white p-6 shadow-sm transition sm:p-7">
        <div className="flex items-start gap-5">
          <div className="space-y-3">
            <div className="space-y-1.5">
              <h2 className="text-[2.7rem] font-semibold leading-none tracking-tight text-slate-950 sm:text-[3.35rem]">
                RTC Agent
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              {micState === "recording" ? (
                <Button className="rounded-[1.3rem] bg-destructive px-7 py-6 text-xl font-semibold text-white hover:bg-destructive/90" onClick={() => stopMicrophoneCapture(true, "user-end")}>
                  <HugeiconsIcon icon={StopLossOrderIcon} data-icon="inline-start" strokeWidth={1.8} />
                  End Call
                </Button>
              ) : (
                <Button className="rounded-[1.3rem] px-7 py-6 text-xl font-semibold" onClick={startSession}>
                  <HugeiconsIcon icon={AiVoiceIcon} data-icon="inline-start" strokeWidth={1.8} />
                  Start Call
                </Button>
              )}
            </div>
            {micError ? <p className="text-sm font-medium text-destructive">{micError}</p> : null}
          </div>
        </div>
      </div>

      <div className="mt-5 space-y-5">
        <PipelineRoadmap pipeline={pipeline} />

        <div className="grid gap-5 xl:grid-cols-[19.5rem_minmax(0,1fr)]">
          <div className="rounded-[2rem] border border-border/70 bg-background/65 p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-lg font-semibold text-foreground">Sessions</p>
                <p className="text-sm text-muted-foreground">Start a new call or open an older one.</p>
              </div>
              <Button className="rounded-full" onClick={startSession} disabled={micState === "recording"}>
                New Session
              </Button>
            </div>

            <ScrollArea className="mt-5 h-[38rem] pr-3">
              <div className="flex flex-col gap-3">
                {sessions.map((session) => (
                  <button
                    key={session.id}
                    type="button"
                    onClick={() => void openSession(session.id)}
                    disabled={micState === "recording"}
                    className={`rounded-[1.35rem] border px-5 py-4 text-left transition ${
                      session.id === selectedSessionId
                        ? "border-primary/40 bg-primary/10"
                        : "border-border/70 bg-card/75 hover:border-primary/20 hover:bg-background"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="truncate text-sm font-semibold text-foreground">
                        {sessionAliasMap.get(session.id) ?? "Session"}
                      </span>
                      <Badge variant="outline" className="rounded-full border-border/70 bg-background/70 px-2.5 py-1 text-[11px] uppercase tracking-[0.18em] text-foreground">
                        {session.state}
                      </Badge>
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">{formatSessionTime(session.started_at)}</p>
                    {loadingSessionId === session.id ? (
                      <p className="mt-2 text-xs font-medium text-primary">Loading...</p>
                    ) : null}
                  </button>
                ))}
              </div>
            </ScrollArea>
          </div>

          <div className="rounded-[2rem] border border-border/70 bg-background/65 p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-lg font-semibold text-foreground">Live chat</p>
                  <p className="text-sm text-muted-foreground">
                    Real-time customer and banking agent messages.
                    {chatHasMoreBelow ? " Scroll down for the latest replies." : chatHasOverflow ? " You can scroll to inspect the full thread." : ""}
                  </p>
                </div>
                <Badge variant="outline" className="rounded-full px-4 py-2 text-sm border-emerald-300/60 bg-emerald-100/70 text-emerald-900">
                  Active
                </Badge>
              </div>
            </div>

            <div ref={chatScrollAreaRef} className="relative">
              <ScrollArea className="h-[31rem] rounded-[1.75rem] border border-border/70 bg-card/75 px-4 py-4">
                <div className="flex flex-col gap-3.5">
                  {turns.length === 0 && !partialTranscript ? (
                    <div className="flex min-h-[18rem] items-center justify-center text-center text-2xl text-muted-foreground">
                      Messages will appear here when the live call starts.
                    </div>
                  ) : null}

                  {turns.map((turn) => (
                    <div key={turn.id} className={`flex ${messageAlign(turn.role)}`}>
                      <button
                        type="button"
                        onClick={() => {
                          if (turn.role === "ASSISTANT" || turn.role === "HANDOFF") {
                            openQuickReview(turn);
                          }
                        }}
                        className={`max-w-[78%] rounded-[1.6rem] px-4 py-3 text-left shadow-sm transition ${
                          turn.role === "ASSISTANT" || turn.role === "HANDOFF"
                            ? "cursor-pointer hover:-translate-y-0.5 hover:shadow-md"
                            : "cursor-default"
                        } ${bubbleTone(turn.role)}`}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <span className="text-sm font-semibold">{bubbleLabel(turn.role)}</span>
                          <div className="flex items-center gap-2">
                            {turn.latency_ms !== null && turn.latency_ms !== undefined ? (
                              <span className="rounded-full border border-current/15 px-2 py-1 text-[11px] font-medium opacity-70">
                                {turn.latency_ms.toFixed(0)} ms
                              </span>
                            ) : null}
                            {turn.phase_label ? (
                              <span className="rounded-full border border-current/15 px-2 py-1 text-[11px] font-medium opacity-70">
                                {turn.phase_label}
                              </span>
                            ) : null}
                            <span className="text-[11px] uppercase tracking-[0.24em] opacity-60">{turn.route ?? "n/a"}</span>
                            {turn.role === "ASSISTANT" || turn.role === "HANDOFF" ? (
                              <span className="rounded-full border border-current/15 px-2 py-1 text-[11px] font-medium opacity-70">
                                Review
                              </span>
                            ) : null}
                          </div>
                        </div>
                        <p className="mt-2 whitespace-pre-wrap text-[15px] leading-6">{turn.content}</p>
                      </button>
                    </div>
                  ))}

                  {partialTranscript ? (
                    <div className="flex justify-end">
                      <div className="max-w-[78%] rounded-[1.6rem] border border-primary/25 bg-primary/10 px-4 py-3 text-foreground shadow-sm">
                        <div className="flex items-center gap-2 text-sm font-semibold">
                          <HugeiconsIcon icon={AiChat02Icon} strokeWidth={1.8} />
                          Listening
                          {pipeline.sttPartialMs !== null ? (
                            <span className="rounded-full border border-current/15 px-2 py-1 text-[11px] font-medium opacity-70">
                              {pipeline.sttPartialMs.toFixed(0)} ms
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-2 whitespace-pre-wrap text-[15px] leading-6">{partialTranscript}</p>
                      </div>
                    </div>
                  ) : null}
                </div>
              </ScrollArea>

              {chatHasMoreAbove ? (
                <div className="pointer-events-none absolute inset-x-5 top-3 h-10 rounded-t-[1.25rem] bg-gradient-to-b from-background/95 via-background/50 to-transparent" />
              ) : null}

              {chatHasMoreBelow ? (
                <>
                  <div className="pointer-events-none absolute inset-x-5 bottom-3 h-16 rounded-b-[1.25rem] bg-gradient-to-t from-background via-background/85 to-transparent" />
                  <div className="pointer-events-none absolute inset-x-0 bottom-6 flex justify-center">
                    <button
                      type="button"
                      onClick={() => scrollChatToBottom()}
                      className="pointer-events-auto inline-flex items-center gap-2 rounded-full border border-primary/20 bg-background/95 px-4 py-2 text-sm font-medium text-foreground shadow-lg shadow-primary/10 transition hover:border-primary/35 hover:text-primary"
                    >
                      <span className="text-base leading-none animate-bounce">↓</span>
                      Latest messages below
                    </button>
                  </div>
                </>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      <Dialog
        open={quickReviewOpen}
        onOpenChange={(open) => {
          setQuickReviewOpen(open);
          if (!open) {
            setQuickReviewError("");
            setQuickReviewMessage("");
          }
        }}
      >
        <DialogContent className="w-[min(92vw,54rem)] gap-3 rounded-[1.5rem] border border-slate-300 bg-slate-100 p-4">
          <DialogHeader className="space-y-1">
            <DialogTitle className="text-base">Quick live review</DialogTitle>
          </DialogHeader>

          {quickReviewDraft ? (
            <div className="grid gap-3 md:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]">
              <div className="space-y-3">
                <div className="rounded-[1.2rem] border border-border/70 bg-card/85 p-3 shadow-sm">
                  <div className="text-xs font-semibold text-foreground">Prompt</div>
                  <p className="mt-1.5 text-xs leading-5 text-foreground">
                    {quickReviewDraft.prompt || "User prompt bulunamadi."}
                  </p>
                </div>

                <div className="rounded-[1.2rem] border border-border/70 bg-card/85 p-3 shadow-sm">
                  <div className="text-xs font-semibold text-foreground">Agent answer</div>
                  <p className="mt-1.5 text-xs leading-5 text-foreground">{quickReviewDraft.response}</p>
                </div>

                <div className="space-y-1.5">
                  <div className="text-xs font-semibold text-slate-950">Expected answer</div>
                  <Textarea
                    value={quickReviewDraft.chosenAnswer}
                    onChange={(event) => updateQuickReviewDraft("chosenAnswer", event.target.value)}
                    placeholder="Asil verilmesi gereken cevabi yaz"
                    className="min-h-[96px] border-slate-300 bg-white text-xs text-slate-950"
                  />
                </div>
              </div>

              <div className="space-y-3">
                <div className="space-y-2 rounded-[1.2rem] border border-slate-300 bg-white p-3">
                  <div className="text-xs font-semibold text-slate-950">Quick scoring</div>
                  <MiniRiskSlider label="Quality" value={quickReviewDraft.qualityScore} onChange={(value) => updateQuickReviewDraft("qualityScore", value)} />
                  <MiniRiskSlider label="Policy" value={quickReviewDraft.policyScore} onChange={(value) => updateQuickReviewDraft("policyScore", value)} />
                  <MiniRiskSlider label="Uncertainty" value={quickReviewDraft.uncertaintyScore} onChange={(value) => updateQuickReviewDraft("uncertaintyScore", value)} />
                </div>

                <div className="space-y-1.5">
                  <div className="text-xs font-semibold text-slate-950">Notes</div>
                  <Input
                    value={quickReviewDraft.notes}
                    onChange={(event) => updateQuickReviewDraft("notes", event.target.value)}
                    placeholder="Opsiyonel not"
                    className="h-9 border-slate-300 bg-white text-xs text-slate-950"
                  />
                </div>

                {(quickReviewError || quickReviewMessage) && (
                  <div className="flex flex-wrap gap-2">
                    {quickReviewError ? <Badge variant="destructive">{quickReviewError}</Badge> : null}
                    {quickReviewMessage ? (
                      <Badge variant="secondary" className="gap-2">
                        <HugeiconsIcon icon={CheckmarkCircle02Icon} strokeWidth={1.8} className="size-3.5" />
                        {quickReviewMessage}
                      </Badge>
                    ) : null}
                  </div>
                )}
              </div>
            </div>
          ) : null}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              className="border-slate-300 bg-white text-slate-900"
              onClick={() => {
                setQuickReviewOpen(false);
                setQuickReviewError("");
                setQuickReviewMessage("");
              }}
            >
              Close
            </Button>
            <Button type="button" className="bg-slate-950 text-white hover:bg-slate-800" onClick={() => void saveQuickReview()} disabled={isSavingQuickReview || !quickReviewDraft}>
              {isSavingQuickReview ? "Saving..." : "Save to review"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function queueSpeechPlayback(
  payload: Record<string, unknown>,
  audioContext: AudioContext | null,
  options: {
    playbackToken: string;
    canPlay: () => boolean;
    onStart: () => void;
    onFinish: () => void;
    registerBufferSource: (source: AudioBufferSourceNode | null) => void;
    registerHtmlAudio: (audio: HTMLAudioElement | null) => void;
  }
) {
  const text = String(payload.text ?? "").trim();
  const audioB64 = typeof payload.audio_b64 === "string" ? payload.audio_b64 : "";
  const contentType = typeof payload.content_type === "string" ? payload.content_type : "audio/wav";

  if (!text && !audioB64) {
    return Promise.resolve();
  }

  playbackQueue = playbackQueue
    .catch(() => undefined)
    .then(async () => {
      if (!options.canPlay()) {
        return;
      }
      options.onStart();
      if (audioB64) {
        try {
          await playBase64Audio(audioB64, contentType, audioContext, options.registerBufferSource, options.registerHtmlAudio);
          return;
        } catch {
          await speakText(text);
          return;
        }
      }
      await speakText(text);
    })
    .finally(() => {
      options.registerBufferSource(null);
      options.registerHtmlAudio(null);
      options.onFinish();
    });

  return playbackQueue;
}

function makeTurn(
  role: string,
  route: string,
  content: string,
  options?: {
    latencyMs?: number | null;
    phaseLabel?: string | null;
    status?: "partial" | "streaming" | "final";
  }
): LiveWorkspaceTurn {
  return {
    id: `${role}-${route}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
    role,
    route,
    content,
    created_at: new Date().toISOString(),
    status: options?.status ?? "final",
    latency_ms: options?.latencyMs ?? null,
    phase_label: options?.phaseLabel ?? null,
  };
}

function appendStreamingAssistant(turns: LiveWorkspaceTurn[], token: string): LiveWorkspaceTurn[] {
  const last = turns[turns.length - 1];
  if (last && last.role === "ASSISTANT" && last.status === "streaming") {
    return turns.map((turn, index) =>
      index === turns.length - 1 ? { ...turn, content: `${turn.content}${token}` } : turn
    );
  }
  return [
    ...turns,
    {
      id: `ASSISTANT-main-${Date.now()}`,
      role: "ASSISTANT",
      route: "main",
      content: token,
      created_at: new Date().toISOString(),
      status: "streaming",
      latency_ms: null,
      phase_label: "Streaming",
    },
  ];
}

function finalizeAssistant(
  turns: LiveWorkspaceTurn[],
  content: string,
  options?: {
    latencyMs?: number | null;
    phaseLabel?: string | null;
  }
): LiveWorkspaceTurn[] {
  const last = turns[turns.length - 1];
  if (last && last.role === "ASSISTANT" && last.status === "streaming") {
    return turns.map((turn, index) =>
      index === turns.length - 1
        ? {
            ...turn,
            content,
            status: "final",
            latency_ms: options?.latencyMs ?? turn.latency_ms ?? null,
            phase_label: options?.phaseLabel ?? turn.phase_label ?? null,
          }
        : turn
    );
  }
  return [...turns, makeTurn("ASSISTANT", "main", content, options)];
}

function upsertSession(current: SessionSummary[], sessionId: string, patch: Partial<SessionSummary>): SessionSummary[] {
  const existing = current.find((session) => session.id === sessionId);
  if (!existing) {
    return [
      {
        id: sessionId,
        state: "LIVE",
        started_at: new Date().toISOString(),
        ...patch,
      },
      ...current,
    ];
  }
  return current.map((session) => (session.id === sessionId ? { ...session, ...patch, id: sessionId } : session));
}

function bubbleLabel(role: string) {
  if (role === "USER") return "Customer";
  if (role === "ASSISTANT") return "Agent";
  if (role === "HANDOFF") return "Handoff";
  return role;
}

function bubbleTone(role: string) {
  if (role === "USER") return "border-primary/25 bg-primary text-primary-foreground";
  if (role === "ASSISTANT") return "border-border/70 bg-background text-foreground";
  if (role === "HANDOFF") return "border-destructive/30 bg-destructive/10 text-destructive";
  return "border-border/70 bg-card text-foreground";
}

function formatSessionLabel(sessionId: string) {
  return sessionId.length > 18 ? `${sessionId.slice(0, 18)}...` : sessionId;
}

function formatSessionTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function messageAlign(role: string) {
  if (role === "USER") return "justify-end";
  return "justify-start";
}

function findNearestUserPrompt(turns: LiveWorkspaceTurn[], turnId: string) {
  const selectedIndex = turns.findIndex((turn) => turn.id === turnId);
  if (selectedIndex < 0) {
    return "";
  }
  for (let index = selectedIndex - 1; index >= 0; index -= 1) {
    if (turns[index]?.role === "USER") {
      return turns[index].content;
    }
  }
  return "";
}

function MiniRiskSlider({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-medium text-slate-900">{label}</div>
        <Badge variant="outline" className="border-slate-300 bg-slate-100 text-slate-900">
          {value} / 3
        </Badge>
      </div>
      <input
        type="range"
        min={1}
        max={3}
        step={1}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className="h-3 w-full cursor-pointer appearance-none rounded-full border border-slate-300 bg-slate-200 accent-slate-900"
        aria-label={`${label} score`}
      />
    </div>
  );
}

function readTrackAudioSettings(track: MediaStreamTrack): AudioProcessingState {
  const settings = typeof track.getSettings === "function" ? track.getSettings() : {};
  const constraints = typeof track.getConstraints === "function" ? track.getConstraints() : {};

  const readBooleanValue = (key: "echoCancellation" | "noiseSuppression" | "autoGainControl") => {
    const settingValue = settings[key];
    if (typeof settingValue === "boolean") {
      return settingValue;
    }
    const constraintValue = constraints[key];
    if (typeof constraintValue === "boolean") {
      return constraintValue;
    }
    if (constraintValue && typeof constraintValue === "object" && "ideal" in constraintValue) {
      const idealValue = constraintValue.ideal;
      if (typeof idealValue === "boolean") {
        return idealValue;
      }
    }
    return null;
  };

  const readEchoCancellationMode = () => {
    const modeValue = (settings as MediaTrackSettings & { echoCancellationMode?: unknown }).echoCancellationMode;
    if (typeof modeValue === "string" && modeValue.trim().length > 0) {
      return modeValue;
    }
    const constraintValue = (constraints as MediaTrackConstraints & { echoCancellation?: unknown }).echoCancellation;
    if (constraintValue && typeof constraintValue === "object" && "ideal" in constraintValue) {
      const idealValue = (constraintValue as { ideal?: unknown }).ideal;
      if (typeof idealValue === "string" && idealValue.trim().length > 0) {
        return idealValue;
      }
    }
    return null;
  };

  return {
    echoCancellation: readBooleanValue("echoCancellation"),
    noiseSuppression: readBooleanValue("noiseSuppression"),
    autoGainControl: readBooleanValue("autoGainControl"),
    echoCancellationMode: readEchoCancellationMode(),
    sampleRate: typeof settings.sampleRate === "number" ? settings.sampleRate : null,
    channelCount: typeof settings.channelCount === "number" ? settings.channelCount : null,
  };
}

function shouldImmediateHandoffCommit(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return false;
  }
  const hasRepresentative = HANDOFF_FASTLANE_TERMS.some((term) => normalized.includes(term));
  const hasTransferVerb = normalized.includes("bag") || normalized.includes("aktar") || normalized.includes("devret");
  return hasRepresentative && hasTransferVerb;
}


function chooseCommittedTranscript(finalText: string, fallbackPartialText: string) {
  const normalizedFinal = normalizeForSpeech(finalText);
  const normalizedFallback = normalizeForSpeech(fallbackPartialText);

  if (!normalizedFinal) {
    return fallbackPartialText.trim();
  }
  if (!normalizedFallback || normalizedFinal === normalizedFallback) {
    return finalText.trim();
  }

  const finalWords = normalizedFinal.split(" ").filter(Boolean);
  const fallbackWords = normalizedFallback.split(" ").filter(Boolean);
  const finalIsShorterPrefix =
    fallbackWords.length > finalWords.length &&
    (normalizedFallback.startsWith(normalizedFinal) || normalizedFallback.includes(normalizedFinal));
  const wordGap = fallbackWords.length - finalWords.length;

  const finalLooksTruncated =
    (fallbackWords.length >= finalWords.length + 2 &&
      (normalizedFallback.includes(normalizedFinal) || normalizedFinal.includes(normalizedFallback))) ||
    (finalIsShorterPrefix && wordGap >= 1);

  const fallbackContainsIntentTerms =
    HANDOFF_FASTLANE_TERMS.some((term) => normalizedFallback.includes(term)) &&
    !HANDOFF_FASTLANE_TERMS.some((term) => normalizedFinal.includes(term));

  const finalLooksSuspiciouslyShort =
    finalWords.length <= 2 &&
    fallbackWords.length >= 4 &&
    (normalizedFallback.includes(normalizedFinal) || normalizedFinal.includes(normalizedFallback));

  return finalLooksTruncated || fallbackContainsIntentTerms || finalLooksSuspiciouslyShort
    ? fallbackPartialText.trim()
    : finalText.trim();
}

function normalizeForSpeech(text: string) {
  return text
    .toLocaleLowerCase("tr-TR")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function PipelineRoadmap({ pipeline }: { pipeline: PipelineState }) {
  const steps = getPipelineRoadmapSteps(pipeline);

  return (
    <div className="rounded-[1.75rem] border border-border/70 bg-background/65 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-base font-semibold text-foreground">Live pipeline</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge variant="outline" className="rounded-full border-border/70 bg-background/70 px-2.5 py-1 text-[11px] text-foreground">
            {pipeline.stage}
          </Badge>
          <Badge variant="outline" className="rounded-full border-border/70 bg-background/70 px-2.5 py-1 text-[11px] text-foreground">
            {pipeline.endpointDecision}
          </Badge>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto pb-1">
        <div className="flex min-w-[46rem] items-start gap-0">
          {steps.map((step, index) => (
            <div key={step.label} className="flex min-w-0 flex-1 items-start">
              <div className="min-w-0 flex-1">
                <div className="flex items-center">
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border text-xs font-semibold transition ${
                      step.state === "active"
                        ? "border-primary/60 bg-primary text-primary-foreground shadow-md shadow-primary/20"
                        : step.state === "complete"
                          ? "border-emerald-300/70 bg-emerald-100 text-emerald-900"
                          : "border-border/70 bg-background text-muted-foreground"
                    }`}
                  >
                    {index + 1}
                  </div>
                  {index < steps.length - 1 ? (
                    <div className="relative mx-2.5 h-px flex-1 overflow-hidden">
                      <div
                        className={`absolute inset-x-0 top-0 border-t-2 border-dotted ${
                          step.state === "complete" ? "border-emerald-400/80" : "border-border/80"
                        }`}
                      />
                      {step.state === "active" ? (
                        <div className="pipeline-roadmap-glow absolute inset-y-[-3px] left-0 w-16 rounded-full bg-gradient-to-r from-transparent via-primary/45 to-transparent" />
                      ) : null}
                    </div>
                  ) : null}
                </div>
                <div className="mt-2 pr-3">
                  <div className="flex items-center gap-2">
                    <p className="text-xs font-semibold uppercase text-foreground">{step.label}</p>
                    {step.state === "active" ? <span className="h-1.5 w-1.5 rounded-full bg-primary pipeline-roadmap-pulse" /> : null}
                  </div>
                  <div className="mt-1 inline-flex rounded-full border border-border/70 bg-card/80 px-2.5 py-0.5 text-[11px] font-medium text-foreground">
                    {step.metric}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function getPipelineRoadmapSteps(pipeline: PipelineState) {
  const currentIndex = getPipelineStageIndex(pipeline.stage);

  return [
    {
      label: "Listen",
      metric: pipeline.sttPartialMs === null ? "Waiting" : `${pipeline.sttPartialMs.toFixed(0)} ms partial`,
    },
    {
      label: "Finalize",
      metric: pipeline.sttFinalMs === null ? pipeline.endpointDecision : `${pipeline.sttFinalMs.toFixed(0)} ms final`,
    },
    {
      label: "Review",
      metric: pipeline.firstTokenMs !== null
        ? `${pipeline.firstTokenMs.toFixed(0)} ms first token`
        : "Waiting",
    },
    {
      label: "Reply",
      metric: pipeline.totalMs === null ? "Waiting" : `${pipeline.totalMs.toFixed(0)} ms total`,
    },
  ].map((step, index) => ({
    ...step,
    state: index < currentIndex ? "complete" : index === currentIndex ? "active" : "upcoming",
  }));
}

function getPipelineStageIndex(stage: string) {
  if (stage === "Idle" || stage === "Listening" || stage === "Your turn") {
    return 0;
  }
  if (stage === "Voice transcribing") {
    return 1;
  }
  if (stage === "LLM review" || stage === "Generating answer") {
    return 2;
  }
  if (stage === "Playing reply") {
    return 3;
  }
  return 0;
}

function downsampleBuffer(buffer: Float32Array, inputSampleRate: number, outputSampleRate: number) {
  if (outputSampleRate >= inputSampleRate) {
    return buffer;
  }

  const sampleRateRatio = inputSampleRate / outputSampleRate;
  const newLength = Math.round(buffer.length / sampleRateRatio);
  const result = new Float32Array(newLength);
  let offsetResult = 0;
  let offsetBuffer = 0;

  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * sampleRateRatio);
    let accum = 0;
    let count = 0;

    for (let index = offsetBuffer; index < nextOffsetBuffer && index < buffer.length; index += 1) {
      accum += buffer[index];
      count += 1;
    }

    result[offsetResult] = count > 0 ? accum / count : 0;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }

  return result;
}

function floatTo16BitPCM(buffer: Float32Array) {
  const output = new Int16Array(buffer.length);
  for (let index = 0; index < buffer.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, buffer[index]));
    output[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }
  return output;
}

async function playBase64Audio(
  audioB64: string,
  contentType: string,
  audioContext: AudioContext | null,
  registerBufferSource: (source: AudioBufferSourceNode | null) => void,
  registerHtmlAudio: (audio: HTMLAudioElement | null) => void
) {
  const binary = atob(audioB64);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  const blob = new Blob([bytes], { type: contentType });
  const url = URL.createObjectURL(blob);
  try {
    const audio = new Audio(url);
    audio.preload = "auto";
    audio.volume = 1;
    audio.playbackRate = 1;
    audio.setAttribute("playsinline", "true");
    registerHtmlAudio(audio);
    await audio.play();
    await new Promise<void>((resolve) => {
      audio.onended = () => resolve();
      audio.onerror = () => resolve();
    });
    return;
  } catch {
    if (audioContext && audioContext.state !== "closed") {
      await audioContext.resume();
      const audioBuffer = await audioContext.decodeAudioData(bytes.buffer.slice(0));
      const source = audioContext.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(audioContext.destination);
      registerBufferSource(source);
      await new Promise<void>((resolve) => {
        source.onended = () => resolve();
        source.start(0);
      });
      registerBufferSource(null);
      return;
    }
  } finally {
    registerHtmlAudio(null);
    URL.revokeObjectURL(url);
  }
}

async function speakText(text: string) {
  if (!text || typeof window === "undefined" || !("speechSynthesis" in window)) {
    return;
  }
  window.speechSynthesis.cancel();
  await new Promise<void>((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "tr-TR";
    utterance.rate = 0.94;
    utterance.onend = () => resolve();
    utterance.onerror = () => resolve();
    window.speechSynthesis.speak(utterance);
  });
}
