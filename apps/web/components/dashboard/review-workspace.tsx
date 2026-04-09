"use client";

import Link from "next/link";
import type { Route } from "next";
import { startTransition, useDeferredValue, useEffect, useMemo, useState, useTransition } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  CheckmarkCircle02Icon,
  ArrowRight01Icon,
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
};

function toFormState(item: DecisionCase): FormState {
  return {
    response: item.response,
    expectedResponse: item.expected_response,
    reviewer: item.reviewer,
    notes: item.notes,
    labels: item.label.join(", "),
    topic: item.topic,
    approved: item.approved,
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
  const [form, setForm] = useState<FormState | null>(initialCases[0] ? toFormState(initialCases[0]) : null);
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
  }, [selectedCase?.id, selectedCase?.updated_at, orderedCases.length]);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => (current ? { ...current, [key]: value } : current));
  }

  function appendLabel(label: string) {
    setForm((current) => {
      if (!current) {
        return current;
      }
      const values = current.labels
        .split(",")
        .map((entry) => entry.trim())
        .filter(Boolean);
      if (values.includes(label)) {
        return current;
      }
      return {
        ...current,
        labels: [...values, label].join(", "),
      };
    });
  }

  function quickSetApproval(nextApproved: string) {
    setForm((current) => (current ? { ...current, approved: nextApproved } : current));
  }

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

  const statusTabs = [
    { value: "pending", label: "Pending" },
    { value: "approved", label: "Approved" },
    { value: "rejected", label: "Rejected" },
    { value: "all", label: "All" },
  ] as const;

  return (
    <div className="w-full min-w-0 space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-border/70 bg-card/85 px-3 py-1 text-xs font-medium text-muted-foreground shadow-sm">
            <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} className="size-4 text-primary" />
            Review Queue
          </div>
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">Decision case review workspace</h1>
            <p className="text-sm text-muted-foreground">
              Live RTC oturumlarından üretilen governance kayıtlarını gözden geçir, düzelt ve onayla.
            </p>
          </div>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative min-w-[280px]">
            <HugeiconsIcon
              icon={Search01Icon}
              strokeWidth={1.8}
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Prompt, response veya topic ara"
              className="pl-9"
            />
          </div>
          <div className="inline-flex w-fit items-center rounded-full border border-border/70 bg-muted/50 p-1">
            {statusTabs.map((tab) => {
              const active = status === tab.value;
              return (
                <button
                  key={tab.value}
                  type="button"
                  onClick={() => setStatus(tab.value)}
                  className={`rounded-full px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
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
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
              <CardContent className="space-y-2">
                <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Pending queue</div>
                <div className="text-3xl font-semibold tracking-tight text-foreground">{pendingCount}</div>
                <div className="text-xs text-muted-foreground">İlk aksiyon bekleyen kayıtlar</div>
              </CardContent>
            </Card>
            <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
              <CardContent className="space-y-2">
                <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Approved</div>
                <div className="text-3xl font-semibold tracking-tight text-foreground">{approvedCount}</div>
                <div className="text-xs text-muted-foreground">Export için hazır kayıtlar</div>
              </CardContent>
            </Card>
            <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
              <CardContent className="space-y-2">
                <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Handoff</div>
                <div className="text-3xl font-semibold tracking-tight text-foreground">{handoffCount}</div>
                <div className="text-xs text-muted-foreground">İnsana devir kararı alan kayıtlar</div>
              </CardContent>
            </Card>
            <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
              <CardContent className="flex h-full flex-col justify-between gap-3">
                <div className="space-y-2">
                  <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Flow</div>
                  <div className="text-sm font-semibold text-foreground">Review buradan Evaluation ve Exports’a akar</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button asChild type="button" variant="outline" size="sm">
                    <Link href={"/evaluation" as Route}>
                      Evaluation
                      <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
                    </Link>
                  </Button>
                  <Button asChild type="button" variant="outline" size="sm">
                    <Link href={"/exports" as Route}>
                      Exports
                      <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-[minmax(0,0.88fr)_minmax(0,1.12fr)]">
            <Card className="min-h-[760px]">
                <CardHeader className="border-b border-border/60">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                    <div className="space-y-1">
                      <CardTitle>Case stream</CardTitle>
                      <CardDescription>
                        Liste eski kayıttan yeni kayda akar. Yeni entry’ler listenin altına eklenir.
                      </CardDescription>
                    </div>
                    <Badge variant="outline" className="w-fit gap-2">
                      <HugeiconsIcon icon={Clock01Icon} strokeWidth={1.8} className="size-3.5" />
                      newest at bottom
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4 px-4 pb-4 pt-4 sm:px-5">
                  <div className="rounded-3xl border border-border/60 bg-muted/15 px-4 py-3 text-sm text-muted-foreground">
                    {orderedCases.length} case listeleniyor. Bu kolon sadece akışı takip etmek için; düzenleme sağ panelde.
                  </div>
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
                                <span className="shrink-0">session {item.session_id}</span>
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
                  <CardTitle>Case detail</CardTitle>
                  <CardDescription>
                    {selectedCase ? `Session ${selectedCase.session_id}` : "Bir kayıt seç"}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-5">
                  {selectedCase && form ? (
                    <>
                      <div className="rounded-[28px] border border-border/60 bg-muted/15 p-4">
                        <div className="flex flex-wrap items-start justify-between gap-3">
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
                            <div className="text-sm text-muted-foreground">
                              {assessment?.summary_reason ?? "Bu case icin assessment ozeti henuz yok."}
                            </div>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <Button type="button" size="sm" variant="outline" onClick={() => quickSetApproval("approved")}>
                              Approve
                            </Button>
                            <Button type="button" size="sm" variant="outline" onClick={() => quickSetApproval("rejected")}>
                              Reject
                            </Button>
                            <Button type="button" size="sm" variant="outline" onClick={() => quickSetApproval("pending")}>
                              Reset
                            </Button>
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
                        <Input
                          value={form.labels}
                          onChange={(event) => updateField("labels", event.target.value)}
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

                      {(error || saveMessage) && (
                        <div className="flex flex-wrap gap-2">
                          {error ? <Badge variant="destructive">{error}</Badge> : null}
                          {saveMessage ? (
                            <Badge variant="secondary" className="gap-2">
                              <HugeiconsIcon icon={CheckmarkCircle02Icon} strokeWidth={1.8} className="size-3.5" />
                              {saveMessage}
                            </Badge>
                          ) : null}
                        </div>
                      )}

                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="text-xs text-muted-foreground">
                          Updated {selectedCase.updated_at ? new Date(selectedCase.updated_at).toLocaleString() : "-"}
                        </div>
                        <Button type="button" onClick={saveCurrentCase} disabled={isSaving}>
                          {isSaving ? "Saving..." : "Save review"}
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
