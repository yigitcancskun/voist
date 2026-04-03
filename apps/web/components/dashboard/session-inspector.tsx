import { HugeiconsIcon, type IconSvgElement } from "@hugeicons/react";
import {
  ActivityIcon,
  AiSecurity02Icon,
  AlertSquareIcon,
  Analytics01Icon,
} from "@hugeicons/core-free-icons";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { dashboardPillClassName } from "@/components/dashboard/pill-styles";
import type { MetricsStats, SessionDetail } from "@/lib/types";

type SessionInspectorProps = {
  detail: SessionDetail | null;
  metrics: MetricsStats;
};

export function SessionInspector({ detail, metrics }: SessionInspectorProps) {
  return (
    <Card className="border border-border/60 bg-card/80 shadow-sm backdrop-blur">
      <CardHeader className="gap-3">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className={dashboardPillClassName()}>
            <HugeiconsIcon icon={AiSecurity02Icon} data-icon="inline-start" strokeWidth={1.8} />
            Decision context
          </Badge>
        </div>
        <CardTitle className="text-xl">Selected session inspector</CardTitle>
        <CardDescription>
          Read handoff pressure, judge score, and approval context in one place.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <InspectorRow
          icon={ActivityIcon}
          label="Session state"
          value={detail?.session.state ?? "No session selected"}
        />
        <Separator />
        <InspectorRow
          icon={AlertSquareIcon}
          label="Handoff status"
          value={detail?.session.handoff_reason ?? "No handoff"}
        />
        <Separator />
        <InspectorRow
          icon={Analytics01Icon}
          label="Judge mean"
          value={metrics.judge_score_mean === null ? "n/a" : metrics.judge_score_mean.toFixed(1)}
        />
        <Separator />
        <InspectorRow
          icon={AiSecurity02Icon}
          label="Balanced accuracy"
          value={metrics.balanced_accuracy === null ? "n/a" : metrics.balanced_accuracy.toFixed(2)}
        />
      </CardContent>
    </Card>
  );
}

function InspectorRow({
  icon,
  label,
  value,
}: {
  icon: IconSvgElement;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="rounded-full border border-border/60 bg-background/70 p-2 text-primary">
        <HugeiconsIcon icon={icon} strokeWidth={1.8} />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className="mt-1 text-sm font-medium leading-6 text-foreground">{value}</p>
      </div>
    </div>
  );
}
