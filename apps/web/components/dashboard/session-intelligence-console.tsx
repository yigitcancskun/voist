import { KpiStrip } from "@/components/dashboard/kpi-strip"
import { RouteHeader } from "@/components/dashboard/route-header"
import { SectionHelp } from "@/components/dashboard/section-help"
import { SessionInspector } from "@/components/dashboard/session-inspector"
import { HandoffSettingsPanel } from "@/components/dashboard/handoff-settings-panel"
import { AGENT_BANK_NAME, AGENT_DISPLAY_NAME } from "@/lib/agent"
import type { HandoffSettings, MetricsStats, SessionDetail } from "@/lib/types"

export function SessionIntelligenceConsole({
  metrics,
  detail,
  settings,
}: {
  metrics: MetricsStats
  detail: SessionDetail | null
  settings: HandoffSettings | null
}) {
  return (
    <div className="space-y-4">
      <RouteHeader
        eyebrow="Session Intelligence"
        title="Read quality, escalation pressure, and runtime decision context."
        description={`Separate analytical telemetry from the live operator stream. This route is for KPI reading, inspection, and ${AGENT_BANK_NAME} handoff threshold tuning for ${AGENT_DISPLAY_NAME}.`}
        actions={<HandoffSettingsPanel initialSettings={settings} />}
      />
      <section className="space-y-3 rounded-[2rem] border border-border/70 bg-card/70 p-5 shadow-sm">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold tracking-tight text-foreground">Performance and pressure</h2>
            <p className="text-sm text-muted-foreground">Fleet-level telemetry for model quality and escalation behavior.</p>
          </div>
          <SectionHelp section="kpiArea" />
        </div>
        <KpiStrip metrics={metrics} />
      </section>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_25rem]">
        <section className="space-y-3 rounded-[2rem] border border-border/70 bg-card/70 p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-foreground">Session inspection</h2>
              <p className="text-sm text-muted-foreground">Read the current session state and judge output without transcript noise.</p>
            </div>
            <SectionHelp section="inspector" />
          </div>
          <SessionInspector detail={detail} metrics={metrics} />
        </section>
        <section className="rounded-[2rem] border border-border/70 bg-card/70 p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-foreground">Handoff policy</h2>
              <p className="text-sm text-muted-foreground">Runtime explanation for the current escalation model.</p>
            </div>
            <SectionHelp section="handoffSettings" />
          </div>
          <div className="mt-4 space-y-4 text-sm leading-6 text-muted-foreground">
            <p>These controls tune how strongly STT confidence, emotional drift, and sequential faults move a call toward human takeover.</p>
            <p>voist keeps this policy on a dedicated page because threshold changes are operational decisions with system-wide consequences.</p>
          </div>
        </section>
      </div>
    </div>
  )
}
