"use client"

import { useState } from "react"
import { HugeiconsIcon } from "@hugeicons/react"
import { Settings03Icon, TaskDone01Icon } from "@hugeicons/core-free-icons"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { SectionHelp } from "@/components/dashboard/section-help"
import type { HandoffSettings } from "@/lib/types"
import { updateHandoffSettings } from "@/lib/api"

export function HandoffSettingsPanel({ initialSettings }: { initialSettings: HandoffSettings | null }) {
  const [settings, setSettings] = useState<HandoffSettings>({
    stt_confidence_weight: initialSettings?.stt_confidence_weight ?? 0.3,
    emotion_delta_threshold: initialSettings?.emotion_delta_threshold ?? 15,
    max_sequential_errors: initialSettings?.max_sequential_errors ?? 2,
  })
  const [saved, setSaved] = useState(false)

  async function saveSettings() {
    const next = await updateHandoffSettings(settings)
    if (!next) {
      return
    }
    setSettings(next)
    setSaved(true)
    window.setTimeout(() => setSaved(false), 1800)
  }

  return (
    <div className="rounded-[1.75rem] border border-border/80 bg-card/85 p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <HugeiconsIcon icon={Settings03Icon} strokeWidth={1.8} className="text-primary" />
          <div>
            <p className="text-sm font-semibold text-foreground">Runtime handoff settings</p>
            <p className="text-xs text-muted-foreground">DB-backed escalation tuning</p>
          </div>
        </div>
        <SectionHelp section="handoffSettings" />
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <label className="space-y-2">
          <span className="text-xs font-medium text-muted-foreground">STT confidence weight</span>
          <Input
            type="number"
            step="0.1"
            value={settings.stt_confidence_weight}
            onChange={(event) =>
              setSettings((current) => ({
                ...current,
                stt_confidence_weight: Number(event.target.value),
              }))
            }
          />
        </label>
        <label className="space-y-2">
          <span className="text-xs font-medium text-muted-foreground">Emotion delta threshold</span>
          <Input
            type="number"
            step="1"
            value={settings.emotion_delta_threshold}
            onChange={(event) =>
              setSettings((current) => ({
                ...current,
                emotion_delta_threshold: Number(event.target.value),
              }))
            }
          />
        </label>
        <label className="space-y-2">
          <span className="text-xs font-medium text-muted-foreground">Max sequential errors</span>
          <Input
            type="number"
            step="1"
            value={settings.max_sequential_errors}
            onChange={(event) =>
              setSettings((current) => ({
                ...current,
                max_sequential_errors: Number(event.target.value),
              }))
            }
          />
        </label>
      </div>
      <div className="mt-4 flex items-center justify-end gap-3">
        {saved ? (
          <div className="flex items-center gap-2 text-sm text-chart-2">
            <HugeiconsIcon icon={TaskDone01Icon} strokeWidth={1.8} />
            Saved
          </div>
        ) : null}
        <Button onClick={saveSettings}>Update thresholds</Button>
      </div>
    </div>
  )
}
