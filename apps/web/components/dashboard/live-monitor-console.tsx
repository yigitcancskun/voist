"use client";

import { useEffect, useRef, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiChat02Icon,
  AiVoiceIcon,
  StopLossOrderIcon,
} from "@hugeicons/core-free-icons";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { closeRtcSession, createRtcAnswer } from "@/lib/api";
import type { LiveWorkspaceTurn, SessionDetail, SessionSummary, SocketEvent } from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://localhost:8000";
const SILENCE_ENDPOINT_MS = 420;
const TRANSCRIPT_SETTLE_MS = 140;
const PARTIAL_STABILITY_COMMIT_MS = 380;
const MAX_WAIT_AFTER_LAST_SPEECH_MS = 900;
const EARLY_COMMIT_SETTLE_MS = 120;
const EARLY_COMMIT_STABILITY_MS = 220;
const NO_WORD_GROWTH_COMMIT_MS = 1500;
const INTERRUPT_IDLE_PROMPT_MS = 2800;
const INTERRUPT_IDLE_PROMPT_TEXT = "Evet, sizi dinliyorum.";
const MIN_AUTO_COMMIT_MS = 1200;
const BROWSER_STT_ENABLED = false;
const INTERRUPT_PHRASES = [
  "dur",
  "hayir",
  "hayır",
  "bir dakika",
  "temsilciye bagla",
  "temsilciye bağla",
  "temsilciye baglan",
  "temsilciye bağlan",
  "ustune bagla",
  "üstüne bağla",
  "canliya bagla",
  "canlıya bağla",
  "temsilci istiyorum",
  "musteri temsilcisine bagla",
  "müşteri temsilcisine bağla",
  "musteri temsilcisine baglan",
  "müşteri temsilcisine bağlan",
  "beni temsilciye aktar",
  "beni canliya aktar",
  "operatore bagla",
  "operatöre bağla",
  "yanlis",
  "yanlış",
];
const EARLY_COMMIT_PHRASES = [
  ...INTERRUPT_PHRASES,
];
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
  prefixMs: number | null;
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

type BrowserSpeechRecognitionResult = {
  isFinal: boolean;
  0: {
    transcript: string;
  };
};

type BrowserSpeechRecognitionEvent = {
  resultIndex: number;
  results: ArrayLike<BrowserSpeechRecognitionResult>;
};

type BrowserSpeechRecognitionErrorEvent = {
  error: string;
};

type BrowserSpeechRecognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((event: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((event: BrowserSpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type BrowserSpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

declare global {
  interface Window {
    SpeechRecognition?: BrowserSpeechRecognitionConstructor;
    webkitSpeechRecognition?: BrowserSpeechRecognitionConstructor;
  }
}

const DEFAULT_PIPELINE: PipelineState = {
  stage: "Idle",
  endpointDecision: "Waiting",
  turnStartedAt: null,
  sttPartialMs: null,
  sttFinalMs: null,
  prefixMs: null,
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
    initialDetail?.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, status: "final" })) ?? []
  );
  const [partialTranscript, setPartialTranscript] = useState("");
  const [pipeline, setPipeline] = useState<PipelineState>(DEFAULT_PIPELINE);
  const [bargeIn, setBargeIn] = useState<BargeInTelemetry>(DEFAULT_BARGE_IN);
  const [audioProcessing, setAudioProcessing] = useState<AudioProcessingState>(DEFAULT_AUDIO_PROCESSING);
  const [connectionState, setConnectionState] = useState<"Ready" | "Reconnecting...">("Reconnecting...");
  const [micState, setMicState] = useState<"idle" | "recording" | "error">("idle");
  const [micError, setMicError] = useState("");
  const [loadingSessionId, setLoadingSessionId] = useState<string | null>(null);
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
  const speechRecognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const speechRecognitionActiveRef = useRef(false);
  const audioContextRef = useRef<AudioContext | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const remoteAudioRef = useRef<HTMLAudioElement | null>(null);
  const peerConnectionRef = useRef<RTCPeerConnection | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const monitorGainRef = useRef<GainNode | null>(null);
  const sourceNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const speechActiveRef = useRef(false);
  const lastSpeechAtRef = useRef(0);
  const utterancePendingRef = useRef(false);
  const firstTokenSeenRef = useRef(false);
  const interactionModeRef = useRef<"listening" | "processing" | "speaking" | "interrupt_candidate">("listening");
  const activePlaybackTokenRef = useRef<string | null>(null);
  const invalidatedPlaybackTokensRef = useRef<Set<string>>(new Set());
  const activeBufferSourceRef = useRef<AudioBufferSourceNode | null>(null);
  const activeHtmlAudioRef = useRef<HTMLAudioElement | null>(null);
  const activeReferenceTimersRef = useRef<Map<string, number[]>>(new Map());
  const playbackFallbackTimersRef = useRef<Map<string, number>>(new Map());
  const localInterruptTriggeredRef = useRef(false);
  const interruptIdleTimerRef = useRef<number | null>(null);
  const stabilityCommitTimerRef = useRef<number | null>(null);
  const silenceCommitTimerRef = useRef<number | null>(null);
  const hardCommitTimerRef = useRef<number | null>(null);
  const endpointTimerSignatureRef = useRef("");
  const finalizeSyncTimerRef = useRef<number | null>(null);

  const isOnline = connectionState === "Ready";
  const liveStatusLabel = getLiveStatusLabel(micState, pipeline.stage);
  const liveStatusLatency = getLiveStatusLatency(pipeline);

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

  function stopPlaybackReferenceStream(playbackToken?: string | null) {
    if (!playbackToken) {
      for (const timers of activeReferenceTimersRef.current.values()) {
        timers.forEach((timer) => window.clearTimeout(timer));
      }
      activeReferenceTimersRef.current.clear();
      return;
    }
    const timers = activeReferenceTimersRef.current.get(playbackToken) ?? [];
    timers.forEach((timer) => window.clearTimeout(timer));
    activeReferenceTimersRef.current.delete(playbackToken);
  }

  async function startPlaybackReferenceStream(playbackToken: string, audioB64: string) {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN || !playbackToken || !audioB64) {
      return;
    }

    stopPlaybackReferenceStream(playbackToken);
    const pcm16 = await decodePlaybackReferencePcm(audioB64, audioContextRef.current);
    if (!pcm16.length) {
      return;
    }

    const chunkSamples = 1024;
    const timers: number[] = [];
    for (let offset = 0; offset < pcm16.length; offset += chunkSamples) {
      const chunk = pcm16.slice(offset, offset + chunkSamples);
      const timer = window.setTimeout(() => {
        const liveSocket = socketRef.current;
        if (!liveSocket || liveSocket.readyState !== WebSocket.OPEN) {
          return;
        }
        liveSocket.send(
          JSON.stringify({
            event: "playback.reference",
            payload: {
              playback_token: playbackToken,
              timestamp_ms: Date.now(),
              data: arrayBufferToBase64(chunk.buffer),
            },
          })
        );
      }, Math.round((offset / 16000) * 1000));
      timers.push(timer);
    }
    activeReferenceTimersRef.current.set(playbackToken, timers);
  }

  function stopActivePlayback() {
    stopPlaybackReferenceStream();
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

  function clearInterruptIdlePrompt() {
    if (interruptIdleTimerRef.current !== null) {
      window.clearTimeout(interruptIdleTimerRef.current);
      interruptIdleTimerRef.current = null;
    }
  }

  function clearEndpointTimers() {
    if (stabilityCommitTimerRef.current !== null) {
      window.clearTimeout(stabilityCommitTimerRef.current);
      stabilityCommitTimerRef.current = null;
    }
    if (silenceCommitTimerRef.current !== null) {
      window.clearTimeout(silenceCommitTimerRef.current);
      silenceCommitTimerRef.current = null;
    }
    if (hardCommitTimerRef.current !== null) {
      window.clearTimeout(hardCommitTimerRef.current);
      hardCommitTimerRef.current = null;
    }
    endpointTimerSignatureRef.current = "";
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
      setTurns(detail.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, status: "final" })));
      updatePartialTranscript("");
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

  function scheduleEndpointTimers(text: string) {
    const normalizedText = text.trim();
    if (!normalizedText || utterancePendingRef.current) {
      clearEndpointTimers();
      return;
    }

    const activeSignature = normalizeForSpeech(normalizedText);
    if (
      endpointTimerSignatureRef.current === activeSignature &&
      (stabilityCommitTimerRef.current !== null ||
        silenceCommitTimerRef.current !== null ||
        hardCommitTimerRef.current !== null)
    ) {
      return;
    }

    clearEndpointTimers();
    endpointTimerSignatureRef.current = activeSignature;
    const stabilityDelay = getStabilityCommitMs(normalizedText);
    const silenceDelay = getSilenceCommitMs(normalizedText);
    const noWordGrowthDelay = getNoWordGrowthCommitMs(normalizedText);

    stabilityCommitTimerRef.current = window.setTimeout(() => {
      stabilityCommitTimerRef.current = null;
      if (
        utterancePendingRef.current ||
        interactionModeRef.current === "speaking" ||
        interactionModeRef.current === "interrupt_candidate" ||
        normalizeForSpeech(partialTranscriptRef.current) !== activeSignature ||
        normalizeForSpeech(lastPartialSignatureRef.current) !== activeSignature
      ) {
        return;
      }
      commitCurrentUtterance(
        "LLM review",
        partialTranscriptRef.current.trim(),
        getStabilityCommitLabel(partialTranscriptRef.current)
      );
    }, stabilityDelay);

    silenceCommitTimerRef.current = window.setTimeout(() => {
      silenceCommitTimerRef.current = null;
      if (
        utterancePendingRef.current ||
        interactionModeRef.current === "speaking" ||
        interactionModeRef.current === "interrupt_candidate" ||
        normalizeForSpeech(partialTranscriptRef.current) !== activeSignature
      ) {
        return;
      }
      commitCurrentUtterance(
        "LLM review",
        partialTranscriptRef.current.trim(),
        getSilenceCommitLabel(partialTranscriptRef.current)
      );
    }, silenceDelay + TRANSCRIPT_SETTLE_MS);

    hardCommitTimerRef.current = window.setTimeout(() => {
      hardCommitTimerRef.current = null;
      if (
        utterancePendingRef.current ||
        interactionModeRef.current === "speaking" ||
        interactionModeRef.current === "interrupt_candidate"
      ) {
        return;
      }
      const currentText = partialTranscriptRef.current.trim();
      if (!currentText) {
        return;
      }
      if ((performance.now() - lastWordGrowthAtRef.current) >= noWordGrowthDelay) {
        commitCurrentUtterance("LLM review", currentText, getNoWordGrowthCommitLabel(currentText));
      }
    }, noWordGrowthDelay);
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

  function requestPlaybackInterrupt(transcriptPreview: string) {
    const playbackToken = activePlaybackTokenRef.current;
    if (!playbackToken) {
      return;
    }
    clearInterruptIdlePrompt();
    localInterruptTriggeredRef.current = true;
    invalidatedPlaybackTokensRef.current.add(playbackToken);
    stopActivePlayback();
    const socket = socketRef.current;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(
        JSON.stringify({
          event: "playback.interrupt",
          payload: {
            playback_token: playbackToken,
            transcript_preview: transcriptPreview,
          },
        })
      );
    }
    resetPlaybackToken(playbackToken);
    clearPlaybackFallback(playbackToken);
    utterancePendingRef.current = false;
    interactionModeRef.current = "listening";
    setPipeline((current) => ({
      ...current,
      stage: "Your turn",
    }));
    scheduleInterruptIdlePrompt();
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
      rejectCount: current.rejectCount + (stage === "gate2_rejected" ? 1 : 0),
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
        if (route === "prefix") {
          interactionModeRef.current = "processing";
          setPipeline((current) => ({
            ...current,
            stage: firstTokenSeenRef.current ? "Generating answer" : "LLM review",
          }));
          return;
        }
        resetPlaybackToken(playbackToken);
        interactionModeRef.current = "listening";
        utterancePendingRef.current = false;
        speechActiveRef.current = false;
        responseStartedAtRef.current = null;
        updatePartialTranscript("");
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
        setBargeIn((current) => ({ ...current, stage: "STT finalizing" }));
        setPipeline((current) => ({
          ...current,
          stage: "LLM review",
          endpointDecision: current.endpointDecision,
          sttFinalMs,
          prefixMs: null,
          firstTokenMs: null,
          totalMs: null,
          backendFirstTokenMs: null,
          backendTotalMs: null,
          ttsProvider: "-",
          ttsMode: "-",
        }));
        updatePartialTranscript("");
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

      if (incoming.type === "prefix.response") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        stopBrowserTranscription();
        const playbackToken = String(incoming.payload.playback_token ?? "");
        if (!acceptPlaybackToken(playbackToken)) {
          return;
        }
        const hasInlineAudio = typeof incoming.payload.audio_b64 === "string" && incoming.payload.audio_b64.length > 0;
        const delivery = hasInlineAudio ? "inline" : typeof incoming.payload.delivery === "string" ? incoming.payload.delivery : "inline";
        localInterruptTriggeredRef.current = false;
        interactionModeRef.current = "speaking";
        if (delivery !== "webrtc") {
          void queueSpeechPlayback(incoming.payload, audioContextRef.current, {
            playbackToken,
            canPlay: () => !playbackToken || !invalidatedPlaybackTokensRef.current.has(playbackToken),
            onStart: () => sendPlaybackEvent("playback.started", playbackToken),
            onFinish: () => {
              sendPlaybackEvent("playback.finished", playbackToken);
              if (activePlaybackTokenRef.current === playbackToken) {
                interactionModeRef.current = "processing";
              }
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
            if (activePlaybackTokenRef.current === playbackToken) {
              interactionModeRef.current = "processing";
            }
          });
        }
        const prefixMs = responseStartedAtRef.current ? Math.round(performance.now() - responseStartedAtRef.current) : null;
        setPipeline((current) => ({
          ...current,
          stage: "Playing reply",
          endpointDecision: "Waiting",
          prefixMs,
          ttsProvider: String(incoming.payload.provider ?? current.ttsProvider),
          ttsMode: hasInlineAudio ? "Inline audio" : delivery === "webrtc" ? "WebRTC audio" : "Browser fallback",
        }));
        setTurns((current) => [
          ...current,
          makeTurn("PREFIX", "prefix", String(incoming.payload.text ?? ""), {
            latencyMs: prefixMs,
            phaseLabel: "Prefix",
          }),
        ]);
        return;
      }

      if (incoming.type === "barge_in.telemetry") {
        updateBargeInTelemetry(incoming.payload);
        const stage = String(incoming.payload.stage ?? "");
        if (stage === "gate2_check") {
          setPipeline((current) => ({ ...current, stage: "Gate 2 evaluating" }));
        } else if (stage === "gate2_rejected") {
          setPipeline((current) => ({ ...current, stage: "Gate 2 rejected" }));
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
        stopBrowserTranscription();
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
              speechActiveRef.current = false;
              responseStartedAtRef.current = null;
              updatePartialTranscript("");
              setPipeline((current) => ({
                ...current,
                stage: "Listening",
              }));
              if (BROWSER_STT_ENABLED) {
                startBrowserTranscription();
              }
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
            speechActiveRef.current = false;
            responseStartedAtRef.current = null;
            updatePartialTranscript("");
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
        if (BROWSER_STT_ENABLED) {
          startBrowserTranscription();
        }
        return;
      }

      if (incoming.type === "handoff.triggered") {
        clearFinalizeSyncTimer();
        clearInterruptIdlePrompt();
        stopBrowserTranscription();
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
      stopMicrophoneCapture(false).catch(() => null);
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
    setPipeline({ ...DEFAULT_PIPELINE, stage: "Listening" });
    setBargeIn(DEFAULT_BARGE_IN);
    utterancePendingRef.current = false;
    speechActiveRef.current = false;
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
      setTurns(detail.turns.map((turn, index) => ({ ...turn, id: `${turn.created_at}-${index}`, status: "final" })));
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

  function canAutoCommitTranscript(text: string) {
    const normalized = normalizeForSpeech(text);
    if (!normalized) {
      return false;
    }
    if (shouldImmediateHandoffCommit(normalized) || shouldTriggerSpeechInterrupt(normalized)) {
      return true;
    }
    const elapsed = turnStartedAtRef.current ? performance.now() - turnStartedAtRef.current : 0;
    const words = normalized.split(" ").filter(Boolean);
    if (elapsed >= MIN_AUTO_COMMIT_MS) {
      return true;
    }
    return elapsed >= 900 && words.length >= 5;
  }

  function finalizeCurrentUtteranceWithText(stage: string, text: string) {
    const currentSocket = socketRef.current;
    const activeSessionId = selectedSessionIdRef.current;
    if (!currentSocket || currentSocket.readyState !== WebSocket.OPEN || !activeSessionId || utterancePendingRef.current) {
      return;
    }
    clearInterruptIdlePrompt();
    clearEndpointTimers();
    speechActiveRef.current = false;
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

  function commitCurrentUtterance(stage: string, text: string, endpointDecision: string) {
    if (!canAutoCommitTranscript(text)) {
      return;
    }
    setPipeline((current) => ({
      ...current,
      endpointDecision,
    }));
    finalizeCurrentUtteranceWithText(stage, text);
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
    await stopMicrophoneCapture(false);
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

  function startBrowserTranscription() {
    if (!BROWSER_STT_ENABLED) {
      return;
    }
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognition || speechRecognitionActiveRef.current || !mediaStreamRef.current) {
      return;
    }

    const recognition = speechRecognitionRef.current ?? new Recognition();
    speechRecognitionRef.current = recognition;
    recognition.lang = "tr-TR";
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;
    recognition.onresult = (event) => {
      let aggregateInterimText = "";
      let aggregateFinalText = "";

      for (let index = 0; index < event.results.length; index += 1) {
        const result = event.results[index];
        const transcript = result?.[0]?.transcript?.trim() ?? "";
        if (!transcript) {
          continue;
        }
        if (result.isFinal) {
          aggregateFinalText += `${transcript} `;
        } else {
          aggregateInterimText += `${transcript} `;
        }
      }

      const partialText = `${aggregateFinalText}${aggregateInterimText}`.trim();
      if (partialText) {
        const speakingMode = interactionModeRef.current === "speaking" || interactionModeRef.current === "interrupt_candidate";
        if (!turnStartedAtRef.current) {
          turnStartedAtRef.current = performance.now();
        }
        const now = performance.now();
        lastTranscriptAtRef.current = now;
        const normalizedPartial = normalizeForSpeech(partialText);
        if (partialText !== lastPartialSignatureRef.current) {
          lastPartialSignatureRef.current = partialText;
          lastStableTranscriptAtRef.current = now;
        }
        if (didWordGrowthOccur(lastWordSnapshotRef.current, normalizedPartial)) {
          lastWordSnapshotRef.current = normalizedPartial;
          lastWordGrowthAtRef.current = now;
        }
        const strongInterrupt = shouldTriggerSpeechInterrupt(partialText);
        if (speakingMode && !localInterruptTriggeredRef.current) {
          if (!strongInterrupt) {
            updatePartialTranscript("");
            setPipeline((current) => ({
              ...current,
              stage: "Waiting for user interrupt",
            }));
            return;
          }
          requestPlaybackInterrupt(partialText);
        }
        clearInterruptIdlePrompt();
        const sttPartialMs = turnStartedAtRef.current ? Math.round(performance.now() - turnStartedAtRef.current) : null;
        setPipeline((current) => ({
          ...current,
          stage: "Voice transcribing",
          sttPartialMs,
        }));
        updatePartialTranscript(partialText);
        scheduleEndpointTimers(partialText);

        if (!speakingMode && !utterancePendingRef.current && shouldImmediateHandoffCommit(partialText)) {
          commitCurrentUtterance("LLM review", partialText, "Immediate handoff intent");
          return;
        }

        if (
          !speakingMode &&
          !utterancePendingRef.current &&
          shouldEarlyCommitTranscript(partialText) &&
          (performance.now() - lastStableTranscriptAtRef.current) > EARLY_COMMIT_STABILITY_MS &&
          (performance.now() - lastTranscriptAtRef.current) > EARLY_COMMIT_SETTLE_MS
        ) {
          commitCurrentUtterance("LLM review", partialText, "Intent commit");
          return;
        }
      }

      if (aggregateFinalText.trim()) {
        const committedText = chooseCommittedTranscript(
          aggregateFinalText.trim(),
          partialTranscriptRef.current.trim() || partialText
        );
        if (interactionModeRef.current === "speaking" || interactionModeRef.current === "interrupt_candidate") {
          requestPlaybackInterrupt(committedText);
        }
        clearInterruptIdlePrompt();
        const sttFinalMs = turnStartedAtRef.current ? Math.round(performance.now() - turnStartedAtRef.current) : null;
        lastPartialSignatureRef.current = "";
        lastStableTranscriptAtRef.current = 0;
        lastWordSnapshotRef.current = "";
        lastWordGrowthAtRef.current = 0;
        clearEndpointTimers();
        setPipeline((current) => ({
          ...current,
          stage: "LLM review",
          sttFinalMs,
        }));
        if (!utterancePendingRef.current) {
          commitCurrentUtterance("LLM review", committedText, "Browser final");
        }
      }
    };
    recognition.onerror = (event) => {
      speechRecognitionActiveRef.current = false;
      if (event.error !== "aborted" && event.error !== "no-speech") {
        setMicError(`Browser STT error: ${event.error}`);
      }
    };
    recognition.onend = () => {
      speechRecognitionActiveRef.current = false;
      if (mediaStreamRef.current) {
        window.setTimeout(() => {
          startBrowserTranscription();
        }, 120);
      }
    };

    try {
      recognition.start();
      speechRecognitionActiveRef.current = true;
    } catch {
      speechRecognitionActiveRef.current = false;
    }
  }

  function stopBrowserTranscription() {
    if (!BROWSER_STT_ENABLED) {
      return;
    }
    if (!speechRecognitionRef.current) {
      return;
    }
    speechRecognitionActiveRef.current = false;
    try {
      speechRecognitionRef.current.stop();
    } catch {
      return;
    }
  }

  async function startMicrophoneCapture() {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN || !selectedSessionIdRef.current) {
      return;
    }

    try {
      await stopMicrophoneCapture(false);
      const sessionId = selectedSessionIdRef.current;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      const [track] = stream.getAudioTracks();
      if (!track) {
        throw new Error("No microphone track was created");
      }
      await applyPreferredTrackConstraints(track);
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

      const audioContext = new AudioContext();
      const source = audioContext.createMediaStreamSource(stream);
      const processor = audioContext.createScriptProcessor(4096, 1, 1);
      const monitorGain = audioContext.createGain();
      monitorGain.gain.value = 0;
      await audioContext.resume();

      processor.onaudioprocess = (event) => {
        const speakingMode =
          interactionModeRef.current === "speaking" || interactionModeRef.current === "interrupt_candidate";
        if (speakingMode) {
          return;
        }
        const input = event.inputBuffer.getChannelData(0);
        const rms = calculateRms(input);
        const now = performance.now();
        const partialText = partialTranscriptRef.current.trim();
        const silenceCommitMs = getSilenceCommitMs(partialText);
        const stabilityCommitMs = getStabilityCommitMs(partialText);
        if (rms > 0.018) {
          if (!speechActiveRef.current) {
            turnStartedAtRef.current = now;
            responseStartedAtRef.current = null;
            lastTranscriptAtRef.current = 0;
            lastWordGrowthAtRef.current = now;
            lastWordSnapshotRef.current = "";
            setPipeline({
              ...DEFAULT_PIPELINE,
              stage: "Listening",
              turnStartedAt: now,
            });
          }
          speechActiveRef.current = true;
          lastSpeechAtRef.current = now;
        } else if (
          speechActiveRef.current &&
          !utterancePendingRef.current &&
          interactionModeRef.current !== "speaking" &&
          interactionModeRef.current !== "interrupt_candidate" &&
          partialText &&
          (now - lastSpeechAtRef.current) > silenceCommitMs &&
          (now - lastTranscriptAtRef.current) > TRANSCRIPT_SETTLE_MS
        ) {
          commitCurrentUtterance("LLM review", partialText, getSilenceCommitLabel(partialText));
        } else if (
          !utterancePendingRef.current &&
          interactionModeRef.current !== "speaking" &&
          interactionModeRef.current !== "interrupt_candidate" &&
          partialText &&
          lastStableTranscriptAtRef.current > 0 &&
          (now - lastStableTranscriptAtRef.current) > stabilityCommitMs
        ) {
          commitCurrentUtterance("LLM review", partialText, getStabilityCommitLabel(partialText));
        } else if (
          speechActiveRef.current &&
          !utterancePendingRef.current &&
          interactionModeRef.current !== "speaking" &&
          interactionModeRef.current !== "interrupt_candidate" &&
          (now - lastSpeechAtRef.current) > MAX_WAIT_AFTER_LAST_SPEECH_MS
        ) {
          setPipeline((current) => ({
            ...current,
            endpointDecision: "Silence timeout",
          }));
          finalizeCurrentUtterance("Voice transcribing");
        }
      };

      source.connect(processor);
      processor.connect(monitorGain);
      monitorGain.connect(audioContext.destination);

      mediaStreamRef.current = stream;
      audioContextRef.current = audioContext;
      sourceNodeRef.current = source;
      processorRef.current = processor;
      monitorGainRef.current = monitorGain;
      setMicError("");
      setMicState("recording");
      if (BROWSER_STT_ENABLED) {
        startBrowserTranscription();
      }
    } catch (error) {
      await closePeerConnection();
      mediaStreamRef.current?.getTracks().forEach((currentTrack) => currentTrack.stop());
      mediaStreamRef.current = null;
      if (audioContextRef.current) {
        await audioContextRef.current.close();
        audioContextRef.current = null;
      }
      processorRef.current = null;
      sourceNodeRef.current = null;
      monitorGainRef.current = null;
      setMicState("error");
      setMicError(error instanceof Error ? error.message : "Microphone access failed");
    }
  }

  async function stopMicrophoneCapture(sendFinalization = true) {
    const socket = socketRef.current;
    const activeSessionId = selectedSessionIdRef.current;

    processorRef.current?.disconnect();
    sourceNodeRef.current?.disconnect();
    monitorGainRef.current?.disconnect();
    processorRef.current = null;
    sourceNodeRef.current = null;
    monitorGainRef.current = null;

    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    stopBrowserTranscription();

    if (audioContextRef.current) {
      await audioContextRef.current.close();
      audioContextRef.current = null;
    }
    await closePeerConnection();

    if (micState !== "error") {
      setMicState("idle");
    }
    clearInterruptIdlePrompt();
    clearEndpointTimers();
    speechActiveRef.current = false;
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

    if (sendFinalization && socket && socket.readyState === WebSocket.OPEN && activeSessionId) {
      utterancePendingRef.current = true;
      socket.send(JSON.stringify({ event: "transcript.final", payload: { text: "" } }));
      socket.send(JSON.stringify({ event: "session.end" }));
    }
    if (activeSessionId) {
      await closeRtcSession(activeSessionId).catch(() => null);
    }
  }

  return (
    <div className="rounded-[2.25rem] border border-border/70 bg-card/80 p-6 shadow-sm backdrop-blur sm:p-7">
      <audio ref={remoteAudioRef} autoPlay playsInline className="hidden" />
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-[2rem] font-semibold tracking-tight text-foreground sm:text-[2.2rem]">RTC</h1>
        </div>
        <Button
          type="button"
          variant="outline"
          className={`rounded-full px-4 py-2 text-sm font-medium ${
            isOnline
              ? "border-emerald-300/70 bg-emerald-100/70 text-emerald-900"
              : "border-destructive/40 bg-destructive/10 text-destructive"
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

      <div className="mt-5 rounded-[2rem] border border-border/70 bg-background/70 p-6 shadow-sm transition sm:p-7">
        <div className="flex items-start gap-5">
          <div className="space-y-3">
            <div className="space-y-1.5">
              <h2 className="text-[2.7rem] font-semibold leading-none tracking-tight text-foreground sm:text-[3.35rem]">
                Interrupt the agent in real time
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              {micState === "recording" ? (
                <Button className="rounded-[1.3rem] bg-destructive px-7 py-6 text-xl font-semibold text-white hover:bg-destructive/90" onClick={() => stopMicrophoneCapture(true)}>
                  <HugeiconsIcon icon={StopLossOrderIcon} data-icon="inline-start" strokeWidth={1.8} />
                  End Call
                </Button>
              ) : (
                <Button className="rounded-[1.3rem] px-7 py-6 text-xl font-semibold" onClick={startSession}>
                  <HugeiconsIcon icon={AiVoiceIcon} data-icon="inline-start" strokeWidth={1.8} />
                  Start Call
                </Button>
              )}
              <Badge variant="outline" className="rounded-full border-border/70 bg-background/80 px-3.5 py-1.5 text-sm font-medium text-foreground">
                {liveStatusLabel}
                {liveStatusLatency !== null ? ` · ${liveStatusLatency.toFixed(0)} ms` : ""}
              </Badge>
            </div>
            {micError ? <p className="text-sm font-medium text-destructive">{micError}</p> : null}
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-5">
          <PipelineRoadmap pipeline={pipeline} />

          <div className="grid gap-5 xl:grid-cols-[17rem_minmax(0,1fr)]">
            <div className="rounded-[2rem] border border-border/70 bg-background/65 p-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-lg font-semibold text-foreground">Sessions</p>
                  <p className="text-sm text-muted-foreground">Start a new call or open an older one.</p>
                </div>
                <Button className="rounded-full" onClick={startSession} disabled={micState === "recording"}>
                  New Session
                </Button>
              </div>

              <ScrollArea className="mt-4 h-[38rem] pr-2">
                <div className="flex flex-col gap-3">
                  {sessions.map((session) => (
                    <button
                      key={session.id}
                      type="button"
                      onClick={() => void openSession(session.id)}
                      disabled={micState === "recording"}
                      className={`rounded-[1.35rem] border p-4 text-left transition ${
                        session.id === selectedSessionId
                          ? "border-primary/40 bg-primary/10"
                          : "border-border/70 bg-card/75 hover:border-primary/20 hover:bg-background"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3">
                        <span className="truncate text-sm font-semibold text-foreground">{formatSessionLabel(session.id)}</span>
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

            <div className="rounded-[2rem] border border-border/70 bg-background/65 p-5">
              <div className="mb-4 flex items-center justify-between gap-3">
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
                        <div className={`max-w-[78%] rounded-[1.6rem] px-4 py-3 shadow-sm ${bubbleTone(turn.role)}`}>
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
                            </div>
                          </div>
                          <p className="mt-2 whitespace-pre-wrap text-[15px] leading-6">{turn.content}</p>
                        </div>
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

        <div className="space-y-3.5">
          <div className="rounded-[1.75rem] border border-border/70 bg-card/75 p-4 shadow-sm">
            <div className="rounded-[1.25rem] border border-border/70 bg-background/70 p-4">
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-foreground">Barge-in telemetry</p>
                <Badge variant="outline" className="rounded-full border-border/70 bg-card px-3 py-1 text-xs text-foreground">
                  {formatBargeInStage(bargeIn.stage)}
                </Badge>
              </div>
              <div className="mt-3 grid gap-3">
                <RiskRow label="Gate 1 candidates" value={bargeIn.candidateCount} />
                <RiskRow label="Gate 2 rejects" value={bargeIn.rejectCount} />
                <RiskRow label="Interrupt confirms" value={bargeIn.interruptCount} />
                <RiskRow label="Last VAD score" value={bargeIn.lastVadScore} />
                <RiskRow label="Last speech score" value={bargeIn.lastSpeechScore} />
              </div>
            </div>

            <div className="mt-5 rounded-[1.25rem] border border-border/70 bg-background/70 p-4">
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-foreground">Audio processing</p>
                <Badge variant="outline" className="rounded-full border-border/70 bg-card px-3 py-1 text-xs text-foreground">
                  {micState === "recording" ? "Active" : "Idle"}
                </Badge>
              </div>
              <div className="mt-3 grid gap-3">
                <RiskTextRow label="AEC" value={formatToggleValue(audioProcessing.echoCancellation)} />
                <RiskTextRow label="AEC mode" value={audioProcessing.echoCancellationMode ?? "Unavailable"} />
                <RiskTextRow label="Noise suppression" value={formatToggleValue(audioProcessing.noiseSuppression)} />
                <RiskTextRow label="Auto gain control" value={formatToggleValue(audioProcessing.autoGainControl)} />
                <RiskTextRow label="Sample rate" value={audioProcessing.sampleRate === null ? "Waiting" : `${audioProcessing.sampleRate} Hz`} />
                <RiskTextRow label="Channels" value={audioProcessing.channelCount === null ? "Waiting" : String(audioProcessing.channelCount)} />
              </div>
            </div>
          </div>
        </div>
      </div>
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
  if (role === "PREFIX") return "Prefix";
  if (role === "HANDOFF") return "Handoff";
  return role;
}

function bubbleTone(role: string) {
  if (role === "USER") return "border-primary/25 bg-primary text-primary-foreground";
  if (role === "ASSISTANT") return "border-border/70 bg-background text-foreground";
  if (role === "PREFIX") return "border-border/70 bg-muted/60 text-foreground";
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

function getLiveStatusLabel(micState: "idle" | "recording" | "error", stage: string) {
  if (micState === "error") {
    return "Microphone error";
  }
  if (micState !== "recording") {
    return "Call idle";
  }
  if (stage === "Voice transcribing") {
    return "Voice transcribing";
  }
  if (stage === "LLM review" || stage === "Generating answer") {
    return "LLM review";
  }
  if (stage === "Playing reply") {
    return "Playing TTS reply";
  }
  if (stage === "Handoff" || stage === "Handoff completed") {
    return "Handoff";
  }
  if (stage === "Listening") {
    return "Listening to customer";
  }
  return stage;
}

function getLiveStatusLatency(pipeline: PipelineState) {
  if (pipeline.stage === "Voice transcribing") {
    return pipeline.sttFinalMs ?? pipeline.sttPartialMs;
  }
  if (pipeline.stage === "LLM review" || pipeline.stage === "Generating answer") {
    return pipeline.firstTokenMs ?? pipeline.prefixMs ?? pipeline.sttFinalMs;
  }
  if (pipeline.stage === "Playing reply") {
    return pipeline.totalMs ?? pipeline.prefixMs;
  }
  return null;
}

function formatBargeInStage(stage: string) {
  if (stage === "gate1_candidate") return "Gate 1 active";
  if (stage === "gate2_check") return "Gate 2 evaluating";
  if (stage === "gate2_rejected") return "Gate 2 rejected";
  if (stage === "interrupt_confirmed") return "Interrupt confirmed";
  if (stage === "STT finalizing") return "STT finalizing";
  if (!stage || stage === "Idle") return "Idle";
  return stage;
}

async function applyPreferredTrackConstraints(track: MediaStreamTrack) {
  if (typeof track.applyConstraints !== "function") {
    return;
  }
  const capabilities = typeof track.getCapabilities === "function" ? track.getCapabilities() : {};
  const supportedModes = "echoCancellationMode" in capabilities ? (capabilities as Record<string, unknown>).echoCancellationMode : undefined;
  const allSupported = Array.isArray(supportedModes) && supportedModes.includes("all");

  try {
    if (allSupported) {
      await track.applyConstraints({
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        // @ts-expect-error experimental browser field
        echoCancellationMode: "all",
      });
      return;
    }
    await track.applyConstraints({
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    });
  } catch {}
}

function readTrackAudioSettings(track: MediaStreamTrack): AudioProcessingState {
  const settings = typeof track.getSettings === "function" ? track.getSettings() : {};
  return {
    echoCancellation: coerceBooleanSetting(settings.echoCancellation),
    noiseSuppression: coerceBooleanSetting(settings.noiseSuppression),
    autoGainControl: coerceBooleanSetting(settings.autoGainControl),
    echoCancellationMode: typeof (settings as Record<string, unknown>).echoCancellationMode === "string"
      ? String((settings as Record<string, unknown>).echoCancellationMode)
      : null,
    sampleRate: typeof settings.sampleRate === "number" ? settings.sampleRate : null,
    channelCount: typeof settings.channelCount === "number" ? settings.channelCount : null,
  };
}

function coerceBooleanSetting(value: unknown) {
  return typeof value === "boolean" ? value : null;
}

function formatToggleValue(value: boolean | null) {
  if (value === null) {
    return "Unavailable";
  }
  return value ? "On" : "Off";
}

function shouldTriggerSpeechInterrupt(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return false;
  }
  if (INTERRUPT_PHRASES.some((phrase) => normalized.includes(phrase))) {
    return true;
  }
  const words = normalized.split(" ").filter(Boolean);
  return words.length >= 2 || normalized.length >= 10;
}

function shouldEarlyCommitTranscript(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return false;
  }
  return EARLY_COMMIT_PHRASES.some((phrase) => normalized.includes(phrase));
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

function getSilenceCommitMs(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return SILENCE_ENDPOINT_MS;
  }
  const words = normalized.split(" ").filter(Boolean);
  if (shouldEarlyCommitTranscript(normalized)) {
    return 700;
  }
  if (words.length <= 4) {
    return 900;
  }
  if (words.length >= 10) {
    return 700;
  }
  return 760;
}

function getStabilityCommitMs(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return PARTIAL_STABILITY_COMMIT_MS;
  }
  const words = normalized.split(" ").filter(Boolean);
  if (shouldEarlyCommitTranscript(normalized)) {
    return 800;
  }
  if (words.length <= 4) {
    return 1100;
  }
  if (words.length >= 10) {
    return 900;
  }
  return 950;
}

function getNoWordGrowthCommitMs(text: string) {
  const normalized = normalizeForSpeech(text);
  if (!normalized) {
    return NO_WORD_GROWTH_COMMIT_MS;
  }
  if (shouldEarlyCommitTranscript(normalized)) {
    return 1000;
  }
  const words = normalized.split(" ").filter(Boolean);
  if (words.length <= 4) {
    return 1600;
  }
  if (words.length >= 10) {
    return 1800;
  }
  return 1500;
}

function getSilenceCommitLabel(text: string) {
  return shouldEarlyCommitTranscript(text) ? "Silence + intent commit" : "Silence commit";
}

function getStabilityCommitLabel(text: string) {
  return shouldEarlyCommitTranscript(text) ? "Intent + stable partial" : "Stable partial commit";
}

function getNoWordGrowthCommitLabel(text: string) {
  return shouldEarlyCommitTranscript(text) ? "Intent + no new words" : "No new words commit";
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

function didWordGrowthOccur(previous: string, current: string) {
  if (!current) {
    return false;
  }
  if (!previous) {
    return true;
  }
  const previousWords = previous.split(" ").filter(Boolean);
  const currentWords = current.split(" ").filter(Boolean);
  if (currentWords.length > previousWords.length) {
    return true;
  }
  return current !== previous;
}

function normalizeForSpeech(text: string) {
  return text
    .toLocaleLowerCase("tr-TR")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function RiskRow({ label, value, suffix = "" }: { label: string; value: number | null; suffix?: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-border/70 bg-background/70 px-3 py-2">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-sm font-semibold text-foreground">
        {value === null ? "Waiting" : `${value.toFixed(1)}${suffix}`}
      </span>
    </div>
  );
}

function RiskTextRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-border/70 bg-background/70 px-3 py-2">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-sm font-semibold text-foreground">{value}</span>
    </div>
  );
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
        : pipeline.prefixMs !== null
          ? `${pipeline.prefixMs.toFixed(0)} ms prefix`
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

async function decodePlaybackReferencePcm(audioB64: string, audioContext: AudioContext | null) {
  if (typeof window === "undefined" || !audioB64) {
    return new Int16Array();
  }

  const binary = atob(audioB64);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }

  const context = audioContext ?? new AudioContext();
  const shouldClose = audioContext === null;
  try {
    await context.resume();
    const audioBuffer = await context.decodeAudioData(bytes.buffer.slice(0));
    const channelData = audioBuffer.getChannelData(0);
    return floatTo16BitPCM(downsampleBuffer(channelData, audioBuffer.sampleRate, 16000));
  } finally {
    if (shouldClose) {
      await context.close();
    }
  }
}

function arrayBufferToBase64(buffer: ArrayBuffer) {
  let binary = "";
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000;

  for (let index = 0; index < bytes.length; index += chunkSize) {
    const chunk = bytes.subarray(index, index + chunkSize);
    binary += String.fromCharCode(...chunk);
  }

  return btoa(binary);
}

function calculateRms(buffer: Float32Array) {
  let sum = 0;
  for (let index = 0; index < buffer.length; index += 1) {
    sum += buffer[index] * buffer[index];
  }
  return Math.sqrt(sum / buffer.length);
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
