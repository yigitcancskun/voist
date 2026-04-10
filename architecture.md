# Architecture

## Overview

voist is a monorepo for a real-time voice AI system with three connected responsibilities:

- live RTC conversation handling
- decision review and evaluation workflows
- export and dataset preparation from approved cases

The repository is split into:

- `apps/api`: FastAPI backend, WebSocket live session ingest, RTC orchestration, persistence, evaluation, export
- `apps/web`: Next.js operator console for live monitoring, review, evaluation, and exports

## Monorepo Structure

Root-level files manage workspace and local development:

- `package.json`: frontend-oriented workspace scripts via `pnpm`
- `pnpm-workspace.yaml`: workspace definition
- `docker-compose.yml`: local PostgreSQL startup
- `Makefile`: local convenience commands

The backend is Python-based and managed from `apps/api/pyproject.toml`.
The frontend is a Next.js app managed from `apps/web/package.json`.

## Backend Architecture

### Entry Point

The API starts in `apps/api/src/main.py`.

During FastAPI lifespan startup it:

- loads settings
- builds the service container
- initializes the database
- ensures the vector store is ready

During shutdown it:

- closes RTC sessions
- disposes the SQLAlchemy engine

### Configuration

Configuration lives in `apps/api/src/core/config.py` and is loaded from `.env`.

Important runtime areas:

- PostgreSQL connection
- OpenAI model and embedding settings
- Provider STT/TTS integration settings
- Qdrant vector store settings
- VAD, barge-in, and speech segmentation thresholds
- local storage paths for audio and models

### Dependency Container

`apps/api/src/core/container.py` wires the application services together in a `ServiceContainer`.

Main services:

- `stt_adapter`: Provider STT or passthrough fallback
- `tts_service`: Provider TTS or simulator fallback
- `llm_service`: response generation
- `audio_storage`: persists WAV assets
- `vector_store`: Qdrant indexing and retrieval support
- `retrieval_service`: fetches prompt context
- `handoff_service`: evaluates escalation risk
- `barge_in`: detects user interruption while agent is speaking
- `speech_segmenter`: segments incoming audio into utterances
- `live_session`: manages per-session ingest state
- `rtc_service`: handles WebRTC answer and playback transport
- `orchestrator`: coordinates transcript, retrieval, LLM, TTS, persistence, and handoff

## Live Conversation Flow

### WebSocket Contract

Live ingest happens through `apps/api/src/api/websocket.py` at `/ws/live-session`.

Inbound events:

- `session.start`
- `audio.chunk`
- `transcript.partial`
- `transcript.final`
- `playback.started`
- `playback.finished`
- `session.end`

Event schemas are defined in `apps/api/src/schemas/session.py`.

### Live Session Service

`apps/api/src/services/live_session.py` is the stateful runtime layer for active sessions.

Responsibilities:

- create and initialize session buffers
- collect raw and filtered audio chunks
- run barge-in checks while audio arrives
- segment speech into completed utterances
- emit partial transcript events
- finalize transcripts with STT fallback from audio buffers
- suppress duplicate final transcripts
- reset playback and speech state at the right boundaries
- finalize pending speech when a session ends

This service keeps in-memory maps keyed by session id for:

- audio buffers
- partial transcript text
- transcript timing
- duplicate suppression signatures

### Session Orchestration

`apps/api/src/services/session_orchestrator.py` is the main decision and response pipeline.

When a final user transcript arrives:

1. it publishes the final transcript event
2. it stores a `CallTurn` for the user
3. it evaluates handoff risk before main generation
4. it fetches retrieval context with a strict timeout budget
5. it streams LLM tokens to the client
6. it synthesizes TTS output
7. it sends playback through inline audio or WebRTC
8. it stores assistant output and decision artifacts

It also:

- tracks active response/playback tokens
- supports interrupting current playback
- falls back safely on retrieval or model failures
- persists reviewable `DecisionCase` records
- indexes turns into the vector store asynchronously

## Persistence Model

### Core Call Data

`apps/api/src/models/call.py` defines the live conversation entities:

- `CallSession`: top-level session, state, timestamps, latency fields, system-error counters
- `CallTurn`: individual user or assistant turns
- `SystemEvent`: operational or error events attached to a session

### Review and Dataset Data

`apps/api/src/models/decision.py` defines the review/evaluation/export layer:

- `DecisionCase`: reviewable case tied to a user turn and optional response turn
- `DecisionAssessment`: stored decision reasoning and risk metadata
- `ExportBatch`: generated export unit
- `ExportBatchItem`: mapping from export to included cases
- `EvaluationRun`: replay/evaluation summary
- `EvaluationRunItem`: per-case evaluation outcome

This structure lets the system capture live calls first, then turn them into labeled and exportable data products later.

## REST API Surface

`apps/api/src/api/routes.py` exposes the non-WebSocket API.

Main groups:

- sessions: recent sessions and per-session detail
- review cases: list and patch decision cases
- export batches: list batches and create SFT exports
- evaluations: list runs and create replay evaluations
- audio assets: download persisted audio
- RTC signaling: offer, ICE candidate, and hangup endpoints

This means the backend supports both real-time operation and post-call operator workflows.

## Frontend Architecture

### Application Shell

The frontend uses Next.js App Router.

`apps/web/app/layout.tsx` provides:

- shared metadata
- top navigation
- tooltip provider
- shared page container

### Main Routes

The app is organized around operational workspaces:

- `apps/web/app/rtc/page.tsx`: live monitoring and active RTC session surface
- `apps/web/app/review/page.tsx`: review workspace for decision cases
- `apps/web/app/evaluation/page.tsx`: replay evaluation workspace
- `apps/web/app/exports/page.tsx`: export management workspace

Each route server-loads its initial data from the backend using helpers in `apps/web/lib/api.ts`.

### Live Operator Console

The most complex client component is `apps/web/components/dashboard/live-monitor-console.tsx`.

It combines:

- live session list and selection
- transcript rendering
- microphone capture
- browser audio context control
- `RTCPeerConnection` setup
- websocket event handling
- playback tracking
- barge-in telemetry
- pipeline latency and status indicators

This is effectively the browser-side control room for the live backend pipeline.

## Data and Runtime Dependencies

The system depends on several runtime layers working together:

- PostgreSQL for primary persistence
- Qdrant for vector retrieval and turn indexing
- OpenAI for response generation
- optional Provider APIs for STT and TTS
- local audio/model storage under `data/`
- browser microphone and WebRTC support on the frontend

There are also runtime artifacts checked into the repo path, especially under `data/audio`, which appear to contain stored session audio outputs.

## Testing

Backend tests live in `apps/api/tests`.

Covered areas include:

- live session handling
- orchestrator behavior
- handoff logic
- barge-in logic
- audio storage
- export routes
- review routes
- evaluation routes
- speech segmentation
- Turkish text handling

The backend has the stronger automated test surface in the current repository snapshot.

## Architectural Summary

At a high level, the system is designed as a pipeline:

1. browser captures live audio and sends session events
2. backend segments speech and finalizes transcripts
3. orchestrator evaluates risk and generates a response
4. TTS output is delivered back to the operator/browser
5. turns, audio, and decisions are persisted
6. operators later review, evaluate, and export approved cases

This makes the project both a live voice agent system and a quality-control data production platform.
