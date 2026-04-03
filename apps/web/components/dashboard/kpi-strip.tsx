import { HugeiconsIcon } from "@hugeicons/react";
import {
  ActivityIcon,
  Alert02Icon,
  AnalyticsUpIcon,
  ArrowDown01Icon,
  ArrowUp01Icon,
  Clock01Icon,
} from "@hugeicons/core-free-icons";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { MetricsStats } from "@/lib/types";

type KpiStripProps = {
  metrics: MetricsStats;
};

const KPI_ITEMS = [
  {
    key: "balanced_accuracy",
    label: "Balanced accuracy",
    description: "Judge variance corrected score",
    icon: AnalyticsUpIcon,
  },
  {
    key: "average_latency_ms",
    label: "Avg latency",
    description: "Mean end-to-end response time",
    icon: Clock01Icon,
  },
  {
    key: "handoff_rate",
    label: "Handoff rate",
    description: "Escalations per completed sessions",
    icon: Alert02Icon,
  },
  {
    key: "active_sessions",
    label: "Live sessions",
    description: "Open calls in current runtime",
    icon: ActivityIcon,
  },
] as const;

export function KpiStrip({ metrics }: KpiStripProps) {
  return (
    <section className="grid gap-4 md:grid-cols-2 2xl:grid-cols-4">
      {KPI_ITEMS.map((item) => {
        const rawValue = metrics[item.key];
        let renderedValue = "n/a";
        let deltaTone = "text-muted-foreground";
        let deltaLabel = "No recent change";

        if (item.key === "handoff_rate") {
          renderedValue = `${(metrics.handoff_rate * 100).toFixed(1)}%`;
          deltaTone = metrics.handoff_rate > 0.25 ? "text-destructive" : "text-chart-2";
          deltaLabel = metrics.handoff_rate > 0.25 ? "Escalation pressure high" : "Escalation pressure stable";
        } else if (item.key === "active_sessions") {
          renderedValue = String(metrics.active_sessions);
          deltaTone = metrics.active_sessions > 0 ? "text-chart-2" : "text-muted-foreground";
          deltaLabel = metrics.active_sessions > 0 ? "Realtime traffic detected" : "No active traffic";
        } else if (typeof rawValue === "number") {
          renderedValue = item.key === "average_latency_ms" ? `${Math.round(rawValue)} ms` : rawValue.toFixed(2);
          deltaTone = "text-chart-2";
          deltaLabel = "Telemetry available";
        }

        return (
          <Card key={item.key} className="border border-border/60 bg-card/80 shadow-sm backdrop-blur">
            <CardHeader className="gap-2 pb-3">
              <div className="flex items-center justify-between gap-3">
                <div className="rounded-full border border-border/60 bg-background/70 p-2 text-primary">
                  <HugeiconsIcon icon={item.icon} strokeWidth={1.8} />
                </div>
                <div className={`flex items-center gap-1 text-xs ${deltaTone}`}>
                  <HugeiconsIcon
                    icon={deltaTone === "text-destructive" ? ArrowDown01Icon : ArrowUp01Icon}
                    strokeWidth={1.8}
                  />
                  <span className="tracking-normal">{deltaLabel}</span>
                </div>
              </div>
              <div>
                <CardDescription className="text-[13px] leading-5">{item.description}</CardDescription>
                <CardTitle className="mt-1 text-sm font-medium text-muted-foreground">
                  {item.label}
                </CardTitle>
              </div>
            </CardHeader>
            <CardContent className="pt-0">
              <div className="text-2xl font-semibold tracking-tight text-foreground">{renderedValue}</div>
            </CardContent>
          </Card>
        );
      })}
    </section>
  );
}
