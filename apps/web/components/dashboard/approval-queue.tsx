"use client";

import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiFileIcon,
  CheckmarkCircle02Icon,
  TaskDone01Icon,
} from "@hugeicons/core-free-icons";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ScrollArea } from "@/components/ui/scroll-area";
import { dashboardPillClassName } from "@/components/dashboard/pill-styles";
import type { DpoCandidate } from "@/lib/types";

type ApprovalQueueProps = {
  candidates: DpoCandidate[];
  onApprove: (candidateId: number) => Promise<void> | void;
};

export function ApprovalQueue({ candidates, onApprove }: ApprovalQueueProps) {
  return (
    <Card className="border border-border/60 bg-card/80 shadow-sm backdrop-blur">
      <CardHeader className="gap-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className={dashboardPillClassName()}>
              <HugeiconsIcon icon={AiFileIcon} data-icon="inline-start" strokeWidth={1.8} />
              DPO approval queue
            </Badge>
          </div>
          <Badge variant={candidates.length ? "default" : "outline"} className={dashboardPillClassName()}>
            {candidates.length} pending
          </Badge>
        </div>
        <CardTitle className="text-xl">Approval queue</CardTitle>
        <CardDescription>
          Review chosen and rejected pairs before they are exported to the DPO dataset.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {candidates.length === 0 ? (
          <Empty className="border border-dashed border-border/70 bg-background/60">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} />
              </EmptyMedia>
              <EmptyTitle>No pending candidates</EmptyTitle>
              <EmptyDescription>
                Approved and pending pairs will appear here after the judge pipeline completes.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <ScrollArea className="h-[28rem] pr-3">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Session</TableHead>
                  <TableHead>Prompt</TableHead>
                  <TableHead>Chosen / Rejected</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {candidates.map((candidate) => (
                  <TableRow key={candidate.id}>
                    <TableCell className="font-medium">{candidate.session_id.slice(0, 8)}</TableCell>
                    <TableCell className="max-w-[12rem] whitespace-normal text-muted-foreground">
                      {candidate.prompt}
                    </TableCell>
                    <TableCell className="max-w-[18rem] whitespace-normal">
                      <div className="flex flex-col gap-2">
                        <p className="text-xs text-chart-2">Chosen</p>
                        <p className="text-sm leading-6 text-foreground">{candidate.chosen}</p>
                        <p className="text-xs text-destructive">Rejected</p>
                        <p className="text-sm leading-6 text-muted-foreground">{candidate.rejected}</p>
                      </div>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button size="sm" className="rounded-full" onClick={() => onApprove(candidate.id)}>
                        <HugeiconsIcon icon={CheckmarkCircle02Icon} data-icon="inline-start" strokeWidth={1.8} />
                        Approve
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}
