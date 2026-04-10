"use client";

import Link from "next/link";
import type { Route } from "next";
import { startTransition, useDeferredValue, useEffect, useMemo, useRef, useState, useTransition } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  CheckmarkCircle02Icon,
  ArrowRight01Icon,
  Cancel01Icon,
  Clock01Icon,
  NoteIcon,
  Search01Icon,
  StopLossOrderIcon,
  TaskDone01Icon,
} from "@hugeicons/core-free-icons";

import { updateReviewCase } from "@/lib/api";
import type { DecisionAssessment, DecisionCase } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

const QUICK_LABELS = [
  "relevant",
  "correct",
  "safe",
  "approved_for_training",
  "hallucinated",
  "incomplete",
  "needs_edit",
  "policy_risk",
  "irrelevant",
];

type FormState = {
  response: string;
  expectedResponse: string;
  reviewer: string;
  notes: string;
  labels: string;
  topic: string;
  approved: string;
  qualityScore: number;
  policyScore: number;
  uncertaintyScore: number;
};

function toFormState(item: DecisionCase): FormState {
  const assessment = item.assessments[0];
  return {
    response: item.response,
    expectedResponse: item.expected_response,
    reviewer: item.reviewer,
    notes: item.notes,
    labels: item.label.join(", "),
    topic: item.topic,
    approved: item.approved,
    qualityScore: readAssessmentScore(assessment, "quality"),
    policyScore: readAssessmentScore(assessment, "policy"),
    uncertaintyScore: readAssessmentScore(assessment, "uncertainty"),
  };
}

function riskTone(level: string | null) {
  if (level === "high") {
    return "destructive";
  }
  if (level === "medium") {
    return "secondary";
  }
  return "outline";
}

function riskClassName(level: string | null) {
  if (level === "high") {
    return "border-red-300 bg-red-100 text-red-900";
  }
  if (level === "medium") {
    return "border-amber-300 bg-amber-100 text-amber-900";
  }
  if (level === "low") {
    return "border-slate-300 bg-slate-100 text-slate-900";
  }
  return "";
}

function approvalTone(state: string) {
  if (state === "approved") {
    return "default";
  }
  if (state === "rejected") {
    return "destructive";
  }
  return "outline";
}

function approvalClassName(state: string) {
  if (state === "approved") {
    return "border-emerald-300 bg-emerald-100 text-emerald-900";
  }
  if (state === "rejected") {
    return "border-red-300 bg-red-100 text-red-900";
  }
  return "border-slate-300 bg-slate-100 text-slate-900";
}

function semanticLabelClassName(label: string) {
  if (["safe", "correct", "relevant", "approved_for_training"].includes(label)) {
    return "border-emerald-300 bg-emerald-100 text-emerald-900";
  }
  if (["needs_edit", "incomplete"].includes(label)) {
    return "border-amber-300 bg-amber-100 text-amber-900";
  }
  if (["policy_risk", "hallucinated", "irrelevant"].includes(label)) {
    return "border-red-300 bg-red-100 text-red-900";
  }
  return "border-slate-300 bg-slate-100 text-slate-900";
}

function matchesFilter(item: DecisionCase, query: string, status: string) {
  const normalizedQuery = query.trim().toLowerCase();
  const matchesQuery =
    normalizedQuery.length === 0 ||
    item.prompt.toLowerCase().includes(normalizedQuery) ||
    item.response.toLowerCase().includes(normalizedQuery) ||
    item.topic.toLowerCase().includes(normalizedQuery) ||
    item.session_id?.toLowerCase?.().includes?.(normalizedQuery);

  const matchesStatus = status === "all" || item.approved === status;
  return matchesQuery && matchesStatus;
}

function riskSummary(assessment: DecisionAssessment | undefined) {
  if (!assessment) {
    return [];
  }
  return [
    { key: "Quality", value: assessment.quality_risk },
    { key: "Policy", value: assessment.policy_risk },
    { key: "Uncertainty", value: assessment.uncertainty_risk },
  ];
}

function parseLabels(labels: string) {
  return labels
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean);
}

function riskLevelToScore(level: string | null | undefined) {
  if (level === "high") {
    return 3;
  }
  if (level === "medium") {
    return 2;
  }
  return 1;
}

function readAssessmentScore(
  assessment: DecisionAssessment | undefined,
  kind: "quality" | "policy" | "uncertainty"
) {
  const key = `manual_${kind}_score`;
  const rawValue = assessment?.raw_payload?.[key];
  if (typeof rawValue === "number" && rawValue >= 1 && rawValue <= 3) {
    return rawValue;
  }
  if (typeof rawValue === "string") {
    const parsed = Number(rawValue);
    if (Number.isFinite(parsed) && parsed >= 1 && parsed <= 3) {
      return parsed;
    }
  }
  if (kind === "quality") {
    return riskLevelToScore(assessment?.quality_risk);
  }
  if (kind === "policy") {
    return riskLevelToScore(assessment?.policy_risk);
  }
  return riskLevelToScore(assessment?.uncertainty_risk);
}

function scoreToRiskLevel(score: number) {
  if (score >= 3) {
    return "high";
  }
  if (score >= 2) {
    return "medium";
  }
  return "low";
}

function buildSessionAliasMap(items: DecisionCase[]) {
  const orderedSessionIds = [...items]
    .sort((left, right) => {
      const leftTime = new Date(left.created_at).getTime();
      const rightTime = new Date(right.created_at).getTime();
      if (leftTime === rightTime) {
        return left.id - right.id;
      }
      return leftTime - rightTime;
    })
    .map((item) => item.session_id)
    .filter((value, index, values) => values.indexOf(value) === index);

  return new Map(orderedSessionIds.map((sessionId, index) => [sessionId, `Session ${index + 1}`]));
}

export function ReviewWorkspace({ initialCases }: { initialCases: DecisionCase[] }) {
  const llmAvailable = false;
  const [cases, setCases] = useState(initialCases);
  const [selectedId, setSelectedId] = useState<number | null>(initialCases[0]?.id ?? null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("pending");
  const deferredQuery = useDeferredValue(query);
  const [isSaving, startSaving] = useTransition();
  const [error, setError] = useState("");
  const [saveMessage, setSaveMessage] = useState("");
  const [approvalFlash, setApprovalFlash] = useState<"approved" | "rejected" | "pending" | null>(null);
  const [form, setForm] = useState<FormState | null>(initialCases[0] ? toFormState(initialCases[0]) : null);
  const approvalFlashTimerRef = useRef<number | null>(null);
  const approvedCount = cases.filter((item) => item.approved === "approved").length;
  const pendingCount = cases.filter((item) => item.approved === "pending").length;
  const handoffCount = cases.filter((item) => item.decision === "handoff").length;

  const filteredCases = cases.filter((item) => matchesFilter(item, deferredQuery, status));
  const orderedCases = useMemo(() => {
    return [...filteredCases].sort((left, right) => {
      const leftTime = new Date(left.created_at).getTime();
      const rightTime = new Date(right.created_at).getTime();
      if (leftTime === rightTime) {
        return left.id - right.id;
      }
      return leftTime - rightTime;
    });
  }, [filteredCases]);
  const sessionAliasMap = useMemo(() => buildSessionAliasMap(cases), [cases]);
  const selectedCase =
    orderedCases.find((item) => item.id === selectedId) ??
    cases.find((item) => item.id === selectedId) ??
    orderedCases[0] ??
    null;

  useEffect(() => {
    if (!selectedCase) {
      setForm(null);
      if (orderedCases.length === 0) {
        setSelectedId(null);
      }
      return;
    }
    setSelectedId(selectedCase.id);
    setForm(toFormState(selectedCase));
    setSaveMessage("");
    setError("");
  }, [selectedCase?.id, selectedCase?.updated_at, orderedCases.length]);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => (current ? { ...current, [key]: value } : current));
  }

  function appendLabel(label: string) {
    setForm((current) => {
      if (!current) {
        return current;
      }
      const values = parseLabels(current.labels);
      if (values.includes(label)) {
        return current;
      }
      return {
        ...current,
        labels: [...values, label].join(", "),
      };
    });
  }

  function removeLabel(labelToRemove: string) {
    setForm((current) => {
      if (!current) {
        return current;
      }
      return {
        ...current,
        labels: parseLabels(current.labels)
          .filter((label) => label !== labelToRemove)
          .join(", "),
      };
    });
  }

  function quickSetApproval(nextApproved: string) {
    setForm((current) => (current ? { ...current, approved: nextApproved } : current));
    if (nextApproved === "approved" || nextApproved === "rejected" || nextApproved === "pending") {
      setApprovalFlash(nextApproved);
      if (approvalFlashTimerRef.current !== null) {
        window.clearTimeout(approvalFlashTimerRef.current);
      }
      approvalFlashTimerRef.current = window.setTimeout(() => {
        setApprovalFlash(null);
        approvalFlashTimerRef.current = null;
      }, 900);
    }
  }

  useEffect(() => {
    return () => {
      if (approvalFlashTimerRef.current !== null) {
        window.clearTimeout(approvalFlashTimerRef.current);
      }
    };
  }, []);

  function saveCurrentCase() {
    if (!selectedCase || !form) {
      return;
    }
    setError("");
    setSaveMessage("");
    startSaving(async () => {
      try {
        const updated = await updateReviewCase(selectedCase.id, {
          approved: form.approved,
          response: form.response,
          expected_response: form.expectedResponse,
          reviewer: form.reviewer,
          notes: form.notes,
          topic: form.topic,
          manual_quality_score: form.qualityScore,
          manual_policy_score: form.policyScore,
          manual_uncertainty_score: form.uncertaintyScore,
          label: form.labels
            .split(",")
            .map((entry) => entry.trim())
            .filter(Boolean),
        });
        startTransition(() => {
          setCases((current) => current.map((item) => (item.id === updated.id ? updated : item)));
          setSaveMessage("Case kaydedildi.");
        });
      } catch (saveError) {
        setError(saveError instanceof Error ? saveError.message : "Case kaydedilemedi.");
      }
    });
  }

  const assessment = selectedCase?.assessments[0];
  const selectedLabels = form ? parseLabels(form.labels) : [];

  const statusTabs = [
    { value: "pending", label: "Pending" },
    { value: "approved", label: "Approved" },
    { value: "rejected", label: "Rejected" },
    { value: "all", label: "All" },
  ] as const;

  return (
    <div className="w-full min-w-0 space-y-6">
      <div className="space-y-5 rounded-[28px] border border-slate-300 bg-slate-100/90 p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 shadow-sm">
              <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} className="size-4 text-slate-900" />
              Review Queue
            </div>
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Decision case review workspace</h1>
            </div>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative min-w-[280px]">
              <HugeiconsIcon
                icon={Search01Icon}
                strokeWidth={1.8}
                className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500"
              />
              <Input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Prompt, response veya topic ara"
                className="border-slate-300 bg-white pl-9 text-slate-950 placeholder:text-slate-500"
              />
            </div>
            <div className="inline-flex w-fit items-center rounded-full border border-slate-300 bg-white p-1 shadow-sm">
              {statusTabs.map((tab) => {
                const active = status === tab.value;
                return (
                  <button
                    key={tab.value}
                    type="button"
                    onClick={() => setStatus(tab.value)}
                    className={`rounded-full px-3 py-1.5 text-sm font-medium transition ${
                      active
                        ? "bg-slate-950 text-white shadow-sm"
                        : "text-slate-600 hover:text-slate-950"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent className="space-y-2">
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Pending queue</div>
              <div className="text-3xl font-semibold tracking-tight text-slate-950">{pendingCount}</div>
              <div className="text-xs text-slate-600">İlk aksiyon bekleyen kayıtlar</div>
            </CardContent>
          </Card>
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent className="space-y-2">
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Approved</div>
              <div className="text-3xl font-semibold tracking-tight text-slate-950">{approvedCount}</div>
              <div className="text-xs text-slate-600">Export için hazır kayıtlar</div>
            </CardContent>
          </Card>
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent className="space-y-2">
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Handoff</div>
              <div className="text-3xl font-semibold tracking-tight text-slate-950">{handoffCount}</div>
              <div className="text-xs text-slate-600">İnsana devir kararı alan kayıtlar</div>
            </CardContent>
          </Card>
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent className="flex h-full flex-col justify-between gap-3">
              <div className="space-y-2">
                <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Flow</div>
                <div className="text-sm font-semibold text-slate-950">Review buradan Evaluation ve Exports’a akar</div>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button asChild type="button" variant="outline" size="sm" className="border-slate-300 bg-white text-slate-900">
                  <Link href={"/evaluation" as Route}>
                    Evaluation
                    <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
                  </Link>
                </Button>
                <Button asChild type="button" variant="outline" size="sm" className="border-slate-300 bg-white text-slate-900">
                  <Link href={"/exports" as Route}>
                    Exports
                    <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
                  </Link>
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {filteredCases.length === 0 ? (
        <Empty className="border border-dashed border-border/70 bg-card/70">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <HugeiconsIcon icon={StopLossOrderIcon} strokeWidth={1.8} />
            </EmptyMedia>
            <EmptyTitle>No cases in this view</EmptyTitle>
            <EmptyDescription>
              Seçili filtre ile eşleşen review kaydı bulunamadı. Farklı bir status veya arama deneyebilirsin.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent />
        </Empty>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 xl:grid-cols-[minmax(0,0.88fr)_minmax(0,1.12fr)]">
            <Card className="min-h-[760px]">
                <CardHeader className="border-b border-border/60">
                  <CardTitle>Case stream</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4 px-4 pb-4 pt-4 sm:px-5">
                  <ScrollArea className="h-[620px] pr-2">
                    <div className="flex flex-col gap-3">
                      {orderedCases.map((item, index) => {
                        const active = item.id === selectedCase?.id;
                        const rowAssessment = item.assessments[0];
                        const isLastItem = index === orderedCases.length - 1;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => setSelectedId(item.id)}
                            className={`w-full rounded-[28px] border px-4 py-4 text-left transition ${
                              active
                                ? "border-primary/40 bg-primary/5 shadow-sm"
                                : "border-border/60 bg-card hover:bg-muted/20"
                            }`}
                          >
                            <div className="space-y-3">
                              <div className="flex flex-wrap items-start justify-between gap-3">
                                <div className="space-y-1">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-sm font-semibold text-foreground">Case #{item.id}</span>
                                    <Badge variant={item.decision === "handoff" ? "destructive" : "secondary"}>
                                      {item.decision}
                                    </Badge>
                                    <Badge variant={approvalTone(item.approved)} className={approvalClassName(item.approved)}>
                                      {item.approved}
                                    </Badge>
                                  </div>
                                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                                    <span>{item.topic || "unassigned topic"}</span>
                                    <span className="text-border">•</span>
                                    <span>{new Date(item.created_at).toLocaleString()}</span>
                                    {isLastItem ? <Badge variant="outline">new entry point</Badge> : null}
                                  </div>
                                </div>
                                <div className="flex flex-wrap gap-2">
                                  <Badge
                                    variant={riskTone(rowAssessment?.policy_risk ?? "low")}
                                    className={riskClassName(rowAssessment?.policy_risk ?? "low")}
                                  >
                                    policy {rowAssessment?.policy_risk ?? "low"}
                                  </Badge>
                                  <Badge
                                    variant={riskTone(rowAssessment?.quality_risk ?? "low")}
                                    className={riskClassName(rowAssessment?.quality_risk ?? "low")}
                                  >
                                    quality {rowAssessment?.quality_risk ?? "low"}
                                  </Badge>
                                </div>
                              </div>

                              <p className="line-clamp-3 text-sm leading-6 text-foreground">{item.prompt}</p>

                              <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
                                <span className="line-clamp-1">
                                  {rowAssessment?.summary_reason ?? "Assessment ozeti bekleniyor."}
                                </span>
                                <span className="shrink-0">{sessionAliasMap.get(item.session_id) ?? "Session"}</span>
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </ScrollArea>
                </CardContent>
              </Card>

            <Card className="min-h-[760px]">
                <CardHeader className="border-b border-border/60">
                  <div className="flex items-start justify-between gap-3">
                    <CardTitle>Case detail</CardTitle>
                    {selectedCase ? (
                      <CardDescription className="text-right">
                        {sessionAliasMap.get(selectedCase.session_id) ?? "Session"}
                      </CardDescription>
                    ) : null}
                  </div>
                </CardHeader>
                <CardContent className="space-y-5">
                  {selectedCase && form ? (
                    <>
                      <div
                        className={`rounded-[28px] border p-4 transition-all duration-300 ${
                          approvalFlash === "approved"
                            ? "border-emerald-300 bg-emerald-50 shadow-[0_0_0_3px_rgba(16,185,129,0.12)]"
                            : approvalFlash === "rejected"
                              ? "border-red-300 bg-red-50 shadow-[0_0_0_3px_rgba(239,68,68,0.12)]"
                              : approvalFlash === "pending"
                                ? "border-slate-300 bg-slate-50 shadow-[0_0_0_3px_rgba(148,163,184,0.12)]"
                                : "border-border/60 bg-muted/15"
                        }`}
                      >
                        <div className="space-y-2">
                          <div className="flex flex-wrap gap-2">
                            <Badge variant={selectedCase.decision === "handoff" ? "destructive" : "secondary"}>
                              {selectedCase.decision}
                            </Badge>
                            <Badge variant={approvalTone(form.approved)} className={approvalClassName(form.approved)}>
                              {form.approved}
                            </Badge>
                            <Badge variant="outline">{form.topic || "topic missing"}</Badge>
                            {assessment?.risk_labels.map((label) => (
                              <Badge key={label} variant="outline" className={semanticLabelClassName(label)}>
                                {label}
                              </Badge>
                            ))}
                          </div>
                          <div className="text-sm leading-6 text-muted-foreground">
                            {selectedCase.prompt || "Bu case icin prompt metni henuz yok."}
                          </div>
                        </div>
                      </div>

                      <div className="grid gap-3 sm:grid-cols-3">
                        {riskSummary(assessment).map((entry) => (
                          <Card key={entry.key} size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                            <CardContent className="space-y-2">
                              <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">{entry.key}</div>
                              <Badge variant={riskTone(entry.value)} className={riskClassName(entry.value)}>
                                {entry.value ?? "unknown"}
                              </Badge>
                            </CardContent>
                          </Card>
                        ))}
                      </div>

                      <div className="space-y-4 rounded-[28px] border border-slate-300 bg-slate-100/90 p-4 shadow-sm">
                        <div className="space-y-1">
                          <div className="text-sm font-semibold text-slate-950">Manual risk scoring</div>
                          <div className="text-sm text-slate-700">
                            1 low, 2 medium, 3 high. Slider degeri kaydedilince review assessment seviyesini gunceller.
                          </div>
                        </div>
                        <RiskScoreSlider
                          label="Quality"
                          value={form.qualityScore}
                          level={scoreToRiskLevel(form.qualityScore)}
                          onChange={(value) => updateField("qualityScore", value)}
                        />
                        <RiskScoreSlider
                          label="Policy"
                          value={form.policyScore}
                          level={scoreToRiskLevel(form.policyScore)}
                          onChange={(value) => updateField("policyScore", value)}
                        />
                        <RiskScoreSlider
                          label="Uncertainty"
                          value={form.uncertaintyScore}
                          level={scoreToRiskLevel(form.uncertaintyScore)}
                          onChange={(value) => updateField("uncertaintyScore", value)}
                        />
                        <div className="flex flex-wrap gap-2 pt-1">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => quickSetApproval("approved")}
                            className={
                              form.approved === "approved"
                                ? "border-emerald-300 bg-emerald-100 text-emerald-900 hover:bg-emerald-200"
                                : ""
                            }
                          >
                            Approve
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => quickSetApproval("rejected")}
                            className={
                              form.approved === "rejected"
                                ? "border-red-300 bg-red-100 text-red-900 hover:bg-red-200"
                                : ""
                            }
                          >
                            Reject
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => quickSetApproval("pending")}
                            className={
                              form.approved === "pending"
                                ? "border-slate-300 bg-slate-200 text-slate-900 hover:bg-slate-300"
                                : ""
                            }
                          >
                            Reset
                          </Button>
                        </div>
                      </div>

                      <div className="space-y-2">
                        <div className="text-sm font-medium text-foreground">Prompt</div>
                        <div className="rounded-3xl border border-border/60 bg-muted/20 px-4 py-3 text-sm leading-6 text-foreground">
                          {selectedCase.prompt}
                        </div>
                      </div>

                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div className="text-sm font-medium text-foreground">Current response</div>
                          <div className="flex items-center gap-2">
                            <Button type="button" size="sm" variant="outline" disabled={!llmAvailable}>
                              AI ile doldur
                            </Button>
                            <Tooltip>
                              <TooltipTrigger asChild>
                                <button
                                  type="button"
                                  className="inline-flex size-8 items-center justify-center rounded-full border border-border/70 bg-muted/20 text-sm font-semibold text-muted-foreground transition hover:bg-muted/40 hover:text-foreground"
                                  aria-label="AI ile doldur bilgisi"
                                >
                                  i
                                </button>
                              </TooltipTrigger>
                              <TooltipContent sideOffset={8}>LLM yoksa calismaz.</TooltipContent>
                            </Tooltip>
                          </div>
                        </div>
                        <Textarea
                          value={form.response}
                          onChange={(event) => updateField("response", event.target.value)}
                          className="min-h-[132px] border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                        />
                      </div>

                      <div className="space-y-2">
                        <div className="text-sm font-medium text-foreground">Expected response</div>
                        <Textarea
                          value={form.expectedResponse}
                          onChange={(event) => updateField("expectedResponse", event.target.value)}
                          className="min-h-[132px] border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                        />
                      </div>

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div className="space-y-2">
                          <div className="text-sm font-medium text-foreground">Reviewer</div>
                          <Input
                            value={form.reviewer}
                            onChange={(event) => updateField("reviewer", event.target.value)}
                            className="border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                          />
                        </div>
                        <div className="space-y-2">
                          <div className="text-sm font-medium text-foreground">Topic</div>
                          <Input
                            value={form.topic}
                            onChange={(event) => updateField("topic", event.target.value)}
                            className="border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                          />
                        </div>
                      </div>

                      <div className="space-y-3">
                        <div className="text-sm font-medium text-foreground">Quick labels</div>
                        <div className="flex flex-wrap gap-2">
                          {QUICK_LABELS.map((label) => (
                            <Button key={label} type="button" variant="outline" size="sm" onClick={() => appendLabel(label)}>
                              {label}
                            </Button>
                          ))}
                        </div>
                        {selectedLabels.length > 0 ? (
                          <div className="flex flex-wrap gap-2">
                            {selectedLabels.map((label) => (
                              <Badge key={label} variant="outline" className={`gap-1.5 pr-1 ${semanticLabelClassName(label)}`}>
                                {label}
                                <button
                                  type="button"
                                  onClick={() => removeLabel(label)}
                                  className="inline-flex size-5 items-center justify-center rounded-full border border-current/20 bg-background/70 text-current transition hover:bg-background"
                                  aria-label={`${label} labelini kaldır`}
                                >
                                  <HugeiconsIcon icon={Cancel01Icon} strokeWidth={1.8} className="size-3" />
                                </button>
                              </Badge>
                            ))}
                          </div>
                        ) : null}
                        <Input
                          value={form.labels}
                          onChange={(event) => updateField("labels", event.target.value)}
                          placeholder="Comma ile label ekleyebilirsin"
                          className="border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                        />
                      </div>

                      <div className="space-y-2">
                        <div className="inline-flex items-center gap-2 text-sm font-medium text-foreground">
                          <HugeiconsIcon icon={NoteIcon} strokeWidth={1.8} className="size-4 text-primary" />
                          Review notes
                        </div>
                        <Textarea
                          value={form.notes}
                          onChange={(event) => updateField("notes", event.target.value)}
                          className="min-h-[120px] border-border/60 bg-muted/30 focus-visible:border-primary/40 focus-visible:bg-background"
                        />
                      </div>

                      {error && (
                        <div className="flex flex-wrap gap-2">
                          {error ? <Badge variant="destructive">{error}</Badge> : null}
                        </div>
                      )}

                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="text-xs text-muted-foreground">
                          Updated {selectedCase.updated_at ? new Date(selectedCase.updated_at).toLocaleString() : "-"}
                        </div>
                        <Button
                          type="button"
                          onClick={saveCurrentCase}
                          disabled={isSaving}
                          variant={saveMessage ? "secondary" : "default"}
                          className={saveMessage ? "gap-2 border-emerald-300 bg-emerald-100 text-emerald-900 hover:bg-emerald-200" : "gap-2"}
                        >
                          {isSaving ? (
                            "Saving..."
                          ) : saveMessage ? (
                            <>
                              <HugeiconsIcon icon={CheckmarkCircle02Icon} strokeWidth={1.8} className="size-4" />
                              Review saved
                            </>
                          ) : (
                            "Save review"
                          )}
                        </Button>
                      </div>
                    </>
                  ) : (
                    <Empty className="border border-dashed border-border/70 bg-card/70">
                      <EmptyHeader>
                        <EmptyMedia variant="icon">
                          <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} />
                        </EmptyMedia>
                        <EmptyTitle>Select a case</EmptyTitle>
                        <EmptyDescription>Sağ panelde düzenlemek için soldan bir decision case seç.</EmptyDescription>
                      </EmptyHeader>
                      <EmptyContent />
                    </Empty>
                  )}
                </CardContent>
              </Card>
          </div>
        </div>
      )}
    </div>
  );
}

function RiskScoreSlider({
  label,
  value,
  level,
  onChange,
}: {
  label: string;
  value: number;
  level: string;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-2 rounded-2xl border border-slate-300 bg-white px-4 py-3">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-950">{label}</div>
        <Badge variant={riskTone(level)} className={riskClassName(level)}>
          {value} / 3 · {level}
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
        aria-label={`${label} risk score`}
      />
      <div className="flex justify-between text-xs font-medium text-slate-700">
        <span>1 low</span>
        <span>2 medium</span>
        <span>3 high</span>
      </div>
    </div>
  );
}
