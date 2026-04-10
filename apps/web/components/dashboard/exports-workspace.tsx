"use client";

import { startTransition, useEffect, useMemo, useRef, useState, useTransition } from "react";
import type { Route } from "next";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  ArrowRight01Icon,
  CheckmarkCircle02Icon,
  Download04Icon,
  FileExportIcon,
  RefreshIcon,
  Search01Icon,
  StopLossOrderIcon,
} from "@hugeicons/core-free-icons";

import { createDpoExport, createSftExport, getExportBatches, getReviewCases, updateReviewCase } from "@/lib/api";
import type { DecisionCase, ExportBatch } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

type ExportFormat = "sft" | "dpo";
type DpoMode = "train" | "debug";

type ExportMetric = {
  label: string;
  value: number;
  hint: string;
};

type QuickEditDraft = {
  id: number;
  prompt: string;
  response: string;
  chosenAnswer: string;
  approved: string;
  notes: string;
  qualityScore: number;
  policyScore: number;
  uncertaintyScore: number;
};

function downloadJson(filename: string, payload: unknown) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

function compactText(text: string, fallback: string) {
  const trimmed = text.trim();
  return trimmed.length > 0 ? trimmed : fallback;
}

function normalizeComparableText(text: string) {
  return text.trim().replace(/\s+/g, " ");
}

function getCaseSortTimestamp(item: DecisionCase) {
  return new Date(item.updated_at || item.created_at).getTime();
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

function readAssessmentScore(item: DecisionCase, kind: "quality" | "policy" | "uncertainty") {
  const assessment = item.assessments[0];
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

function toQuickEditDraft(item: DecisionCase): QuickEditDraft {
  return {
    id: item.id,
    prompt: item.prompt,
    response: item.response,
    chosenAnswer: item.expected_response,
    approved: item.approved,
    notes: item.notes,
    qualityScore: readAssessmentScore(item, "quality"),
    policyScore: readAssessmentScore(item, "policy"),
    uncertaintyScore: readAssessmentScore(item, "uncertainty"),
  };
}

function getEligibleCases(cases: DecisionCase[], format: ExportFormat) {
  if (format === "sft") {
    return [...cases]
      .filter((item) => (item.expected_response || item.response).trim().length > 0)
      .sort((left, right) => getCaseSortTimestamp(right) - getCaseSortTimestamp(left));
  }

  return cases
    .filter((item) => item.expected_response.trim().length > 0)
    .sort((left, right) => getCaseSortTimestamp(right) - getCaseSortTimestamp(left));
}

function needsDpoAction(item: DecisionCase) {
  const chosen = normalizeComparableText(item.expected_response);
  const rejected = normalizeComparableText(item.response);
  return chosen.length > 0 && chosen === rejected;
}

function getFormatTheme(format: ExportFormat) {
  if (format === "sft") {
    return {
      accentSurface: "border-emerald-200/80 bg-[linear-gradient(135deg,rgba(236,253,245,0.96),rgba(255,255,255,0.98))]",
      toggleActive: "border-emerald-700 bg-emerald-950 text-emerald-50 shadow-[0_10px_30px_-16px_rgba(6,78,59,0.9)]",
      metricCard: "border-emerald-200 bg-white/96",
      badge: "border-emerald-300 bg-emerald-50 text-emerald-900",
      examplesLabel: "Yanit içeren tüm örnekler burada listelenir; export için approval ayrı değerlendirilir.",
      emptyLabel: "Yaniti olan case'ler burada SFT örnekleri olarak listelenecek.",
    };
  }

  return {
    accentSurface: "border-amber-200/80 bg-[linear-gradient(135deg,rgba(255,251,235,0.98),rgba(255,255,255,0.98))]",
    toggleActive: "border-amber-700 bg-amber-950 text-amber-50 shadow-[0_10px_30px_-16px_rgba(120,53,15,0.9)]",
    metricCard: "border-amber-200 bg-white/96",
    badge: "border-amber-300 bg-amber-50 text-amber-900",
    examplesLabel: "Expected response doldurulmuş tüm örnekler burada listelenir; export için approval ayrı değerlendirilir.",
    emptyLabel: "Expected response doldurulmuş case'ler burada DPO pair olarak listelenecek.",
  };
}

export function ExportsWorkspace({
  initialBatches,
  initialCases,
}: {
  initialBatches: ExportBatch[];
  initialCases: DecisionCase[];
}) {
  const [batches, setBatches] = useState(initialBatches);
  const [cases, setCases] = useState(initialCases);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [exportFormat, setExportFormat] = useState<ExportFormat>("sft");
  const [dpoMode, setDpoMode] = useState<DpoMode>("train");
  const [dpoNeedsActionOnly, setDpoNeedsActionOnly] = useState(false);
  const [isExporting, startExporting] = useTransition();
  const [isRefreshing, startRefreshing] = useTransition();
  const [quickEditOpen, setQuickEditOpen] = useState(false);
  const [quickEditDraft, setQuickEditDraft] = useState<QuickEditDraft | null>(null);
  const [quickEditError, setQuickEditError] = useState("");
  const [quickEditMessage, setQuickEditMessage] = useState("");
  const [isSavingQuickEdit, setIsSavingQuickEdit] = useState(false);
  const mountedRef = useRef(true);

  const approvedCases = useMemo(() => cases.filter((item) => item.approved === "approved"), [cases]);
  const sftEligibleCases = useMemo(() => getEligibleCases(cases, "sft"), [cases]);
  const dpoEligibleCases = useMemo(() => getEligibleCases(cases, "dpo"), [cases]);
  const dpoNeedsActionCases = useMemo(() => dpoEligibleCases.filter(needsDpoAction), [dpoEligibleCases]);
  const approvedSftEligibleCases = useMemo(() => getEligibleCases(approvedCases, "sft"), [approvedCases]);
  const approvedDpoEligibleCases = useMemo(() => getEligibleCases(approvedCases, "dpo"), [approvedCases]);
  const visibleDpoCases = dpoNeedsActionOnly ? dpoNeedsActionCases : dpoEligibleCases;
  const eligibleCases = exportFormat === "sft" ? sftEligibleCases : visibleDpoCases;
  const exportReadyCases = exportFormat === "sft" ? approvedSftEligibleCases : approvedDpoEligibleCases;
  const examplesPreview = eligibleCases.slice(0, 24);
  const formatBatchCount = batches.filter((batch) => {
    if (batch.format !== exportFormat) {
      return false;
    }
    if (exportFormat !== "dpo") {
      return true;
    }
    return String(batch.filters_json?.mode ?? "train") === dpoMode;
  }).length;
  const uniqueTopicCount = new Set(eligibleCases.map((item) => item.topic.trim().toLowerCase()).filter(Boolean)).size;
  const uniqueSessionCount = new Set(eligibleCases.map((item) => item.session_id)).size;
  const formatLabel = exportFormat.toUpperCase();
  const activeDpoMode = exportFormat === "dpo" ? dpoMode : null;
  const dpoVisibleCount = dpoNeedsActionOnly ? dpoNeedsActionCases.length : dpoEligibleCases.length;
  const theme = getFormatTheme(exportFormat);
  const examplesDescription =
    exportFormat === "dpo" && dpoNeedsActionOnly
      ? "Chosen ve rejected ayni olan DPO adayları burada listelenir; chosen answer değişince bu görünümden düşer."
      : theme.examplesLabel;
  const emptyDescription =
    exportFormat === "dpo" && dpoNeedsActionOnly
      ? "Needs to action listesi şu anda boş. Chosen ve rejected aynı olan bir case açıp düzenleyebilirsin."
      : theme.emptyLabel;
  const metrics: ExportMetric[] =
    exportFormat === "sft"
      ? [
          {
            label: "Visible examples",
            value: sftEligibleCases.length,
            hint: "All cases with a usable answer shown in this workspace, regardless of approval state.",
          },
          {
            label: "Ready for export",
            value: approvedSftEligibleCases.length,
            hint: "Approved examples that will be included when you create an SFT batch.",
          },
          {
            label: "SFT batches",
            value: formatBatchCount,
            hint: "Previously generated SFT exports available in lineage history.",
          },
        ]
      : [
          {
            label: dpoNeedsActionOnly ? "Needs action" : "Visible pairs",
            value: dpoVisibleCount,
            hint: dpoNeedsActionOnly
              ? "Chosen ve rejected ayni olan DPO adayları burada görünür. Düzeltilince bu listeden düşer."
              : "All cases with an expected response shown in this workspace, regardless of approval state.",
          },
          {
            label: "Ready for export",
            value: approvedDpoEligibleCases.length,
            hint: "Approved examples that will be included when you create a DPO batch.",
          },
          {
            label: "DPO batches",
            value: formatBatchCount,
            hint: `Previously generated DPO exports available in lineage history${activeDpoMode ? ` for ${activeDpoMode} mode` : ""}.`,
          },
        ];

  async function refreshWorkspaceData(options?: { silent?: boolean }) {
    if (!options?.silent) {
      setError("");
    }
    try {
      const [nextBatches, nextCases] = await Promise.all([
        getExportBatches(24),
        getReviewCases({ limit: 200 }),
      ]);
      if (!mountedRef.current) {
        return;
      }
      startTransition(() => {
        setBatches(nextBatches);
        setCases(nextCases);
      });
    } catch (refreshError) {
      if (!mountedRef.current || options?.silent) {
        return;
      }
      setError(refreshError instanceof Error ? refreshError.message : "Export workspace yenilenemedi.");
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    void refreshWorkspaceData({ silent: true });

    const handleWindowFocus = () => {
      void refreshWorkspaceData({ silent: true });
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void refreshWorkspaceData({ silent: true });
      }
    };

    window.addEventListener("focus", handleWindowFocus);
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      mountedRef.current = false;
      window.removeEventListener("focus", handleWindowFocus);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  function createExport() {
    setError("");
    setMessage("");
    startExporting(async () => {
      try {
        const batch =
          exportFormat === "sft"
            ? await createSftExport({ created_by: "exports-workspace", approved: "approved" })
            : await createDpoExport({ created_by: "exports-workspace", approved: "approved", mode: dpoMode });
        startTransition(() => {
          setBatches((current) => [batch, ...current]);
          setMessage(
            `Batch #${batch.id} olusturuldu. ${batch.record_count} ${batch.format.toUpperCase()} record export edildi.`
          );
        });
        void refreshWorkspaceData({ silent: true });
        const dpoSuffix = batch.format === "dpo" ? `-${String(batch.filters_json?.mode ?? "train")}` : "";
        downloadJson(`${batch.format}${dpoSuffix}-export-batch-${batch.id}.json`, batch.payload_json);
      } catch (exportError) {
        setError(
          exportError instanceof Error
            ? exportError.message
            : exportFormat === "sft"
              ? "SFT export olusturulamadi."
              : "DPO export olusturulamadi."
        );
      }
    });
  }

  function openQuickEdit(item: DecisionCase) {
    setQuickEditDraft(toQuickEditDraft(item));
    setQuickEditError("");
    setQuickEditMessage("");
    setQuickEditOpen(true);
  }

  function updateQuickEditDraft<K extends keyof QuickEditDraft>(key: K, value: QuickEditDraft[K]) {
    setQuickEditDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  async function saveQuickEdit() {
    if (!quickEditDraft) {
      return;
    }
    setIsSavingQuickEdit(true);
    setQuickEditError("");
    setQuickEditMessage("");
    try {
      const updated = await updateReviewCase(quickEditDraft.id, {
        expected_response: quickEditDraft.chosenAnswer,
        approved: quickEditDraft.approved,
        notes: quickEditDraft.notes,
        manual_quality_score: quickEditDraft.qualityScore,
        manual_policy_score: quickEditDraft.policyScore,
        manual_uncertainty_score: quickEditDraft.uncertaintyScore,
      });
      startTransition(() => {
        setCases((current) => current.map((item) => (item.id === updated.id ? updated : item)));
        setQuickEditDraft(toQuickEditDraft(updated));
        setQuickEditMessage("Case kaydedildi.");
      });
    } catch (error) {
      setQuickEditError(error instanceof Error ? error.message : "Quick review kaydedilemedi.");
    } finally {
      setIsSavingQuickEdit(false);
    }
  }

  return (
    <div className="w-full min-w-0 space-y-6">
      <div className={`space-y-5 rounded-[28px] border p-5 shadow-sm ${theme.accentSurface}`}>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 shadow-sm">
              <HugeiconsIcon icon={FileExportIcon} strokeWidth={1.8} className="size-4 text-slate-900" />
              Export Pipeline
            </div>
            <div>
              <h1 className="text-2xl font-semibold text-slate-950">Training export workspace</h1>
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="inline-flex w-fit items-center rounded-full border border-slate-300 bg-white p-1 shadow-sm">
              {(["sft", "dpo"] as const).map((format) => {
                const active = exportFormat === format;
                return (
                  <button
                    key={format}
                    type="button"
                    onClick={() => setExportFormat(format)}
                    className={`relative rounded-full px-3 py-1.5 text-sm font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 ${
                      active ? "text-white" : "text-slate-700 hover:text-slate-950"
                    }`}
                  >
                    {active ? (
                      <motion.span
                        layoutId="export-format-toggle"
                        className={`absolute inset-0 rounded-full border ${theme.toggleActive}`}
                        transition={{ type: "spring", stiffness: 360, damping: 30 }}
                      />
                    ) : null}
                    <span className="relative z-10">{format.toUpperCase()}</span>
                  </button>
                );
              })}
            </div>

            {exportFormat === "dpo" ? (
              <div className="inline-flex w-fit items-center rounded-full border border-slate-300 bg-white p-1 shadow-sm">
                {(["train", "debug"] as const).map((mode) => {
                  const active = dpoMode === mode;
                  return (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setDpoMode(mode)}
                      className={`rounded-full px-3 py-1.5 text-sm font-semibold transition ${
                        active ? "bg-slate-950 text-white shadow-sm" : "text-slate-700 hover:text-slate-950"
                      }`}
                    >
                      {mode}
                    </button>
                  );
                })}
              </div>
            ) : null}

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => startRefreshing(async () => refreshWorkspaceData())}
              disabled={isRefreshing}
              className="border-slate-300 bg-white text-slate-900"
            >
              <HugeiconsIcon icon={RefreshIcon} strokeWidth={1.8} className="size-4" />
              {isRefreshing ? "Refreshing..." : "Refresh"}
            </Button>

            <Button
              type="button"
              onClick={createExport}
              disabled={isExporting || isRefreshing || exportReadyCases.length === 0}
              className="bg-slate-950 text-white hover:bg-slate-800"
            >
              <HugeiconsIcon icon={FileExportIcon} strokeWidth={1.8} className="size-4" />
              {isExporting
                ? "Exporting..."
                : `Create ${formatLabel}${exportFormat === "dpo" ? ` ${dpoMode}` : ""} batch (${exportReadyCases.length})`}
            </Button>

            <Button asChild type="button" variant="outline" className="border-slate-300 bg-white text-slate-900">
              <Link href={"/review" as Route}>
                Back to review
                <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
              </Link>
            </Button>
          </div>
        </div>

        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={`metrics-${exportFormat}`}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.24, ease: "easeOut" }}
            className="grid gap-3 sm:grid-cols-3"
          >
            {metrics.map((metric, index) => (
              <motion.div
                key={metric.label}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.28, delay: index * 0.04, ease: "easeOut" }}
              >
                <Card size="sm" className={`rounded-3xl border py-3 shadow-none ${theme.metricCard}`}>
                  <CardContent className="space-y-2">
                    <div className="text-[11px] uppercase text-slate-600">{metric.label}</div>
                    <div className="text-3xl font-semibold text-slate-950">{metric.value}</div>
                    <p className="min-h-10 text-xs leading-5 text-slate-700">{metric.hint}</p>
                  </CardContent>
                </Card>
              </motion.div>
            ))}
          </motion.div>
        </AnimatePresence>

        <div className="rounded-[26px] border border-white/70 bg-white/92 p-4 shadow-sm">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <div className="text-sm font-semibold text-slate-950">{formatLabel} eligible examples</div>
              <p className="text-sm text-slate-700">{examplesDescription}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {exportFormat === "dpo" ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setDpoNeedsActionOnly((current) => !current)}
                  aria-pressed={dpoNeedsActionOnly}
                  className={
                    dpoNeedsActionOnly
                      ? "border-amber-300 bg-amber-100 text-amber-950 shadow-sm hover:bg-amber-200 hover:text-amber-950"
                      : "border-slate-300 bg-white text-slate-900 hover:bg-slate-50 hover:text-slate-950"
                  }
                >
                  Needs to action
                </Button>
              ) : null}
              <Badge variant="outline" className={theme.badge}>
                {eligibleCases.length} listed
              </Badge>
            </div>
          </div>

          {examplesPreview.length > 0 ? (
            <div className="grid gap-2">
              {examplesPreview.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => openQuickEdit(item)}
                  className="grid w-full gap-2 rounded-2xl border border-slate-200 bg-slate-50/90 px-3 py-3 text-left transition hover:border-slate-300 hover:bg-white md:grid-cols-[minmax(0,1.5fr)_minmax(0,1.5fr)_auto]"
                >
                  <div className="min-w-0">
                    <div className="mb-1 flex items-center gap-2 text-[11px] font-semibold uppercase text-slate-500">
                      <span>Prompt</span>
                      <Badge variant="outline" className="border-slate-300 bg-white text-slate-700">
                        {item.topic || "general"}
                      </Badge>
                    </div>
                    <p className="line-clamp-2 text-sm leading-5 text-slate-950">{compactText(item.prompt, "Prompt yok")}</p>
                  </div>

                  <div className="min-w-0">
                    <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">
                      {exportFormat === "sft" ? "Chosen answer" : "Chosen vs agent response"}
                    </div>
                    <p className="line-clamp-2 text-sm leading-5 text-slate-800">
                      {compactText(item.expected_response || item.response, "Yanit yok")}
                    </p>
                    {exportFormat === "dpo" ? (
                      <p className="mt-1 line-clamp-1 text-xs leading-5 text-slate-600">
                        Rejected: {compactText(item.response, "Yanit yok")}
                      </p>
                    ) : null}
                  </div>

                  <div className="flex items-start justify-between gap-2 md:block">
                    <div className="text-[11px] font-semibold uppercase text-slate-500">Case</div>
                    <div className="mt-1 flex flex-wrap gap-2 md:mt-2 md:justify-end">
                      <Badge variant="outline" className="border-slate-300 bg-white text-slate-800">
                        #{item.id}
                      </Badge>
                      <Badge
                        variant="outline"
                        className={
                          item.approved === "approved"
                            ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                            : item.approved === "rejected"
                              ? "border-red-300 bg-red-50 text-red-900"
                              : "border-slate-300 bg-slate-100 text-slate-700"
                        }
                      >
                        {item.approved}
                      </Badge>
                      <Badge variant="outline" className={theme.badge}>
                        {formatLabel}
                      </Badge>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <Empty className="border border-dashed border-slate-300 bg-slate-50/80">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <HugeiconsIcon icon={StopLossOrderIcon} strokeWidth={1.8} />
                </EmptyMedia>
                <EmptyTitle>No eligible examples</EmptyTitle>
                <EmptyDescription>{emptyDescription}</EmptyDescription>
              </EmptyHeader>
              <EmptyContent />
            </Empty>
          )}
        </div>
      </div>

      {(error || message) && (
        <div className="flex flex-wrap gap-2">
          {error ? <Badge variant="destructive">{error}</Badge> : null}
          {message ? (
            <Badge variant="secondary" className="gap-2">
              <HugeiconsIcon icon={CheckmarkCircle02Icon} strokeWidth={1.8} className="size-3.5" />
              {message}
            </Badge>
          ) : null}
        </div>
      )}

      <Dialog
        open={quickEditOpen}
        onOpenChange={(open) => {
          setQuickEditOpen(open);
          if (!open) {
            setQuickEditError("");
            setQuickEditMessage("");
          }
        }}
      >
        <DialogContent className="w-[min(92vw,54rem)] gap-3 rounded-[1.5rem] border border-slate-300 bg-slate-100 p-4 pr-14 sm:p-5 sm:pr-16">
          <DialogHeader className="space-y-1 pr-4">
            <DialogTitle className="text-base">Quick review</DialogTitle>
          </DialogHeader>

          {quickEditDraft ? (
            <div className="space-y-4">
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-[1.25rem] border border-slate-300 bg-white p-3">
                  <div className="text-[11px] font-semibold text-slate-500">User prompt</div>
                  <p className="mt-1.5 text-xs leading-5 text-foreground">
                    {quickEditDraft.prompt || "User prompt bulunamadi."}
                  </p>
                </div>
                <div className="rounded-[1.25rem] border border-slate-300 bg-white p-3">
                  <div className="text-[11px] font-semibold text-slate-500">Agent response</div>
                  <div className="mt-1.5 max-h-40 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                    <p className="whitespace-pre-wrap break-words text-xs leading-5 text-foreground">
                      {quickEditDraft.response || "Agent response yok."}
                    </p>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-500">Chosen answer</div>
                <Textarea
                  value={quickEditDraft.chosenAnswer}
                  onChange={(event) => updateQuickEditDraft("chosenAnswer", event.target.value)}
                  rows={5}
                  placeholder="Bu örnek için tercih edilen cevabı yaz"
                  className="min-h-[132px] border-slate-300 bg-white"
                />
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-500">Approval</div>
                <div className="flex flex-wrap gap-2">
                  {(["pending", "approved", "rejected"] as const).map((state) => (
                    <button
                      key={state}
                      type="button"
                      onClick={() => updateQuickEditDraft("approved", state)}
                      className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${
                        quickEditDraft.approved === state
                          ? "border-slate-950 bg-slate-950 text-white"
                          : "border-slate-300 bg-white text-slate-700 hover:border-slate-400 hover:text-slate-950"
                      }`}
                    >
                      {state}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <MiniRiskSlider label="Quality" value={quickEditDraft.qualityScore} onChange={(value) => updateQuickEditDraft("qualityScore", value)} />
                <MiniRiskSlider label="Policy" value={quickEditDraft.policyScore} onChange={(value) => updateQuickEditDraft("policyScore", value)} />
                <MiniRiskSlider label="Uncertainty" value={quickEditDraft.uncertaintyScore} onChange={(value) => updateQuickEditDraft("uncertaintyScore", value)} />
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-500">Notes</div>
                <Textarea
                  value={quickEditDraft.notes}
                  onChange={(event) => updateQuickEditDraft("notes", event.target.value)}
                  rows={4}
                  placeholder="Kısa değerlendirme notu"
                  className="border-slate-300 bg-white"
                />
              </div>

              {quickEditError ? (
                <div className="flex flex-wrap gap-2">
                  <Badge variant="destructive">{quickEditError}</Badge>
                </div>
              ) : null}
            </div>
          ) : null}

          <DialogFooter className="sm:justify-between">
            <div className="flex min-h-9 items-center">
              {quickEditMessage ? (
                <Badge variant="secondary" className="gap-2">
                  <HugeiconsIcon icon={CheckmarkCircle02Icon} strokeWidth={1.8} className="size-3.5" />
                  {quickEditMessage}
                </Badge>
              ) : null}
            </div>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
            <Button type="button" variant="outline" className="border-slate-300 bg-white text-slate-900" onClick={() => setQuickEditOpen(false)}>
              Close
            </Button>
            <Button
              type="button"
              className="bg-slate-950 text-white hover:bg-slate-800"
              onClick={() => void saveQuickEdit()}
              disabled={isSavingQuickEdit || !quickEditDraft}
            >
              {isSavingQuickEdit ? "Saving..." : "Save review"}
            </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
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
