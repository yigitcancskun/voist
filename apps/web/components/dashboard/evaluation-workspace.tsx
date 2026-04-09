"use client";

import { startTransition, useMemo, useState, useTransition } from "react";
import type { Route } from "next";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  Analytics01Icon,
  ArrowRight01Icon,
  CheckmarkCircle02Icon,
  Search01Icon,
  StopLossOrderIcon,
  TaskDone01Icon,
} from "@hugeicons/core-free-icons";
import Link from "next/link";

import { createReplayEvaluation } from "@/lib/api";
import type { DecisionCase, EvaluationRun, EvaluationRunItem } from "@/lib/types";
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
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

function accuracyTone(accuracy: number) {
  if (accuracy >= 0.85) {
    return "secondary";
  }
  if (accuracy >= 0.65) {
    return "outline";
  }
  return "destructive";
}

function rowTone(item: EvaluationRunItem) {
  return item.matched ? "secondary" : "destructive";
}

export function EvaluationWorkspace({
  initialRuns,
  initialCases,
}: {
  initialRuns: EvaluationRun[];
  initialCases: DecisionCase[];
}) {
  const [runs, setRuns] = useState(initialRuns);
  const [selectedId, setSelectedId] = useState<number | null>(initialRuns[0]?.id ?? null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [isEvaluating, startEvaluating] = useTransition();

  const selectedRun = runs.find((run) => run.id === selectedId) ?? runs[0] ?? null;
  const filteredItems = useMemo(() => {
    if (!selectedRun) {
      return [];
    }
    const normalizedQuery = query.trim().toLowerCase();
    if (!normalizedQuery) {
      return selectedRun.items;
    }
    return selectedRun.items.filter((item) => {
      const caseData = initialCases.find((entry) => entry.id === item.case_id);
      return (
        item.expected_decision.toLowerCase().includes(normalizedQuery) ||
        item.predicted_decision.toLowerCase().includes(normalizedQuery) ||
        item.expected_topic.toLowerCase().includes(normalizedQuery) ||
        item.predicted_topic.toLowerCase().includes(normalizedQuery) ||
        caseData?.prompt.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [initialCases, query, selectedRun]);

  function runReplay() {
    setError("");
    setMessage("");
    startEvaluating(async () => {
      try {
        const run = await createReplayEvaluation({
          created_by: "evaluation-workspace",
          limit: 120,
        });
        startTransition(() => {
          setRuns((current) => [run, ...current]);
          setSelectedId(run.id);
          setMessage(
            `Replay #${run.id} tamamlandi. Accuracy ${(run.accuracy * 100).toFixed(1)}%, ${run.match_count}/${run.case_count} match.`
          );
        });
      } catch (evaluationError) {
        setError(evaluationError instanceof Error ? evaluationError.message : "Replay evaluation basarisiz.");
      }
    });
  }

  const matchedCount = selectedRun?.items.filter((item) => item.matched).length ?? 0;
  const mismatchCount = (selectedRun?.items.length ?? 0) - matchedCount;

  return (
    <div className="w-full min-w-0 space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-border/70 bg-card/85 px-3 py-1 text-xs font-medium text-muted-foreground shadow-sm">
            <HugeiconsIcon icon={Analytics01Icon} strokeWidth={1.8} className="size-4 text-primary" />
            Evaluation Harness
          </div>
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">Replay evaluation workspace</h1>
            <p className="text-sm text-muted-foreground">
              Governance motorunu kayıtlı decision case’ler üzerinde yeniden çalıştır ve recorded decisions ile kıyasla.
            </p>
          </div>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <Button type="button" onClick={runReplay} disabled={isEvaluating}>
            <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} className="size-4" />
            {isEvaluating ? "Running replay..." : "Run replay"}
          </Button>
          <Button asChild type="button" variant="outline">
            <Link href={"/review" as Route}>
              Back to review
              <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
            </Link>
          </Button>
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

      {runs.length === 0 ? (
        <Empty className="border border-dashed border-border/70 bg-card/70">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <HugeiconsIcon icon={StopLossOrderIcon} strokeWidth={1.8} />
            </EmptyMedia>
            <EmptyTitle>No evaluation runs yet</EmptyTitle>
            <EmptyDescription>
              İlk replay evaluation’ı başlatınca accuracy ve mismatch dağılımları burada görünür.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent />
        </Empty>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <Card className="min-h-[760px]">
            <CardHeader className="border-b border-border/60">
              <CardTitle>Run history</CardTitle>
              <CardDescription>{runs.length} replay run listeleniyor</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                  <CardContent>
                    <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Runs</div>
                    <div className="text-2xl font-semibold text-foreground">{runs.length}</div>
                  </CardContent>
                </Card>
                <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                  <CardContent>
                    <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Latest accuracy</div>
                    <div className="text-2xl font-semibold text-foreground">
                      {runs[0] ? `${(runs[0].accuracy * 100).toFixed(1)}%` : "-"}
                    </div>
                  </CardContent>
                </Card>
                <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                  <CardContent>
                    <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Cases replayed</div>
                    <div className="text-2xl font-semibold text-foreground">
                      {runs.reduce((sum, run) => sum + run.case_count, 0)}
                    </div>
                  </CardContent>
                </Card>
              </div>

              <ScrollArea className="h-[600px]">
                <div className="space-y-3">
                  {runs.map((run) => (
                    <button
                      key={run.id}
                      type="button"
                      onClick={() => setSelectedId(run.id)}
                      className={`w-full rounded-3xl border px-4 py-4 text-left transition ${
                        run.id === selectedRun?.id
                          ? "border-primary/40 bg-primary/5"
                          : "border-border/60 bg-muted/15 hover:bg-muted/25"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="text-sm font-semibold text-foreground">Replay #{run.id}</div>
                          <div className="text-xs text-muted-foreground">
                            {new Date(run.created_at).toLocaleString()}
                          </div>
                        </div>
                        <Badge variant={accuracyTone(run.accuracy)}>{(run.accuracy * 100).toFixed(1)}%</Badge>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Badge variant="outline">{run.case_count} cases</Badge>
                        <Badge variant="outline">{run.match_count} matches</Badge>
                        <Badge variant="outline">{String(run.summary_json.handoff_flip_count ?? 0)} flips</Badge>
                      </div>
                    </button>
                  ))}
                </div>
              </ScrollArea>
            </CardContent>
          </Card>

          <Card className="min-h-[760px]">
            <CardHeader className="border-b border-border/60">
              <CardTitle>Run detail</CardTitle>
              <CardDescription>
                {selectedRun ? `Replay #${selectedRun.id}` : "Bir replay run seç"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              {selectedRun ? (
                <>
                  <div className="grid gap-3 md:grid-cols-4">
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Accuracy</div>
                        <div className="text-2xl font-semibold text-foreground">
                          {(selectedRun.accuracy * 100).toFixed(1)}%
                        </div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Matched</div>
                        <div className="text-2xl font-semibold text-foreground">{matchedCount}</div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Mismatched</div>
                        <div className="text-2xl font-semibold text-foreground">{mismatchCount}</div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Topic accuracy</div>
                        <div className="text-2xl font-semibold text-foreground">
                          {typeof selectedRun.summary_json.topic_accuracy === "number"
                            ? `${(Number(selectedRun.summary_json.topic_accuracy) * 100).toFixed(1)}%`
                            : "-"}
                        </div>
                      </CardContent>
                    </Card>
                  </div>

                  <div className="space-y-3">
                    <div className="relative">
                      <HugeiconsIcon
                        icon={Search01Icon}
                        strokeWidth={1.8}
                        className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                      />
                      <Input
                        value={query}
                        onChange={(event) => setQuery(event.target.value)}
                        className="pl-9"
                        placeholder="Prompt, topic veya decision ara"
                      />
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {Object.entries((selectedRun.summary_json.decision_pairs as Record<string, number> | undefined) ?? {}).map(
                        ([key, value]) => (
                          <Badge key={key} variant="outline">
                            {key}: {value}
                          </Badge>
                        )
                      )}
                    </div>
                  </div>

                  <ScrollArea className="h-[510px]">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Case</TableHead>
                          <TableHead>Expected</TableHead>
                          <TableHead>Predicted</TableHead>
                          <TableHead>Topic</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {filteredItems.map((item) => {
                          const caseData = initialCases.find((entry) => entry.id === item.case_id);
                          return (
                            <TableRow key={item.id}>
                              <TableCell className="max-w-[360px] whitespace-normal">
                                <div className="space-y-1">
                                  <div className="font-medium text-foreground">#{item.case_id}</div>
                                  <div className="line-clamp-3 text-sm text-muted-foreground">
                                    {caseData?.prompt ?? "Prompt unavailable"}
                                  </div>
                                </div>
                              </TableCell>
                              <TableCell>
                                <Badge variant="outline">{item.expected_decision}</Badge>
                              </TableCell>
                              <TableCell>
                                <Badge variant={rowTone(item)}>{item.predicted_decision}</Badge>
                              </TableCell>
                              <TableCell className="max-w-[220px] whitespace-normal">
                                <div className="space-y-1 text-sm">
                                  <div className="font-medium text-foreground">{item.expected_topic}</div>
                                  <div className="text-muted-foreground">predicted: {item.predicted_topic}</div>
                                </div>
                              </TableCell>
                            </TableRow>
                          );
                        })}
                      </TableBody>
                    </Table>
                  </ScrollArea>
                </>
              ) : (
                <Empty className="border border-dashed border-border/70 bg-card/70">
                  <EmptyHeader>
                    <EmptyMedia variant="icon">
                      <HugeiconsIcon icon={Analytics01Icon} strokeWidth={1.8} />
                    </EmptyMedia>
                    <EmptyTitle>Select a replay run</EmptyTitle>
                    <EmptyDescription>Soldaki listedeki herhangi bir evaluation run’ı seçerek detayları incele.</EmptyDescription>
                  </EmptyHeader>
                  <EmptyContent />
                </Empty>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
