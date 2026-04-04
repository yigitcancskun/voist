"use client"

import { useMemo, useState } from "react"
import { HugeiconsIcon } from "@hugeicons/react"
import { AiFileIcon, Download04Icon, EyeIcon } from "@hugeicons/core-free-icons"

import { ApprovalQueue } from "@/components/dashboard/approval-queue"
import { RouteHeader } from "@/components/dashboard/route-header"
import { SectionHelp } from "@/components/dashboard/section-help"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { dashboardPillClassName } from "@/components/dashboard/pill-styles"
import { AGENT_BANK_NAME, AGENT_DISPLAY_NAME } from "@/lib/agent"
import { approveCandidate, deleteCandidate, getDatasetExportUrl, updateCandidate } from "@/lib/api"
import type { DpoCandidate } from "@/lib/types"

export function DpoReviewConsole({ initialCandidates }: { initialCandidates: DpoCandidate[] }) {
  const [candidates, setCandidates] = useState(initialCandidates)
  const [startDate, setStartDate] = useState("")
  const [endDate, setEndDate] = useState("")
  const [previewText, setPreviewText] = useState("")
  const [previewOpen, setPreviewOpen] = useState(false)

  const exportUrl = useMemo(() => getDatasetExportUrl(startDate || undefined, endDate || undefined), [
    startDate,
    endDate,
  ])

  async function handleApprove(candidateId: number) {
    const approved = await approveCandidate(candidateId)
    if (!approved) {
      return
    }
    setCandidates((current) => current.filter((candidate) => candidate.id !== candidateId))
  }

  async function handleSave(candidateId: number, payload: { chosen: string; rejected: string }) {
    const next = await updateCandidate(candidateId, payload)
    if (!next) {
      return
    }
    setCandidates((current) => current.map((candidate) => (candidate.id === candidateId ? next : candidate)))
  }

  async function handleDelete(candidateId: number) {
    const removed = await deleteCandidate(candidateId)
    if (!removed) {
      return
    }
    setCandidates((current) => current.filter((candidate) => candidate.id !== candidateId))
  }

  async function handlePreview() {
    try {
      const response = await fetch(exportUrl, { cache: "no-store" })
      if (!response.ok) {
        return
      }
      const text = await response.text()
      setPreviewText(text || "No approved records found for the selected date range.")
      setPreviewOpen(true)
    } catch {
      return
    }
  }

  return (
    <div className="space-y-4">
      <RouteHeader
        eyebrow="DPO Review"
        title="Review, edit, approve, and export DPO training pairs."
        description={`This route is the human gate between generated ${AGENT_BANK_NAME} review candidates and the final JSONL dataset used to tune ${AGENT_DISPLAY_NAME}.`}
        actions={
          <div className="space-y-3 rounded-[1.75rem] border border-border/80 bg-card/85 p-4 shadow-sm">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Badge variant="outline" className={dashboardPillClassName()}>
                  <HugeiconsIcon icon={AiFileIcon} data-icon="inline-start" strokeWidth={1.8} />
                  Export controls
                </Badge>
              </div>
              <SectionHelp section="exportPreview" />
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <label className="space-y-2">
                <span className="text-xs font-medium text-muted-foreground">Start date</span>
                <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
              </label>
              <label className="space-y-2">
                <span className="text-xs font-medium text-muted-foreground">End date</span>
                <Input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
              </label>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button variant="outline" onClick={handlePreview}>
                <HugeiconsIcon icon={EyeIcon} data-icon="inline-start" strokeWidth={1.8} />
                Preview export
              </Button>
              <Button asChild>
                <a href={exportUrl} download>
                  <HugeiconsIcon icon={Download04Icon} data-icon="inline-start" strokeWidth={1.8} />
                  Download JSONL
                </a>
              </Button>
            </div>
          </div>
        }
      />
      <ApprovalQueue candidates={candidates} onApprove={handleApprove} onSave={handleSave} onDelete={handleDelete} />
      <Dialog open={previewOpen} onOpenChange={setPreviewOpen}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle>Export preview</DialogTitle>
            <DialogDescription>Approved JSONL rows for the selected date range.</DialogDescription>
          </DialogHeader>
          <pre className="max-h-[60svh] overflow-auto rounded-[1.25rem] border border-border/70 bg-background/70 p-4 text-xs leading-6 text-foreground">
            {previewText}
          </pre>
        </DialogContent>
      </Dialog>
    </div>
  )
}
