"use client"

import { HugeiconsIcon } from "@hugeicons/react"
import { InformationCircleIcon } from "@hugeicons/core-free-icons"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { SECTION_COPY, type SectionCopyKey } from "@/components/dashboard/section-copy"

export function SectionHelp({ section }: { section: SectionCopyKey }) {
  const copy = SECTION_COPY[section]

  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" size="icon-sm" className="rounded-full" aria-label={`About ${copy.title}`}>
          <HugeiconsIcon icon={InformationCircleIcon} strokeWidth={1.8} />
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{copy.title}</DialogTitle>
          <DialogDescription>{copy.body}</DialogDescription>
        </DialogHeader>
      </DialogContent>
    </Dialog>
  )
}
