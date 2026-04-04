"use client";

import { useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiFileIcon,
  CheckmarkCircle02Icon,
  Delete02Icon,
  PencilEdit02Icon,
  TaskDone01Icon,
} from "@hugeicons/core-free-icons";

import { SectionHelp } from "@/components/dashboard/section-help";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { Textarea } from "@/components/ui/textarea";
import { dashboardPillClassName } from "@/components/dashboard/pill-styles";
import type { DpoCandidate } from "@/lib/types";

type ApprovalQueueProps = {
  candidates: DpoCandidate[];
  onApprove: (candidateId: number) => Promise<void> | void;
  onSave?: (candidateId: number, payload: { chosen: string; rejected: string }) => Promise<void> | void;
  onDelete?: (candidateId: number) => Promise<void> | void;
};

export function ApprovalQueue({ candidates, onApprove, onSave, onDelete }: ApprovalQueueProps) {
  const [editingCandidate, setEditingCandidate] = useState<DpoCandidate | null>(null);
  const [draftChosen, setDraftChosen] = useState("");
  const [draftRejected, setDraftRejected] = useState("");

  function openEditor(candidate: DpoCandidate) {
    setEditingCandidate(candidate);
    setDraftChosen(candidate.chosen);
    setDraftRejected(candidate.rejected);
  }

  async function saveEditor() {
    if (!editingCandidate || !onSave) {
      return;
    }

    await onSave(editingCandidate.id, { chosen: draftChosen, rejected: draftRejected });
    setEditingCandidate(null);
  }

  return (
    <Card className="border border-border/60 bg-card/80 shadow-sm backdrop-blur">
      <CardHeader className="gap-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className={dashboardPillClassName()}>
              <HugeiconsIcon icon={AiFileIcon} data-icon="inline-start" strokeWidth={1.8} />
              DPO approval queue
            </Badge>
            <SectionHelp section="approvalQueue" />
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
                      <div className="flex justify-end gap-2">
                        {onDelete ? (
                          <Button size="sm" variant="outline" className="rounded-full" onClick={() => onDelete(candidate.id)}>
                            <HugeiconsIcon icon={Delete02Icon} data-icon="inline-start" strokeWidth={1.8} />
                            Delete
                          </Button>
                        ) : null}
                        {onSave ? (
                          <Button size="sm" variant="outline" className="rounded-full" onClick={() => openEditor(candidate)}>
                            <HugeiconsIcon icon={PencilEdit02Icon} data-icon="inline-start" strokeWidth={1.8} />
                            Edit
                          </Button>
                        ) : null}
                        <Button size="sm" className="rounded-full" onClick={() => onApprove(candidate.id)}>
                          <HugeiconsIcon icon={CheckmarkCircle02Icon} data-icon="inline-start" strokeWidth={1.8} />
                          Approve
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </ScrollArea>
        )}
      </CardContent>
      <Dialog open={Boolean(editingCandidate)} onOpenChange={(open) => (!open ? setEditingCandidate(null) : null)}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>Edit DPO pair</DialogTitle>
            <DialogDescription>Adjust the preferred and rejected answers before approval or export.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4">
            <label className="space-y-2">
              <span className="text-sm font-medium text-foreground">Chosen</span>
              <Textarea value={draftChosen} onChange={(event) => setDraftChosen(event.target.value)} className="min-h-36" />
            </label>
            <label className="space-y-2">
              <span className="text-sm font-medium text-foreground">Rejected</span>
              <Textarea value={draftRejected} onChange={(event) => setDraftRejected(event.target.value)} className="min-h-36" />
            </label>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditingCandidate(null)}>
              Cancel
            </Button>
            <Button onClick={saveEditor}>Save changes</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
