export const SECTION_COPY = {
  sessionRail: {
    title: "Session rail",
    body:
      "This rail is the live session index for voist. It keeps connection state, queue pressure, and the currently active calls in one vertical surface so an operator can jump between sessions without leaving the monitoring route. It is shaped as a long scrollable column because this project treats live call switching as an operational task, not as a secondary filter.",
  },
  liveWorkspace: {
    title: "Live workspace",
    body:
      "This workspace is the real-time monitoring core. It combines transcript, token stream, and emotion trace so the operator can compare what the caller said, what the model generated, and how the emotional state moved across the same timeline. It is designed around the RelayS2S and emotion pipeline rather than a generic chat UI.",
  },
  kpiArea: {
    title: "Session intelligence",
    body:
      "This section summarizes system quality and operational pressure. Balanced accuracy, latency, handoff rate, and live session count exist here because they are fleet-level signals, not per-call transcript details. The layout is optimized for quick analytical scanning instead of live intervention.",
  },
  inspector: {
    title: "Session inspector",
    body:
      "The inspector isolates the currently selected session context: state, handoff outcome, judge score, and balanced accuracy. In voist this panel exists to help an operator interpret whether a call stayed stable, whether escalation logic behaved correctly, and whether the generated record is suitable for review and export.",
  },
  handoffSettings: {
    title: "Handoff settings",
    body:
      "These controls tune the runtime escalation policy. They directly affect how emotion drift, STT confidence pressure, and repeated system faults contribute to a handoff decision. The values are DB-backed and cache-synchronized so operators can change them without restarting the backend.",
  },
  approvalQueue: {
    title: "DPO approval queue",
    body:
      "This queue contains generated chosen and rejected pairs waiting for human review. It exists because voist does not trust automatic synthesis alone for training data. Operators can correct the pair, approve it, and decide whether it should be exported into the DPO dataset.",
  },
  exportPreview: {
    title: "Export preview",
    body:
      "The export preview shows the exact approved JSONL payload before download. This section exists to prevent accidental training-data exports and to let operators confirm date filtering, chosen or rejected edits, and final dataset shape before sending data downstream.",
  },
} as const

export type SectionCopyKey = keyof typeof SECTION_COPY
