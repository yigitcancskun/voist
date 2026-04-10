"use client";

import { startTransition, useMemo, useState, useTransition } from "react";
import type { Route } from "next";
import Link from "next/link";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  ArrowRight01Icon,
  CheckmarkCircle02Icon,
  Download04Icon,
  FileExportIcon,
  Search01Icon,
  StopLossOrderIcon,
} from "@hugeicons/core-free-icons";

import { createSftExport } from "@/lib/api";
import type { DecisionCase, ExportBatch } from "@/lib/types";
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

function downloadJson(filename: string, payload: unknown) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function ExportsWorkspace({
  initialBatches,
  initialCases,
}: {
  initialBatches: ExportBatch[];
  initialCases: DecisionCase[];
}) {
  const [batches, setBatches] = useState(initialBatches);
  const [selectedId, setSelectedId] = useState<number | null>(initialBatches[0]?.id ?? null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [isExporting, startExporting] = useTransition();

  const approvedCases = initialCases.filter((item) => item.approved === "approved");
  const selectedBatch = batches.find((batch) => batch.id === selectedId) ?? batches[0] ?? null;
  const filteredRecords = useMemo(() => {
    if (!selectedBatch) {
      return [];
    }
    const normalizedQuery = query.trim().toLowerCase();
    const records = selectedBatch.payload_json as Array<{
      messages?: Array<{ role: string; content: string }>;
      metadata?: Record<string, unknown>;
    }>;
    if (!normalizedQuery) {
      return records;
    }
    return records.filter((record) => {
      const userMessage = record.messages?.find((message) => message.role === "user")?.content ?? "";
      const topic = String(record.metadata?.topic ?? "");
      return userMessage.toLowerCase().includes(normalizedQuery) || topic.toLowerCase().includes(normalizedQuery);
    });
  }, [query, selectedBatch]);

  function createExport() {
    setError("");
    setMessage("");
    startExporting(async () => {
      try {
        const batch = await createSftExport({ created_by: "exports-workspace", approved: "approved" });
        startTransition(() => {
          setBatches((current) => [batch, ...current]);
          setSelectedId(batch.id);
          setMessage(`Batch #${batch.id} olusturuldu. ${batch.record_count} SFT record export edildi.`);
        });
        downloadJson(`sft-export-batch-${batch.id}.json`, batch.payload_json);
      } catch (exportError) {
        setError(exportError instanceof Error ? exportError.message : "SFT export olusturulamadi.");
      }
    });
  }

  return (
    <div className="w-full min-w-0 space-y-6">
      <div className="space-y-5 rounded-[28px] border border-slate-300 bg-slate-100/90 p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 shadow-sm">
              <HugeiconsIcon icon={FileExportIcon} strokeWidth={1.8} className="size-4 text-slate-900" />
              Export Pipeline
            </div>
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-slate-950">SFT export workspace</h1>
              <p className="text-sm text-slate-700">
                Approved decision case’leri training-ready SFT formatında paketle, indir ve lineage geçmişini takip et.
              </p>
            </div>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Button
              type="button"
              onClick={createExport}
              disabled={isExporting || approvedCases.length === 0}
              className="bg-slate-950 text-white hover:bg-slate-800"
            >
              <HugeiconsIcon icon={FileExportIcon} strokeWidth={1.8} className="size-4" />
              {isExporting ? "Exporting..." : `Create SFT batch (${approvedCases.length})`}
            </Button>
            <Button asChild type="button" variant="outline" className="border-slate-300 bg-white text-slate-900">
              <Link href={"/review" as Route}>
                Back to review
                <HugeiconsIcon icon={ArrowRight01Icon} strokeWidth={1.8} className="size-4" />
              </Link>
            </Button>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent>
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Approved cases</div>
              <div className="text-2xl font-semibold text-slate-950">{approvedCases.length}</div>
            </CardContent>
          </Card>
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent>
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Batches</div>
              <div className="text-2xl font-semibold text-slate-950">{batches.length}</div>
            </CardContent>
          </Card>
          <Card size="sm" className="rounded-3xl border border-slate-300 bg-white py-3 shadow-none">
            <CardContent>
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-500">Latest size</div>
              <div className="text-2xl font-semibold text-slate-950">{batches[0]?.record_count ?? 0}</div>
            </CardContent>
          </Card>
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

      {batches.length === 0 ? (
        <Empty className="border border-dashed border-border/70 bg-card/70">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <HugeiconsIcon icon={StopLossOrderIcon} strokeWidth={1.8} />
            </EmptyMedia>
            <EmptyTitle>No export batches yet</EmptyTitle>
            <EmptyDescription>
              Approved case’lerden ilk SFT batch’i oluşturduğunda JSON payload ve lineage geçmişi burada görünür.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent />
        </Empty>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <Card className="min-h-[760px]">
            <CardHeader className="border-b border-border/60">
              <CardTitle>Batch history</CardTitle>
              <CardDescription>{batches.length} export batch listeleniyor</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <ScrollArea className="h-[600px]">
                <div className="space-y-3">
                  {batches.map((batch) => (
                    <button
                      key={batch.id}
                      type="button"
                      onClick={() => setSelectedId(batch.id)}
                      className={`w-full rounded-3xl border px-4 py-4 text-left transition ${
                        batch.id === selectedBatch?.id
                          ? "border-primary/40 bg-primary/5"
                          : "border-border/60 bg-muted/15 hover:bg-muted/25"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="text-sm font-semibold text-foreground">Batch #{batch.id}</div>
                          <div className="text-xs text-muted-foreground">
                            {new Date(batch.created_at).toLocaleString()}
                          </div>
                        </div>
                        <Badge variant="secondary">{batch.record_count} records</Badge>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Badge variant="outline">{batch.format}</Badge>
                        <Badge variant="outline">{batch.status}</Badge>
                        <Badge variant="outline">{batch.created_by || "system"}</Badge>
                      </div>
                    </button>
                  ))}
                </div>
              </ScrollArea>
            </CardContent>
          </Card>

          <Card className="min-h-[760px]">
            <CardHeader className="border-b border-border/60">
              <CardTitle>Batch detail</CardTitle>
              <CardDescription>{selectedBatch ? `Batch #${selectedBatch.id}` : "Bir export batch seç"}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              {selectedBatch ? (
                <>
                  <div className="grid gap-3 md:grid-cols-4">
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Records</div>
                        <div className="text-2xl font-semibold text-foreground">{selectedBatch.record_count}</div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Linked cases</div>
                        <div className="text-2xl font-semibold text-foreground">{selectedBatch.items.length}</div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Format</div>
                        <div className="text-2xl font-semibold text-foreground">{selectedBatch.format.toUpperCase()}</div>
                      </CardContent>
                    </Card>
                    <Card size="sm" className="rounded-3xl border border-border/60 bg-muted/20 py-3 shadow-none">
                      <CardContent>
                        <div className="text-[11px] uppercase tracking-[0.16em] text-muted-foreground">Creator</div>
                        <div className="text-lg font-semibold text-foreground">{selectedBatch.created_by || "system"}</div>
                      </CardContent>
                    </Card>
                  </div>

                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="relative min-w-[280px]">
                      <HugeiconsIcon
                        icon={Search01Icon}
                        strokeWidth={1.8}
                        className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                      />
                      <Input
                        value={query}
                        onChange={(event) => setQuery(event.target.value)}
                        className="pl-9"
                        placeholder="Prompt veya topic ara"
                      />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => downloadJson(`sft-export-batch-${selectedBatch.id}.json`, selectedBatch.payload_json)}
                    >
                      <HugeiconsIcon icon={Download04Icon} strokeWidth={1.8} className="size-4" />
                      Download JSON
                    </Button>
                  </div>

                  <ScrollArea className="h-[520px]">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>User</TableHead>
                          <TableHead>Assistant</TableHead>
                          <TableHead>Topic</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {filteredRecords.map((record, index) => {
                          const userMessage = record.messages?.find((message) => message.role === "user")?.content ?? "";
                          const assistantMessage =
                            record.messages?.find((message) => message.role === "assistant")?.content ?? "";
                          return (
                            <TableRow key={`${selectedBatch.id}-${index}`}>
                              <TableCell className="max-w-[280px] whitespace-normal">
                                <div className="line-clamp-4 text-sm text-foreground">{userMessage}</div>
                              </TableCell>
                              <TableCell className="max-w-[320px] whitespace-normal">
                                <div className="line-clamp-4 text-sm text-muted-foreground">{assistantMessage}</div>
                              </TableCell>
                              <TableCell>
                                <Badge variant="outline">{String(record.metadata?.topic ?? "general")}</Badge>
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
                      <HugeiconsIcon icon={FileExportIcon} strokeWidth={1.8} />
                    </EmptyMedia>
                    <EmptyTitle>Select an export batch</EmptyTitle>
                    <EmptyDescription>Soldaki listedeki herhangi bir batch’i seçerek payload preview ve lineage detaylarını incele.</EmptyDescription>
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
